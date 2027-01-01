"""Unit tests for oc_dist_patch (stdlib unittest, Python 3.11)."""

import difflib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

ADDON = Path(__file__).resolve().parent.parent
if str(ADDON) not in sys.path:
    sys.path.insert(0, str(ADDON))

import oc_dist_patch as P  # noqa: E402

REGION = "//#region src/agents/thing.ts"
NONL_REGION = "//!src/agents/thing.ts"  # the 2026.11.10 dist marks each module with //!<source path>
STOCK = "\n".join(["import { x } from \"./x-AAAAAAAA.mjs\";", REGION, "const a = {",
                   "\tenabled: true,", "\thalfLifeDays: 30", "};", "function f() {", "\treturn 1;", "}",
                   "//#endregion", "export { a, f };"]) + "\n"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def nl_lines(s):
    """Lines split on "\\n" only (the patcher's line model; str.splitlines also splits on \\x85 etc.)."""
    parts = s.split("\n")
    return [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def udiff(rel, old, new, n=3):
    return "".join(difflib.unified_diff(nl_lines(old), nl_lines(new), f"a/{rel}", f"b/{rel}", n=n))


class DistPatchCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oc-dist-patch-test-"))
        self.pkg = self.tmp / "pkg"
        (self.pkg / "dist").mkdir(parents=True)
        (self.pkg / "package.json").write_text(json.dumps({"version": "2026.10.4"}))
        self.write("dist/thing-BBBBBBBB.mjs", STOCK)
        self.write("dist/other-CCCCCCCC.mjs", "export const o = 1;\n")
        self.write("dist/tool.js", "#!/usr/bin/env node\n", mode=0o755)
        self.write_ownership()
        self.patches = self.tmp / "patches"
        self.patches.mkdir()
        self.write_inventory()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, text, mode=0o644):
        p = self.pkg / rel
        p.write_text(text)
        os.chmod(p, mode)

    def write_ownership(self, fmt=lambda d: json.dumps(d, separators=(",", ":")) + "\n", stock=None):
        chunks = {"thing-BBBBBBBB.mjs": {"sha256": stock or sha(STOCK.encode()), "extensions": ["x"]},
                  "unrelated-DDDDDDDD.mjs": {"sha256": "3" * 64, "extensions": ["y"]}}
        (self.pkg / P.OWNERSHIP).write_text(fmt({"chunks": chunks}))

    def ownership(self):
        return json.loads((self.pkg / P.OWNERSHIP).read_text())["chunks"]

    def write_inventory(self, fmt=lambda d: json.dumps(d, indent=2) + "\n"):
        entries = []
        for p in sorted((self.pkg / "dist").iterdir()):
            if p.name == "postinstall-content-inventory.json":
                continue
            b = p.read_bytes()
            entries.append({"path": f"dist/{p.name}", "sha256": sha(b), "mode": os.stat(p).st_mode & 0o777,
                            "size": len(b)})
        (self.pkg / P.INVENTORY).write_text(fmt(entries))

    def inventory(self):
        return {e["path"]: e for e in json.loads((self.pkg / P.INVENTORY).read_text())}

    def add_patch(self, new_text, rel="dist/thing-BBBBBBBB.mjs", name="thing", region=REGION, diff=None,
                  patched=None, stock=None, version="2026.10.4", extra=()):
        old = (self.pkg / rel).read_bytes().decode()
        (self.patches / f"{name}.patch").write_text(diff if diff is not None else udiff(rel, old, new_text))
        entry = {"name": name, "file": rel, "stock_sha256": stock or sha(old.encode()),
                 "patched_sha256": patched or sha(new_text.encode()), "diff": f"{name}.patch"}
        if region:
            entry["region"] = region
        man = {"openclaw_version": version, "patches": [entry, *extra]}
        (self.patches / "manifest.json").write_text(json.dumps(man))
        return entry

    def run_patch(self):
        logs = []
        P.apply_all(str(self.pkg), str(self.patches), node_check=False, log=logs.append)
        return logs

    def assert_untouched(self):
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK)
        inv = self.inventory()
        self.assertEqual(inv["dist/thing-BBBBBBBB.mjs"]["sha256"], sha(STOCK.encode()))
        self.assertEqual(self.ownership()["thing-BBBBBBBB.mjs"]["sha256"], sha(STOCK.encode()))
        self.assertEqual(list(self.pkg.glob("dist/*.tmp")), [])


class ApplyTests(DistPatchCase):
    def test_patches_file_and_updates_inventory(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        self.add_patch(new)
        logs = self.run_patch()
        body = (self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes()
        self.assertEqual(body, new.encode())
        inv = self.inventory()
        self.assertEqual(inv["dist/thing-BBBBBBBB.mjs"]["sha256"], sha(body))
        self.assertEqual(inv["dist/thing-BBBBBBBB.mjs"]["size"], len(body))
        self.assertEqual(oct(os.stat(self.pkg / "dist/thing-BBBBBBBB.mjs").st_mode & 0o777), "0o644")
        self.assertIn("thing: dist/thing-BBBBBBBB.mjs patched", logs[0])
        self.assertIn("1 file(s) patched for OpenClaw 2026.10.4", logs[-1])
        self.assertEqual(list(self.pkg.glob("dist/*.tmp")), [])
        own = self.ownership()
        self.assertEqual(own["thing-BBBBBBBB.mjs"]["sha256"], sha(body))
        self.assertEqual(own["unrelated-DDDDDDDD.mjs"]["sha256"], "3" * 64)
        own_bytes = (self.pkg / P.OWNERSHIP).read_bytes()
        self.assertEqual(inv[P.OWNERSHIP]["sha256"], sha(own_bytes))

    def test_multi_hunk_and_pure_insertion(self):
        new = STOCK.replace("\tenabled: true,\n", "\tenabled: true,\n\tnote: 1,\n").replace(
            "\treturn 1;", "\treturn 2;")
        self.add_patch(new, diff=udiff("dist/thing-BBBBBBBB.mjs", STOCK, new, n=0))
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), new)

    def test_two_files_patched_together(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        other_new = "export const o = 2;\n"
        (self.patches / "other.patch").write_text(udiff("dist/other-CCCCCCCC.mjs", "export const o = 1;\n", other_new))
        extra = {"name": "other", "file": "dist/other-CCCCCCCC.mjs", "stock_sha256": sha(b"export const o = 1;\n"),
                 "patched_sha256": sha(other_new.encode()), "diff": "other.patch"}
        self.add_patch(new, extra=[extra])
        self.run_patch()
        inv = self.inventory()
        self.assertEqual(inv["dist/other-CCCCCCCC.mjs"]["sha256"], sha(other_new.encode()))
        self.assertEqual(inv["dist/thing-BBBBBBBB.mjs"]["sha256"], sha(new.encode()))
        # other-CCCCCCCC.mjs has no ownership entry: only thing's entry changes
        self.assertEqual(set(self.ownership()), {"thing-BBBBBBBB.mjs", "unrelated-DDDDDDDD.mjs"})

    def test_removed_line_that_looks_like_a_header(self):
        self.write("dist/thing-BBBBBBBB.mjs", STOCK.replace("\treturn 1;", "-- not a header"))
        self.write_ownership(stock=sha((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes()))
        self.write_inventory()
        old = (self.pkg / "dist/thing-BBBBBBBB.mjs").read_text()
        new = old.replace("-- not a header", "\treturn 2;")
        self.add_patch(new)
        self.assertIn("\n--- not a header\n", (self.patches / "thing.patch").read_text())
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), new)

    def test_lines_with_cr_and_nel_are_ordinary_characters(self):
        old = STOCK.replace("\thalfLifeDays: 30", "\thalfLifeDays: 30 // a\rb\x85c")
        self.write("dist/thing-BBBBBBBB.mjs", old)
        self.write_ownership(stock=sha(old.encode()))
        self.write_inventory()
        new = old.replace("30 //", "365 //")
        self.add_patch(new)
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes(), new.encode())

    def test_delete_every_line(self):
        self.add_patch("")
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes(), b"")

    def test_empty_patch_list_checks_without_writing(self):
        (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": []}))
        logs = self.run_patch()
        self.assert_untouched()
        self.assertIn("0 file(s) patched", logs[-1])
        self.write("dist/other-CCCCCCCC.mjs", "drift\n")
        with self.assertRaises(P.PatchError):
            self.run_patch()


class RefusalTests(DistPatchCase):
    def assert_refused(self, fragment):
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn(fragment, str(cm.exception))
        self.assert_untouched()

    def test_other_openclaw_version(self):
        self.add_patch(STOCK.replace("30", "365"), version="2026.10.7")
        self.assert_refused("re-derive")

    def test_repacked_stock_file(self):
        self.add_patch(STOCK.replace("30", "365"), stock="0" * 64)
        self.assert_refused("is not the stock file")

    def test_result_differs_from_patched_hash(self):
        self.add_patch(STOCK.replace("30", "365"), patched="1" * 64)
        self.assert_refused("expected " + "1" * 64)

    def test_context_not_at_stated_line(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        d = udiff("dist/thing-BBBBBBBB.mjs", STOCK, new).replace("@@ -2,7 +2,7 @@", "@@ -3,7 +3,7 @@")
        self.assertIn("@@ -3,7 +3,7 @@", d)
        self.add_patch(new, diff=d)
        self.assert_refused("hunk context does not match at line 3")

    def test_insertion_past_end_of_file(self):
        new = STOCK + "tail\n"
        n = len(STOCK.split("\n")) - 1
        d = "--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -50,0 +51 @@\n+tail\n"
        self.add_patch(new, diff=d)
        self.assert_refused("hunk context does not match at line 50")
        self.add_patch(new, diff=d.replace("-50,0 +51", f"-{n},0 +{n + 1}"))
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), new)

    def test_new_side_start_must_agree(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        d = udiff("dist/thing-BBBBBBBB.mjs", STOCK, new).replace("@@ -2,7 +2,7 @@", "@@ -2,7 +9,7 @@")
        self.add_patch(new, diff=d)
        self.assert_refused("expected +2")

    def test_text_before_header_or_after_last_hunk(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        d = udiff("dist/thing-BBBBBBBB.mjs", STOCK, new)
        self.add_patch(new, diff="@@ -1 +1 @@\n-x\n+y\n" + d)
        self.assert_refused("must start with")
        self.add_patch(new, diff=d + "trailing junk\n")
        self.assert_refused("unexpected diff line")

    def test_wrong_hunk_counts(self):
        new = STOCK.replace("halfLifeDays: 30", "halfLifeDays: 365")
        d = udiff("dist/thing-BBBBBBBB.mjs", STOCK, new).replace("@@ -2,7 +2,7 @@", "@@ -2,6 +2,7 @@")
        self.add_patch(new, diff=d)
        self.assert_refused("wrong line counts")

    def test_region_in_two_files_or_none(self):
        self.write("dist/other-CCCCCCCC.mjs", REGION + "\n")
        self.write_inventory()
        self.add_patch(STOCK.replace("30", "365"))
        self.assert_refused("expected dist/thing-BBBBBBBB.mjs")

    def test_region_inlined_in_a_js_bundle_or_a_subdirectory(self):
        self.add_patch(STOCK.replace("30", "365"))
        for rel in ("dist/config-doctor/bundle.js", "dist/extensions/x/.setup/chunk-DDDDDDDD.mjs", "dist/w.cjs"):
            with self.subTest(rel=rel):
                (self.pkg / rel).parent.mkdir(parents=True, exist_ok=True)
                self.write(rel, "x\n" + REGION + "\n")
                self.assert_refused(rel)
                os.unlink(self.pkg / rel)
        (self.pkg / "dist/notes").mkdir()
        self.write("dist/notes/readme.txt", REGION + "\n")  # not a script
        os.symlink(self.pkg / "dist/thing-BBBBBBBB.mjs", self.pkg / "dist/notes/link.js")  # links are not followed
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK.replace("30", "365"))

    def write_probe_copy(self):
        rel = "dist/extensions/x/.setup/probe-DDDDDDDD.mjs"
        (self.pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        self.write(rel, "x\n" + REGION + "\nconst probe = 1;\n")
        return rel, sha((self.pkg / rel).read_bytes())

    def add_patch_with_copies(self, copies):
        entry = self.add_patch(STOCK.replace("30", "365"))
        entry["unpatched_copies"] = copies
        (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": [entry]}))

    def test_listed_unpatched_copy_stays_stock(self):
        # 2026.12.19: the Telegram setup probe carries its own copy of fetch-transport.ts (getMe only)
        rel, digest = self.write_probe_copy()
        before = (self.pkg / rel).read_bytes()
        self.add_patch_with_copies({rel: digest})
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK.replace("30", "365"))
        self.assertEqual((self.pkg / rel).read_bytes(), before)

    def test_changed_unpatched_copy_is_refused(self):
        rel, _digest = self.write_probe_copy()
        self.add_patch_with_copies({rel: "0" * 64})
        self.assert_refused("unpatched copy dist/extensions/x/.setup/probe-DDDDDDDD.mjs changed")

    def test_listed_copy_must_carry_the_region(self):
        # a listed copy that no longer holds the module: the listing is stale, refuse
        rel, digest = self.write_probe_copy()
        self.add_patch_with_copies({rel: digest, "dist/other-CCCCCCCC.mjs": sha(b"export const o = 1;\n")})
        self.assert_refused("and the unpatched copies")

    def test_bad_unpatched_copies(self):
        for copies in ([], {"dist/thing-BBBBBBBB.mjs": "1" * 64}, {"dist/x.mjs": "short"}, {"../x.mjs": "1" * 64}):
            with self.subTest(copies=copies):
                self.add_patch_with_copies(copies)
                with self.assertRaises(P.PatchError):
                    self.run_patch()
                self.assert_untouched()

    def test_diff_names_must_match_file(self):
        new = STOCK.replace("30", "365")
        self.add_patch(new, diff=udiff("dist/other-CCCCCCCC.mjs", STOCK, new))
        self.assert_refused("expected a/dist/thing-BBBBBBBB.mjs")

    def test_diff_with_two_files(self):
        new = STOCK.replace("30", "365")
        d = udiff("dist/thing-BBBBBBBB.mjs", STOCK, new) + udiff("dist/thing-BBBBBBBB.mjs", STOCK, new)
        self.add_patch(new, diff=d)
        self.assert_refused("a second file")

    def test_missing_final_newline_marker(self):
        # a no-newline marker for a file that ends with a newline
        new = STOCK.replace("30", "365")
        self.add_patch(new, diff=udiff("dist/thing-BBBBBBBB.mjs", STOCK, new) + "\\ No newline at end of file\n")
        self.assert_refused("does not match the file's final newline")

    def test_empty_stock_file(self):
        self.write("dist/thing-BBBBBBBB.mjs", "")
        self.write_ownership(stock=sha(b""))
        self.write_inventory()
        self.add_patch("x\n", diff="--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -0,0 +1 @@\n+x\n",
                       region=None)
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("dist/thing-BBBBBBBB.mjs is empty", str(cm.exception))
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes(), b"")

    def test_unsafe_paths(self):
        for rel in ("../x.mjs", "/etc/passwd", "dist/../package.json", "dist//x.mjs", "lib/x.mjs"):
            with self.subTest(rel=rel):
                (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": [
                    {"name": "x", "file": rel, "stock_sha256": "0" * 64, "patched_sha256": "0" * 64,
                     "diff": "x.patch"}]}))
                self.assert_refused("unsafe dist path")

    def test_diff_name_with_directory(self):
        (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": [
            {"name": "x", "file": "dist/thing-BBBBBBBB.mjs", "stock_sha256": "0" * 64, "patched_sha256": "0" * 64,
             "diff": "../x.patch"}]}))
        self.assert_refused("plain file name")

    def test_same_file_twice(self):
        e = {"name": "x", "file": "dist/thing-BBBBBBBB.mjs", "stock_sha256": "0" * 64, "patched_sha256": "0" * 64,
             "diff": "x.patch"}
        (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": [e, e]}))
        self.assert_refused("patched twice")

    def test_symlinked_target(self):
        real = self.pkg / "dist/thing-BBBBBBBB.mjs"
        moved = self.tmp / "elsewhere.mjs"
        shutil.move(real, moved)
        os.symlink(moved, real)
        new = STOCK.replace("30", "365")
        (self.patches / "thing.patch").write_text(udiff("dist/thing-BBBBBBBB.mjs", STOCK, new))
        (self.patches / "manifest.json").write_text(json.dumps({"openclaw_version": "2026.10.4", "patches": [
            {"name": "thing", "file": "dist/thing-BBBBBBBB.mjs", "stock_sha256": sha(STOCK.encode()),
             "patched_sha256": sha(new.encode()), "diff": "thing.patch"}]}))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("not a regular file", str(cm.exception))
        self.assertEqual(moved.read_text(), STOCK)

    def test_inventory_format_changed(self):
        self.write_inventory(fmt=lambda d: json.dumps(d))
        self.add_patch(STOCK.replace("30", "365"))
        self.assert_refused("postinstall-content-inventory.json format changed")

    def test_inventory_entry_not_stock(self):
        inv = json.loads((self.pkg / P.INVENTORY).read_text())
        for e in inv:
            if e["path"] == "dist/thing-BBBBBBBB.mjs":
                e["sha256"] = "2" * 64
        (self.pkg / P.INVENTORY).write_text(json.dumps(inv, indent=2) + "\n")
        self.add_patch(STOCK.replace("30", "365"))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("unexpected content inventory entry", str(cm.exception))
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK)
        self.assertEqual(self.ownership()["thing-BBBBBBBB.mjs"]["sha256"], sha(STOCK.encode()))

    def test_ownership_entry_not_stock(self):
        self.write_ownership(stock="4" * 64)
        self.write_inventory()
        self.add_patch(STOCK.replace("30", "365"))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("unexpected dist/runtime-dependency-ownership.json entry", str(cm.exception))
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK)

    def test_ownership_format_changed(self):
        self.write_ownership(fmt=lambda d: json.dumps(d, indent=1))
        self.write_inventory()
        self.add_patch(STOCK.replace("30", "365"))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("runtime-dependency-ownership.json format changed", str(cm.exception))
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_text(), STOCK)

    def test_node_check_failure_writes_nothing(self):
        self.add_patch(STOCK.replace("30", "365"))
        failed = subprocess.CompletedProcess(["node"], 1, "", "SyntaxError: boom")
        with mock.patch.object(P.subprocess, "run", return_value=failed) as run:
            with self.assertRaises(P.PatchError) as cm:
                P.apply_all(str(self.pkg), str(self.patches), node_check=True, log=lambda _m: None)
        self.assertIn("node --check failed: SyntaxError: boom", str(cm.exception))
        checked = run.call_args[0][0][-1]
        self.assertFalse(checked.startswith(str(self.pkg)), checked)
        self.assert_untouched()

    def test_inventory_recheck_catches_other_drift(self):
        self.write("dist/other-CCCCCCCC.mjs", "export const o = 'changed';\n")
        self.add_patch(STOCK.replace("30", "365"))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("content inventory mismatch: dist/other-CCCCCCCC.mjs", str(cm.exception))

    def test_inventory_recheck_catches_exec_bit(self):
        os.chmod(self.pkg / "dist/tool.js", 0o644)
        self.add_patch(STOCK.replace("30", "365"))
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn("dist/tool.js", str(cm.exception))


# Real GNU `diff -U<n>` output (diffutils 3.10, run with --label a/<file> --label b/<file>) for files with and
# without a final newline. Python's difflib writes no "\ No newline at end of file" marker, so the cases are fixed
# here; test_fixtures_are_gnu_diff_output re-creates them where GNU diff is installed.
NL = "\\ No newline at end of file"
_I, _M = 'import{x}from"./x-AAAAAAAA.mjs";', NONL_REGION
_J = 'import{x,y}from"./x-AAAAAAAA.mjs";'
GNU_DIFF_CASES = [  # (case, -U context lines, old file, new file, hunk lines)
    ("last line changed, no final newline on either side", 3,
     f"{_I}\n{_M}\nconst a={{h:30}};export{{a}};", f"{_I}\n{_M}\nconst a={{h:365}};export{{a}};",
     ["@@ -1,3 +1,3 @@", " " + _I, " " + _M, "-const a={h:30};export{a};", NL, "+const a={h:365};export{a};", NL]),
    ("the same with -U0", 0,
     f"{_I}\n{_M}\nconst a={{h:30}};export{{a}};", f"{_I}\n{_M}\nconst a={{h:365}};export{{a}};",
     ["@@ -3 +3 @@", "-const a={h:30};export{a};", NL, "+const a={h:365};export{a};", NL]),
    ("the new side drops the final newline", 3, f"{_I}\n{_M}\nconst a=1;\n", f"{_I}\n{_M}\nconst a=1;",
     ["@@ -1,3 +1,3 @@", " " + _I, " " + _M, "-const a=1;", "+const a=1;", NL]),
    ("the new side adds a final newline", 3, f"{_I}\n{_M}\nconst a=1;", f"{_I}\n{_M}\nconst a=1;\n",
     ["@@ -1,3 +1,3 @@", " " + _I, " " + _M, "-const a=1;", NL, "+const a=1;"]),
    ("an unchanged last line as context, no final newline", 1,
     f"{_I}\n{_M}\nconst a=1;\nexport{{a}};", f"{_I}\n{_M}\nconst a=2;\nexport{{a}};",
     ["@@ -2,3 +2,3 @@", " " + _M, "-const a=1;", "+const a=2;", " export{a};", NL]),
    ("a hunk above a last line without newline (no marker)", 1,
     f"{_I}\n{_M}\nconst a=1;\nconst b=2;\nexport{{a,b}};", f"{_J}\n{_M}\nconst a=1;\nconst b=2;\nexport{{a,b}};",
     ["@@ -1,2 +1,2 @@", "-" + _I, "+" + _J, " " + _M]),
    ("two hunks, the second at the end", 1,
     f"{_I}\n{_M}\nconst a=1;\nconst b=2;\nconst c=3;\nconst d=4;\nexport{{a}};",
     f"{_J}\n{_M}\nconst a=1;\nconst b=2;\nconst c=3;\nconst d=4;\nexport{{a,d}};",
     ["@@ -1,2 +1,2 @@", "-" + _I, "+" + _J, " " + _M, "@@ -6,2 +6,2 @@", " const d=4;", "-export{a};", NL,
      "+export{a,d};", NL]),
    ("the last line deleted, -U0", 0, f"{_I}\n{_M}\nconst a=1;\nexport{{a}};", f"{_I}\n{_M}\nconst a=1;\n",
     ["@@ -4 +3,0 @@", "-export{a};", NL]),
    ("lines appended after a last line without newline", 3, f"{_I}\n{_M}\nconst a=1;",
     f"{_I}\n{_M}\nconst a=1;\nexport{{a}};",
     ["@@ -1,3 +1,4 @@", " " + _I, " " + _M, "-const a=1;", NL, "+const a=1;", "+export{a};", NL]),
    ("a one-line file", 3, "export const o=1;", "export const o=2;",
     ["@@ -1 +1 @@", "-export const o=1;", NL, "+export const o=2;", NL]),
]


def gnu_case_diff(hunk_lines):
    return "\n".join(["--- a/dist/thing-BBBBBBBB.mjs", "+++ b/dist/thing-BBBBBBBB.mjs", *hunk_lines]) + "\n"


def gnu_diff_version():
    try:
        r = subprocess.run(["diff", "--version"], capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 and "GNU diffutils" in r.stdout else None


class NoFinalNewlineTests(DistPatchCase):
    """Dist files without a final newline (most chunks of 2026.11.10) and diff's no-newline marker."""

    def nonl_stock(self, old=None):
        """thing-BBBBBBBB.mjs as the 2026.11.10 dist ships its chunks: one line per module, no final newline."""
        if old is None:
            old = f"{_I}\n{NONL_REGION}\nconst a={{enabled:true,halfLifeDays:30}};export{{a}};"
        self.write("dist/thing-BBBBBBBB.mjs", old)
        self.write_ownership(stock=sha(old.encode()))
        self.write_inventory()
        return old

    def apply_case(self, old, new, diff):
        self.nonl_stock(old)
        self.add_patch(new, diff=diff, region=NONL_REGION if NONL_REGION in old.split("\n") else None)
        self.run_patch()
        body = (self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes()
        self.assertEqual(body, new.encode())
        self.assertEqual(self.inventory()["dist/thing-BBBBBBBB.mjs"]["sha256"], sha(body))
        self.assertEqual(self.ownership()["thing-BBBBBBBB.mjs"]["sha256"], sha(body))

    def assert_refused_nonl(self, fragment, old):
        with self.assertRaises(P.PatchError) as cm:
            self.run_patch()
        self.assertIn(fragment, str(cm.exception))
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes(), old.encode())
        self.assertEqual(self.inventory()["dist/thing-BBBBBBBB.mjs"]["sha256"], sha(old.encode()))

    def test_gnu_diff_cases(self):
        for case, _n, old, new, hunk in GNU_DIFF_CASES:
            with self.subTest(case=case):
                self.apply_case(old, new, gnu_case_diff(hunk))

    @unittest.skipUnless(gnu_diff_version(), "GNU diff is not installed")
    def test_fixtures_are_gnu_diff_output(self):
        # the fixtures above are what `diff -U<n>` prints, and every context width applies to the same result
        for case, n, old, new, hunk in GNU_DIFF_CASES:
            with self.subTest(case=case):
                a, b = self.tmp / "gnu-a", self.tmp / "gnu-b"
                a.write_bytes(old.encode())
                b.write_bytes(new.encode())
                for u in (n, 0, 1, 2, 3):
                    r = subprocess.run(["diff", f"-U{u}", "--label", "a/dist/thing-BBBBBBBB.mjs", "--label",
                                        "b/dist/thing-BBBBBBBB.mjs", str(a), str(b)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 1, r.stderr)
                    if u == n:
                        self.assertEqual(r.stdout, gnu_case_diff(hunk))
                    self.apply_case(old, new, r.stdout)

    def test_no_newline_marker_must_match_the_file(self):
        old = self.nonl_stock()
        new = old.replace("halfLifeDays:30", "halfLifeDays:365")
        hunk = ("--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -3 +3 @@\n"
                "-const a={enabled:true,halfLifeDays:30};export{a};\n<OLD>"
                "+const a={enabled:true,halfLifeDays:365};export{a};\n<NEW>")
        marker = NL + "\n"
        # the last line without its marker claims a final newline the file does not have
        self.add_patch(new, diff=hunk.replace("<OLD>", "").replace("<NEW>", marker), region=NONL_REGION)
        self.assert_refused_nonl("does not match the file's final newline", old)
        self.add_patch(new, diff=hunk.replace("<OLD>", "").replace("<NEW>", ""), region=NONL_REGION)
        self.assert_refused_nonl("does not match the file's final newline", old)
        # a marker on the old side only: the new side adds the final newline (another result than patched_sha256)
        self.add_patch(new, diff=hunk.replace("<OLD>", marker).replace("<NEW>", ""), region=NONL_REGION)
        self.assert_refused_nonl("expected " + sha(new.encode()), old)
        self.add_patch(new + "\n", diff=hunk.replace("<OLD>", marker).replace("<NEW>", ""), region=NONL_REGION)
        self.run_patch()
        self.assertEqual((self.pkg / "dist/thing-BBBBBBBB.mjs").read_bytes(), (new + "\n").encode())

    def test_marker_on_a_hunk_that_does_not_reach_the_end(self):
        old = self.nonl_stock()
        new = old.replace(_I, _J)
        d = f"--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -1 +1 @@\n-{_I}\n{NL}\n+{_J}\n{NL}\n"
        self.add_patch(new, diff=d, region=NONL_REGION)
        self.assert_refused_nonl("does not match the file's final newline", old)

    def test_insertion_after_a_last_line_without_newline(self):
        # diff never writes this (the last line itself changes); the patcher does not guess where the newline goes
        old = self.nonl_stock()
        d = "--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -3,0 +4 @@\n+export{b};\n"
        self.add_patch(old + "\nexport{b};\n", diff=d, region=NONL_REGION)
        self.assert_refused_nonl("does not match the file's final newline", old)

    def test_misplaced_no_newline_marker(self):
        old = self.nonl_stock()
        head = "--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n"
        for case, body in (("after a removed line that is not the old side's last",
                            f"@@ -1,2 +1,2 @@\n-{_I}\n{NL}\n+{_J}\n {NONL_REGION}\n"),
                           ("first in the hunk", f"@@ -1,2 +1,2 @@\n{NL}\n-{_I}\n+{_J}\n {NONL_REGION}\n"),
                           ("twice after one line", f"@@ -3 +3 @@\n-x\n{NL}\n{NL}\n+y\n{NL}\n")):
            with self.subTest(case=case):
                self.add_patch(old, diff=head + body, region=NONL_REGION)
                self.assert_refused_nonl("misplaced no-newline marker", old)

    def test_hunk_after_the_end_of_the_file(self):
        old = self.nonl_stock()
        d = (f"--- a/dist/thing-BBBBBBBB.mjs\n+++ b/dist/thing-BBBBBBBB.mjs\n@@ -3 +3 @@\n-x\n{NL}\n+y\n{NL}\n"
             "@@ -4 +4 @@\n-z\n+w\n")
        self.add_patch(old, diff=d, region=NONL_REGION)
        self.assert_refused_nonl("a hunk follows the end of the file", old)


class MainTests(DistPatchCase):
    def test_exit_codes(self):
        self.add_patch(STOCK.replace("30", "365"), version="2026.10.7")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(P.main(["--no-node-check", str(self.pkg), str(self.patches)]), 1)
            self.assertEqual(P.main([str(self.pkg)]), 2)
        self.assertIn("FAILED: patches are for OpenClaw 2026.10.7", err.getvalue())
        self.add_patch(STOCK.replace("30", "365"))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(P.main(["--no-node-check", str(self.pkg), str(self.patches)]), 0)


# The patches each shipped set carries, per OpenClaw version. A new set, or dropping a patch because
# OpenClaw fixed it, is a deliberate edit here (with the reason in CHANGELOG.md).
_HOTFIX_2026_10 = {"memory-search-half-life", "telegram-voice-text-first", "telegram-delivery-live-custody",
                   "telegram-notice-live-guard", "telegram-fetch-fresh-audio",
                   "telegram-reply-self-audio"}  # TG-20261112, not fixed upstream through 2026.12.27
# 2026.11.4 keeps all six: its own live-send guard (hasActiveDirectPendingFinalDelivery, cf9a023c222a) ends at the
# custody release, before the canonical settlement, so telegram-delivery-live-custody and telegram-notice-live-guard
# stay (openclaw/openclaw#154417 is not in 2026.11.4); the other four regions are unchanged from 2026.11.3.
# 2026.11.10 drops telegram-delivery-live-custody and telegram-notice-live-guard: openclaw/openclaw#154417
# (f6f7252001c1) releases the custody only after the canonical settlement and the notice checks the active delivery
# itself. It needs no gateway-capability-path-guard either: it carries openclaw/openclaw#190863 itself (d4c687ac8c97),
# which GATEWAY_PATH_TESTS checks. Its dist is one line per module ('//!<source path>' markers, mostly no final
# newline), see oc_dist_patch.py. The 2026.11.8 set (with the #190863 backport) was never shipped and is removed.
# It adds doctor-restore-env-refs-deferral (openclaw/openclaw#205695, fixed upstream in 2026.12.3 by #211459): doctor's
# config repair after the codex refresh fails without it on an update from 2026.11.4 (rehearsal on 2026.11.10).
# 2026.11.11 keeps the same five (the patched modules are unchanged; only chunk names differ); the 2026.11.10 set
# was never shipped and is removed.
# 2026.11.13 keeps the same five again (#205695 is still open): its fetch.ts and bot-message-context.session.ts
# changed around the patched statements, so those two patches are derived anew; 2026.11.12 was skipped.
# 2026.12.3 (the 2026.12 line; 2026.12.1 was skipped, the 2026.12.2 set was never shipped and is removed) drops
# doctor-restore-env-refs-deferral: openclaw/openclaw#211459 (709753704e0) moves the reference restoration into
# withPluginContracts itself, the same change as the patch. The other four are the 2026.11.13 edits at their new
# place: memory-search.ts, fetch.ts and bot-message-context.session.ts are unchanged, send-message.ts changed outside
# sendMediaBatch (chunk names, and in the session module two renamed locals).
# 2026.12.10 (2026.12.6 to 2026.12.9 skipped; the 2026.12.8 set was never shipped and is renamed) keeps the same four:
# none is fixed upstream, the patched lines are unchanged apart from chunk names and import order.
# 2026.12.14 (2026.12.12 and 2026.12.13 skipped; the 2026.12.11 set was never shipped and is renamed) keeps the same four
# again: none is fixed upstream; send-message.ts and fetch-transport.ts changed around the patched statements (renamed
# minified locals; a getFile retry), so those two patches are derived anew, the other two modules are unchanged.
# 2026.12.16 (2026.12.15 skipped) keeps the same four: none is fixed upstream, the four patched modules are
# byte-identical to 2026.12.14 apart from chunk names, so the same edits apply at the new chunk names.
# 2026.12.17 keeps the same four for the same reason: none is fixed upstream, and the four patched modules are
# byte-identical to 2026.12.16 apart from chunk names.
# 2026.12.18 keeps the same four: none is fixed upstream; three patched modules are unchanged apart from chunk names,
# and in the reply-chain module only the minified locals were renamed, so that patch makes the same edits with the new names.
# 2026.12.19 keeps the same four: none is fixed upstream, and the four patched modules are unchanged from 2026.12.18 apart
# from chunk names (the Telegram setup probe's own copy of fetch-transport.ts only calls getMe and stays unpatched).
# 2026.12.21 (2026.12.20 skipped) keeps the four: memory-search and fetch-transport are re-derived unchanged,
# telegram-reply-self-audio makes the same edits with renamed locals, and telegram-voice-text-first is rewritten for the
# new media batching of #230835 (the voice-privacy fallback is upstream now, the text-first order is not).
# 2026.12.22 keeps the four: memory-search, fetch-transport and the reply-chain module are unchanged from 2026.12.21
# apart from chunk names; send-prepared.ts now retries a voice message the recipient refuses as a document (#232343) and
# send-message.ts only turns that off for a spoken reply, so telegram-voice-text-first makes the same edits.
# 2026.12.24 (2026.12.23 skipped) keeps the four: send-message.ts, send-prepared.ts, fetch-transport.ts and the
# reply-chain module are unchanged from 2026.12.22 apart from chunk names; memory-search.ts changed (the embedding
# selection moved into its own function, renamed locals) but still hard-codes the 30-day half-life once, so the
# anchored edit is re-derived. The setup probe's copy of fetch-transport.ts has a new name and sha256 (probe.ts gained
# exports for the new bot-settings setup chunk); its fetch-transport.ts region is unchanged and stays unpatched.
# 2026.12.25 keeps the four: all patched modules are unchanged from 2026.12.24 apart from chunk names.
# 2026.12.27 (2026.12.26 skipped) keeps the four with the same edits. fetch-transport.ts gained a polling retry after a
# TLS record error (openclaw/openclaw#222233) and its export letters moved, so send's import edit is re-derived; the
# bot-message chunk changed outside the reply-media region (direct-message topics, live-preview rejection).
_HOTFIX_2026_11_10 = (_HOTFIX_2026_10 - {"telegram-delivery-live-custody", "telegram-notice-live-guard"}) | {
    "doctor-restore-env-refs-deferral"}
_HOTFIX_2026_12 = _HOTFIX_2026_11_10 - {"doctor-restore-env-refs-deferral"}
EXPECTED_PATCHES = {
    "2026.10.4": _HOTFIX_2026_10,  # 0.5.94-full4: rollback and emergency builds
    "2026.11.4": _HOTFIX_2026_10,  # 0.5.94-full6: rollback and emergency builds
    "2026.11.11": _HOTFIX_2026_11_10,  # 0.5.94-full7 (the version full8 updates from): rollback and emergency builds
    "2026.11.13": _HOTFIX_2026_11_10,  # 0.5.94-full8 (the version 0.5.99-full1 updates from): rollback, emergency builds
    "2026.12.3": _HOTFIX_2026_12,  # 0.5.99-full1 (the version 0.5.99-full2 updates from): rollback, emergency builds
    "2026.12.4": _HOTFIX_2026_12,  # 0.5.99-full2 (the version 0.5.99-full3 updates from): rollback, emergency builds
    "2026.12.5": _HOTFIX_2026_12,  # 0.5.99-full3 (the version 0.5.99-full4 updates from): rollback, emergency builds
    "2026.12.10": _HOTFIX_2026_12,  # 0.5.99-full4 (the version 0.5.99-full5 updates from): rollback, emergency builds
    "2026.12.14": _HOTFIX_2026_12,  # 0.5.99-full5 (the version 0.5.99-full6 updates from): rollback, emergency builds
    "2026.12.16": _HOTFIX_2026_12,  # 0.5.99-full6 (the version 0.5.99-full7 updates from): rollback, emergency builds
    "2026.12.17": _HOTFIX_2026_12,  # 0.5.99-full7 (the version 0.5.99-full8 updates from): rollback, emergency builds
    "2026.12.18": _HOTFIX_2026_12,  # 0.5.99-full8 (the version 0.5.99-full9 updates from): rollback, emergency builds
    "2026.12.19": _HOTFIX_2026_12,  # 0.5.99-full9 (the version 0.5.99-full10 updates from): rollback, emergency builds
    "2026.12.21": _HOTFIX_2026_12,  # 0.5.99-full10 (the version 0.5.99-full11 updates from): rollback, emergency builds
    "2026.12.22": _HOTFIX_2026_12,  # 0.5.99-full11 (the version 0.5.99-full12 updates from): rollback, emergency builds
    "2026.12.24": _HOTFIX_2026_12,  # 0.5.99-full12 (the version 0.5.99-full13 updates from): rollback, emergency builds
    "2026.12.25": _HOTFIX_2026_12,  # 0.5.99-full13 (the version 0.5.99-full14 updates from): rollback, emergency builds
    "2026.12.27": _HOTFIX_2026_12,  # the image default (Dockerfile ARG OPENCLAW_VERSION), from 0.5.99-full14
}
# Telegram patches whose regression tests are one file for all versions (it maps each version to the patched chunk)
# instead of a part of tests/oc_patches/telegram_hotfix_<version>.test.mjs.
CROSS_VERSION_TESTS = {"telegram-reply-self-audio": "telegram_reply_self_audio.test.mjs"}
# Versions whose own OpenClaw code holds the capability-scoped path check (openclaw/openclaw#190863), with the chunk
# tests/oc_patches/gateway_capability_path_<version>.test.mjs runs: it checks the stock function still marks the
# ambiguous scoped paths as malformed (the gateway answers 400, server-http-request.ts:283-286).
GATEWAY_PATH_TESTS = {"2026.11.11": "plugin-node-capability-C3FKPhfC.mjs",
                      "2026.11.13": "plugin-node-capability-C3FKPhfC.mjs",  # the chunk is byte-identical
                      "2026.12.3": "plugin-node-capability-C3FKPhfC.mjs",  # and again (also in 2026.12.2)
                      "2026.12.4": "plugin-node-capability-C3FKPhfC.mjs",
                      "2026.12.5": "plugin-node-capability-C3FKPhfC.mjs",
                      "2026.12.10": "plugin-node-capability-C3FKPhfC.mjs",  # byte-identical to 2026.12.8
                      "2026.12.14": "plugin-node-capability-Bm6dJr_K.mjs",  # the module is byte-identical to 2026.12.10
                      "2026.12.16": "plugin-node-capability-Bm6dJr_K.mjs",  # the chunk is byte-identical to 2026.12.14
                      "2026.12.17": "plugin-node-capability-Bm6dJr_K.mjs",  # and again
                      "2026.12.18": "plugin-node-capability-BFk_C7G2.mjs",  # new chunk name, the module is unchanged
                      "2026.12.19": "plugin-node-capability-BFk_C7G2.mjs",  # byte-identical to 2026.12.18
                      "2026.12.21": "plugin-node-capability-BFk_C7G2.mjs",  # and again
                      "2026.12.22": "plugin-node-capability-BFk_C7G2.mjs",  # byte-identical to 2026.12.21
                      "2026.12.24": "plugin-node-capability-BFk_C7G2.mjs",  # byte-identical to 2026.12.22
                      "2026.12.25": "plugin-node-capability-BFk_C7G2.mjs",  # byte-identical to 2026.12.24
                      "2026.12.27": "plugin-node-capability-BFk_C7G2.mjs"}  # byte-identical to 2026.12.27
GATEWAY_PATH_GUARD = b"/^\\/(?:\\/|%2f|%5c)/i.test("  # the minified guard from 2026.11.10 (plugin-node-capability.ts:344)


def dockerfile_arg(name):
    for line in (ADDON / "Dockerfile").read_text().splitlines():
        if line.startswith(f"ARG {name}="):
            return line.split("=", 1)[1]
    raise AssertionError(f"Dockerfile has no ARG {name}")


class RepoPatchSetTests(unittest.TestCase):
    """The patch sets shipped in oc-patches/ are well-formed (no OpenClaw package needed)."""

    def patch_sets(self):
        root = ADDON / "oc-patches"
        return [(d, P.load_manifest(str(d))) for d in sorted(d for d in root.iterdir() if d.is_dir())]

    def test_every_set_carries_the_expected_patches_with_notes(self):
        sets = self.patch_sets()
        self.assertEqual({d.name for d, _man in sets}, set(EXPECTED_PATCHES),
                         "oc-patches/ and EXPECTED_PATCHES name different OpenClaw versions")
        for d, man in sets:
            with self.subTest(version=d.name):
                self.assertEqual({e["name"] for e in man["patches"]}, EXPECTED_PATCHES[d.name])
                for e in man["patches"]:
                    self.assertTrue(isinstance(e.get("note"), str) and e["note"].strip(), e["name"])

    def test_hotfix_test_file_per_patch_set(self):
        for d, man in self.patch_sets():
            telegram = [e for e in man["patches"] if e["name"].startswith("telegram-")]
            if not telegram:
                continue
            with self.subTest(version=d.name):
                for e in telegram:
                    chunk = os.path.basename(e["file"])
                    cross = CROSS_VERSION_TESTS.get(e["name"])
                    js = ADDON / "tests" / "oc_patches" / (cross or f"telegram_hotfix_{d.name}.test.mjs")
                    self.assertTrue(js.is_file(), f"{js.name} missing for {e['name']} in oc-patches/{d.name}")
                    named = f"'{d.name}': '{chunk}'" if cross else f"'{chunk}'"
                    self.assertIn(named, js.read_text(), f"{js.name} does not name {e['file']} for {d.name}")

    def test_doctor_patch_has_its_test_file(self):
        # doctor-restore-env-refs-deferral runs the real planConfigRepair in a vm (with a stock negative control)
        for d, man in self.patch_sets():
            for e in man["patches"]:
                if e["name"] != "doctor-restore-env-refs-deferral":
                    continue
                with self.subTest(version=d.name):
                    js = ADDON / "tests" / "oc_patches" / f"doctor_restore_env_refs_{d.name}.test.mjs"
                    self.assertTrue(js.is_file(), f"{js.name} missing for oc-patches/{d.name}")
                    self.assertIn(f"'{os.path.basename(e['file'])}'", js.read_text())

    def test_gateway_path_check_has_its_test_file(self):
        # a set that backports #190863 (gateway-capability-path-guard) or a version that carries it upstream has
        # gateway_capability_path_<version>.test.mjs naming the chunk; the image default is one of them
        tested = set()
        for d, man in self.patch_sets():
            guard = [e for e in man["patches"] if e["name"] == "gateway-capability-path-guard"]
            chunk = os.path.basename(guard[0]["file"]) if guard else GATEWAY_PATH_TESTS.get(d.name)
            if not chunk:
                continue
            with self.subTest(version=d.name):
                self.assertFalse(guard and d.name in GATEWAY_PATH_TESTS, "a version needs the backport or has the fix")
                js = ADDON / "tests" / "oc_patches" / f"gateway_capability_path_{d.name}.test.mjs"
                self.assertTrue(js.is_file(), f"{js.name} missing for oc-patches/{d.name}")
                self.assertIn(f"'{chunk}'", js.read_text())
                tested.add(d.name)
        self.assertIn(dockerfile_arg("OPENCLAW_VERSION"), tested)

    def test_no_tests_for_a_removed_set(self):
        for js in sorted((ADDON / "tests" / "oc_patches").glob("*.test.mjs")):
            m = re.search(r"_(\d{4}\.\d+\.\d+)\.test\.mjs$", js.name)
            if m:
                self.assertIn(m.group(1), EXPECTED_PATCHES, f"{js.name} tests a version without a patch set")
        cross = (ADDON / "tests" / "oc_patches" / CROSS_VERSION_TESTS["telegram-reply-self-audio"]).read_text()
        named = set(re.findall(r"^  '(\d{4}\.\d+\.\d+)': 'bot-message-", cross, re.M))
        self.assertEqual(named, {v for v, names in EXPECTED_PATCHES.items() if "telegram-reply-self-audio" in names})

    def test_dockerfile_default_pin_has_patch_set_and_lockstep_plugins(self):
        version = dockerfile_arg("OPENCLAW_VERSION")
        self.assertTrue((ADDON / "oc-patches" / version / "manifest.json").is_file(),
                        f"Dockerfile pins OpenClaw {version} but oc-patches/{version}/ is missing")
        self.assertEqual(dockerfile_arg("BRAVE_PLUGIN_VERSION"), "${OPENCLAW_VERSION}")
        docker = (ADDON / "Dockerfile").read_text()
        for plugin, ver in (("brave-plugin", "BRAVE_PLUGIN_VERSION"), ("codex", "OPENCLAW_VERSION"),
                            ("acpx", "OPENCLAW_VERSION")):
            self.assertIn(f'test "$(npm view "@openclaw/{plugin}@${{{ver}}}" version)" = "${{{ver}}}"', docker,
                          f"the image build does not check @openclaw/{plugin} at the pinned version")
        brave_block = (ADDON / "run.sh").read_text().split("ensure_brave_plugin() {", 1)[0][-1500:]
        self.assertNotRegex(brave_block, r"OPENCLAW_RUNTIME_VERSION:-\d", "run.sh hard-codes a Brave fallback version")

    def test_manifests_and_diffs_parse(self):
        root = ADDON / "oc-patches"
        dirs = sorted(d for d in root.iterdir() if d.is_dir())
        self.assertTrue(dirs)
        for d in dirs:
            with self.subTest(version=d.name):
                man = P.load_manifest(str(d))
                self.assertEqual(man["openclaw_version"], d.name)
                for e in man["patches"]:
                    hunks = P.parse_diff((d / e["diff"]).read_text(), e["file"])
                    self.assertTrue(hunks)
                    for key in ("stock_sha256", "patched_sha256"):
                        self.assertRegex(e[key], r"^[0-9a-f]{64}$")
                listed = {e["diff"] for e in man["patches"]} | {"manifest.json"}
                self.assertEqual({p.name for p in d.iterdir()} - listed, set(), "unlisted files in " + d.name)

    @unittest.skipUnless(os.environ.get("OC_DIST_PATCH_REAL_PKG"), "set OC_DIST_PATCH_REAL_PKG to an unpacked "
                         "openclaw package to apply the shipped patch set to a copy")
    def test_real_package(self):
        # The patch set is chosen by the package's own version; OC_DIST_PATCH_NODE_CHECK=0 skips
        # `node --check` where node is missing or must not be run.
        src = Path(os.environ["OC_DIST_PATCH_REAL_PKG"])
        version = json.loads((src / "package.json").read_text())["version"]
        patch_dir = ADDON / "oc-patches" / version
        self.assertTrue((patch_dir / "manifest.json").is_file(), f"no oc-patches/{version}/ for {src}")
        man = P.load_manifest(str(patch_dir))
        self.assertEqual({e["name"] for e in man["patches"]}, EXPECTED_PATCHES[version])
        node_check = os.environ.get("OC_DIST_PATCH_NODE_CHECK", "1") != "0"
        tmp = Path(tempfile.mkdtemp(prefix="oc-dist-patch-real-"))
        try:
            shutil.copytree(src, tmp / "pkg", symlinks=True,
                            ignore=lambda d, names: ["node_modules"] if Path(d) == src else [])
            P.apply_all(str(tmp / "pkg"), str(patch_dir), node_check=node_check, log=lambda _m: None)
            for e in man["patches"]:
                self.assertEqual(sha((tmp / "pkg" / e["file"]).read_bytes()), e["patched_sha256"], e["name"])
            with self.assertRaisesRegex(P.PatchError, "is not the stock file"):
                P.apply_all(str(tmp / "pkg"), str(patch_dir), node_check=False, log=lambda _m: None)
            if version in GATEWAY_PATH_TESTS:
                # the upstream #190863 guard is in the stock chunk the gateway path test slices
                chunk = (src / "dist" / GATEWAY_PATH_TESTS[version]).read_bytes()
                self.assertEqual(chunk.count(GATEWAY_PATH_GUARD), 1)
                self.assertIn(b"\n//!src/gateway/plugin-node-capability.ts\n", chunk)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
