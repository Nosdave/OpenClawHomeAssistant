#!/usr/bin/env python3
"""
Apply the add-on's patches to the installed OpenClaw dist (image build only; stdlib, Python 3.11).

usage: oc_dist_patch.py [--no-node-check] PKG_DIR PATCH_DIR

PATCH_DIR/manifest.json names the OpenClaw version the patches are for and, per patch, the dist
file, its sha256 before and after, and a unified diff (one file per diff, paths a/<file> b/<file>):

  {"openclaw_version": "2026.11.10",
   "patches": [{"name": "...", "file": "dist/x-HASH.mjs", "region": "//!src/....ts",
                "stock_sha256": "...", "patched_sha256": "...", "diff": "x.patch"}]}

The optional "region" is a module marker line that must be in exactly that one dist file
("//!<source path>" from 2026.11.10, "//#region <source path>" before), of all .mjs, .js and .cjs
files below dist/. A second copy of the module is refused unless the entry lists it, with its stock
sha256, in "unpatched_copies" ({"dist/<path>": "<sha256>"}): a copy reviewed as not needing the patch
(for example a setup probe that never runs the patched code path) stays stock, and a changed copy
fails the build until it is reviewed again. An empty "patches" list
states that this OpenClaw version needs none. Lines are separated by "\\n" only, in the dist files
and in the diffs (derive diffs with `diff -u` or `git diff --no-index`). A dist file may lack the
final newline (most chunks of the 2026.11.10 dist do): a hunk that ends at such a last line must
carry diff's "\\ No newline at end of file" after it, and the patched file keeps or drops the final
newline as the new side says. Every check fails the build instead of skipping a patch: another
OpenClaw version, a missing, empty or re-packed file, a region that is not in exactly that one
file (apart from the listed unpatched copies, each of them unchanged), a hunk whose context is not at the stated line (no offset, no fuzz), a no-newline marker that
does not match the file, or a result that is not byte-identical to patched_sha256. All checks,
including `node --check` of the patched files, run before the first file is replaced.
OpenClaw's content inventory (dist/postinstall-content-inventory.json) and the chunk hashes in
dist/runtime-dependency-ownership.json are updated for the patched files; then every inventory
entry is re-checked (path, sha256, size, exact exec bits).
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

INVENTORY = "dist/postinstall-content-inventory.json"
OWNERSHIP = "dist/runtime-dependency-ownership.json"
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class PatchError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def safe_rel(rel):
    """A package-relative path below dist/, without .. or absolute parts."""
    if not isinstance(rel, str) or not rel.startswith("dist/") or rel.startswith("/") \
            or any(p in ("", ".", "..") for p in rel.split("/")):
        raise PatchError(f"unsafe dist path {rel!r}")
    return rel


def read_regular(path):
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode):
        raise PatchError(f"{path} is not a regular file")
    with open(path, "rb") as f:
        return f.read(), st


def parse_diff(text, rel):
    """The hunks of a single-file unified diff for a/<rel> -> b/<rel>.

    The diff must start with its two header lines. Hunk bodies are read by their declared line
    counts (so a removed line that starts with "-- " is not taken for a header), the new-side
    start line must agree with the old side, and nothing may follow the last hunk.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 3 or not lines[0].startswith("--- ") or not lines[1].startswith("+++ "):
        raise PatchError(f"diff for {rel} must start with its '--- a/' and '+++ b/' header lines")
    old_name = lines[0][4:].split("\t")[0]
    new_name = lines[1][4:].split("\t")[0]
    if old_name != f"a/{rel}" or new_name != f"b/{rel}":
        raise PatchError(f"diff names {old_name} -> {new_name}, expected a/{rel} -> b/{rel}")
    hunks, i, delta = [], 2, 0
    while i < len(lines):
        m = HUNK_RE.match(lines[i])
        if not m:
            what = "a second file" if lines[i].startswith("--- ") else "unexpected diff line"
            raise PatchError(f"diff for {rel}: {what} at line {i + 1}: {lines[i][:60]!r}")
        old_start, old_len = int(m.group(1)), int(m.group(2) or "1")
        new_start, new_len = int(m.group(3)), int(m.group(4) or "1")
        first_old = old_start if old_len else old_start + 1
        first_new = new_start if new_len else new_start + 1
        if first_new != first_old + delta:
            raise PatchError(f"diff for {rel}: hunk at -{old_start} has new start +{new_start}, "
                             f"expected +{first_old + delta - (0 if new_len else 1)}")
        old, new, i = [], [], i + 1
        old_eof = new_eof = False  # "\ No newline at end of file" after the old / new side's last line
        while len(old) < old_len or len(new) < new_len:
            if i >= len(lines):
                raise PatchError(f"diff for {rel}: hunk at -{old_start} has wrong line counts")
            ln = lines[i]
            if ln.startswith("\\"):
                raise PatchError(f"diff for {rel}: hunk at -{old_start}: misplaced no-newline marker")
            tag, body = ln[:1], ln[1:]
            if tag == " " and len(old) < old_len and len(new) < new_len:
                old.append(body)
                new.append(body)
            elif tag == "-" and len(old) < old_len:
                old.append(body)
            elif tag == "+" and len(new) < new_len:
                new.append(body)
            else:
                raise PatchError(f"diff for {rel}: hunk at -{old_start} has wrong line counts "
                                 f"(line {i + 1}: {ln[:60]!r})")
            i += 1
            if i < len(lines) and lines[i].startswith("\\"):
                # the line just read is the last line of its side(s), without a newline
                ends_old = tag in " -" and len(old) == old_len and not old_eof
                ends_new = tag in " +" and len(new) == new_len and not new_eof
                if not (ends_old if tag == "-" else ends_new if tag == "+" else ends_old and ends_new):
                    raise PatchError(f"diff for {rel}: hunk at -{old_start}: misplaced no-newline marker")
                old_eof, new_eof = old_eof or tag in " -", new_eof or tag in " +"
                i += 1
        if i < len(lines) and lines[i].startswith("\\"):
            raise PatchError(f"diff for {rel}: hunk at -{old_start}: misplaced no-newline marker")
        if (old_eof or new_eof) and i < len(lines):
            raise PatchError(f"diff for {rel}: a hunk follows the end of the file")
        delta += new_len - old_len
        hunks.append((old_start, old, new, old_eof, new_eof))
    if not hunks:
        raise PatchError(f"diff for {rel} has no hunks")
    return hunks


def apply_hunks(data, hunks, rel):
    """Apply hunks exactly at their stated lines (no offset, no fuzz)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PatchError(f"{rel} is not UTF-8") from exc
    if not text:
        raise PatchError(f"{rel} is empty")
    final_nl = text.endswith("\n")
    src = (text[:-1] if final_nl else text).split("\n")
    out, pos, out_nl = [], 0, final_nl
    for old_start, old, new, old_eof, new_eof in hunks:
        at = old_start - 1 if old else old_start
        if at < pos:
            raise PatchError(f"{rel}: hunks overlap or are out of order at line {old_start}")
        if at + len(old) > len(src) or src[at:at + len(old)] != old:
            raise PatchError(f"{rel}: hunk context does not match at line {old_start}")
        ends_file = at + len(old) == len(src)
        if (old_eof != (ends_file and bool(old) and not final_nl)) or (new_eof and not ends_file) \
                or (ends_file and not old and not final_nl):
            raise PatchError(f"{rel}: hunk at line {old_start} does not match the file's final newline")
        if ends_file:
            out_nl = not new_eof if new else True
        out.extend(src[pos:at])
        out.extend(new)
        pos = at + len(old)
    out.extend(src[pos:])
    return ("\n".join(out) + ("\n" if out_nl else "")).encode("utf-8") if out else b""


def write_like(path, data, mode):
    tmp = path + ".oc-dist-patch.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_manifest(patch_dir):
    with open(os.path.join(patch_dir, "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    entries = man.get("patches")
    if not isinstance(man.get("openclaw_version"), str) or not isinstance(entries, list):
        raise PatchError("manifest needs openclaw_version and a patches list")
    seen = set()
    for e in entries:
        for key in ("name", "file", "stock_sha256", "patched_sha256", "diff"):
            if not isinstance(e.get(key), str) or not e[key]:
                raise PatchError(f"manifest entry {e.get('name')!r} lacks {key}")
        safe_rel(e["file"])
        if e["file"] in seen:
            raise PatchError(f"{e['file']} is patched twice")
        seen.add(e["file"])
        if os.path.basename(e["diff"]) != e["diff"]:
            raise PatchError(f"diff name {e['diff']!r} must be a plain file name")
        copies = e.get("unpatched_copies", {})
        if not isinstance(copies, dict) or (copies and not e.get("region")):
            raise PatchError(f"manifest entry {e['name']!r}: unpatched_copies must be an object, with a region")
        for rel, digest in copies.items():
            safe_rel(rel)
            if rel == e["file"] or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise PatchError(f"manifest entry {e['name']!r}: bad unpatched copy {rel!r}")
    return man


REGION_SCAN_SUFFIXES = (".mjs", ".js", ".cjs")


def region_files(pkg, regions):
    """{region marker line: [dist files containing it]} in one pass over dist/ and its subdirectories: every regular
    .mjs, .js and .cjs file (the dist also inlines modules, with the same markers, into .js bundles and into chunks in
    subdirectories; a second, unpatched copy of a patched module must fail the build). Links are not followed."""
    wanted = {r.encode(): r for r in regions}
    hits = {r: [] for r in regions}
    if not wanted:
        return hits
    dist = os.path.join(pkg, "dist")
    for root, dirs, files in os.walk(dist, followlinks=False):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(REGION_SCAN_SUFFIXES):
                continue
            p = os.path.join(root, name)
            if not stat.S_ISREG(os.lstat(p).st_mode):
                continue
            with open(p, "rb") as f:
                found = {wanted[ln.rstrip(b"\n")] for ln in f if ln.rstrip(b"\n") in wanted}
            rel = "dist/" + os.path.relpath(p, dist).replace(os.sep, "/")
            for r in found:
                hits[r].append(rel)
    return hits


def load_json_exact(path, dump):
    """(data, stat) of a JSON file that must round-trip byte-exactly through dump()."""
    raw, st = read_regular(path)
    data = json.loads(raw)
    if dump(data).encode() != raw:
        raise PatchError(f"{os.path.basename(path)} format changed")
    return data, st


def inventory_dump(data):
    return json.dumps(data, indent=2) + "\n"


def ownership_dump(data):
    return json.dumps(data, separators=(",", ":")) + "\n"


def stage_metadata(pkg, changed):
    """New bytes of the inventory and (if present) the ownership file for changed {rel: (stock, new_bytes)}.

    Returns [(path, bytes, mode, inventory_entries)], everything validated before any write.
    """
    inv_path = os.path.join(pkg, INVENTORY)
    inv, inv_st = load_json_exact(inv_path, inventory_dump)
    by_path = {}
    for e in inv:
        by_path.setdefault(e.get("path"), []).append(e)
    sizes = {}
    for rel, (stock, body) in changed.items():
        hits = by_path.get(rel, [])
        if len(hits) != 1 or hits[0].get("sha256") != stock:
            raise PatchError(f"unexpected content inventory entry for {rel}")
        hits[0]["sha256"], hits[0]["size"] = sha256(body), len(body)
        sizes[rel] = len(body)
    out = []
    own_path = os.path.join(pkg, OWNERSHIP)
    if os.path.lexists(own_path):
        own, own_st = load_json_exact(own_path, ownership_dump)
        chunks = own.get("chunks") if isinstance(own, dict) else None
        if not isinstance(chunks, dict):
            raise PatchError(f"{OWNERSHIP} has no chunks map")
        touched = False
        for rel, (stock, body) in changed.items():
            entry = chunks.get(rel[len("dist/"):])
            if entry is None:
                continue
            if not isinstance(entry, dict) or entry.get("sha256") != stock:
                raise PatchError(f"unexpected {OWNERSHIP} entry for {rel}")
            entry["sha256"] = sha256(body)
            touched = True
        if touched:
            own_bytes = ownership_dump(own).encode()
            old_own = read_regular(own_path)[0]
            hits = by_path.get(OWNERSHIP, [])
            if len(hits) != 1 or hits[0].get("sha256") != sha256(old_own):
                raise PatchError(f"unexpected content inventory entry for {OWNERSHIP}")
            hits[0]["sha256"], hits[0]["size"] = sha256(own_bytes), len(own_bytes)
            out.append((own_path, own_bytes, stat.S_IMODE(own_st.st_mode)))
    out.append((inv_path, inventory_dump(inv).encode(), stat.S_IMODE(inv_st.st_mode)))
    return out, inv


def recheck_inventory(pkg, inv):
    bad = []
    for e in inv:
        p = os.path.join(pkg, e["path"])
        try:
            body, est = read_regular(p)
        except (OSError, PatchError):
            bad.append(e["path"])
            continue
        if sha256(body) != e["sha256"] or len(body) != e["size"] \
                or (est.st_mode & 0o111) != (e["mode"] & 0o111):
            bad.append(e["path"])
    if bad:
        raise PatchError("content inventory mismatch: " + ", ".join(bad[:10]))


def node_check_all(staged):
    """`node --check` of every patched file, from copies outside the package."""
    tmp = tempfile.mkdtemp(prefix="oc-dist-patch-")
    try:
        for e, _path, new, _mode in staged:
            p = os.path.join(tmp, os.path.basename(e["file"]))
            with open(p, "wb") as f:
                f.write(new)
            r = subprocess.run(["node", "--check", p], capture_output=True, text=True)
            if r.returncode != 0:
                raise PatchError(f"{e['name']}: node --check failed: {(r.stderr or r.stdout).strip()[:300]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def apply_all(pkg, patch_dir, node_check=True, log=print):
    man = load_manifest(patch_dir)
    with open(os.path.join(pkg, "package.json"), encoding="utf-8") as f:
        version = json.load(f).get("version")
    if version != man["openclaw_version"]:
        raise PatchError(f"patches are for OpenClaw {man['openclaw_version']}, installed is {version}: "
                         "re-derive them for this version")
    regions = region_files(pkg, [e["region"] for e in man["patches"] if e.get("region")])
    staged = []
    for e in man["patches"]:
        rel = e["file"]
        path = os.path.join(pkg, rel)
        if e.get("region"):
            copies = e.get("unpatched_copies", {})
            hits = regions[e["region"]]
            if sorted(hits) != sorted([rel, *copies]):
                raise PatchError(f"{e['name']}: region {e['region']!r} is in {hits or 'no file'}, expected {rel}"
                                 + (f" and the unpatched copies {sorted(copies)}" if copies else ""))
            for crel, digest in sorted(copies.items()):
                cdata, _cst = read_regular(os.path.join(pkg, crel))
                if sha256(cdata) != digest:
                    raise PatchError(f"{e['name']}: unpatched copy {crel} changed (sha256 {sha256(cdata)}): "
                                     "review whether it needs the patch")
        data, st = read_regular(path)
        if sha256(data) != e["stock_sha256"]:
            raise PatchError(f"{e['name']}: {rel} is not the stock file (sha256 {sha256(data)})")
        with open(os.path.join(patch_dir, e["diff"]), encoding="utf-8", newline="") as f:
            hunks = parse_diff(f.read(), rel)
        new = apply_hunks(data, hunks, rel)
        if sha256(new) != e["patched_sha256"]:
            raise PatchError(f"{e['name']}: patched {rel} has sha256 {sha256(new)}, expected {e['patched_sha256']}")
        staged.append((e, path, new, stat.S_IMODE(st.st_mode)))
    metadata, inv = stage_metadata(pkg, {e["file"]: (e["stock_sha256"], new) for e, _p, new, _m in staged})
    if node_check and staged:
        node_check_all(staged)
    for e, path, new, mode in staged:
        write_like(path, new, mode)
        log(f"[oc-dist-patch] {e['name']}: {e['file']} patched")
    if staged:
        for path, data, mode in metadata:
            write_like(path, data, mode)
    recheck_inventory(pkg, inv)
    log(f"[oc-dist-patch] {len(staged)} file(s) patched for OpenClaw {version}; content inventory "
        f"{'updated, ' if staged else ''}{len(inv)} entries re-checked")


def main(argv):
    node_check = True
    if argv and argv[0] == "--no-node-check":
        node_check, argv = False, argv[1:]
    if len(argv) != 2:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        apply_all(argv[0], argv[1], node_check=node_check)
    except (PatchError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"[oc-dist-patch] FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
