"""Unit tests for oc_common (stdlib unittest, Python 3.11)."""

import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ADDON = Path(__file__).resolve().parent.parent
if str(ADDON) not in sys.path:
    sys.path.insert(0, str(ADDON))

import oc_common as C  # noqa: E402


def make_db(path, uv=1, tables=("t",), wal=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
    for t in tables:
        con.execute(f'CREATE TABLE "{t}" (a)')
        con.execute(f'INSERT INTO "{t}" VALUES (1)')
    con.execute(f"PRAGMA user_version={uv}")
    con.commit()
    return con


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oc-common-test-"))
        self.env = mock.patch.dict(os.environ, {
            "OPENCLAW_STATE_DIR": str(self.tmp / "config" / ".openclaw"),
            "OC_UPGRADE_DIR": str(self.tmp / "config" / ".openclaw-upgrade"),
            "OC_UPGRADE_SHARE_DIR": str(self.tmp / "share"),
            "OC_CONFIG_ROOT": str(self.tmp / "config"),
        })
        self.env.start()
        for k in ("OPENCLAW_CONFIG_PATH", "OPENCLAW_WORKSPACE_DIR"):
            os.environ.pop(k, None)
        (self.tmp / "config" / ".openclaw").mkdir(parents=True)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


class VersionTests(unittest.TestCase):
    def test_version_tuple(self):
        self.assertEqual(C.version_tuple("2026.7.35"), (2026, 7, 35, 0))
        self.assertEqual(C.version_tuple("2026.7.1-2"), (2026, 7, 1, 2))
        self.assertEqual(C.version_tuple("OpenClaw 2026.9.9 (abc123)"), (2026, 9, 9, 0))
        self.assertIsNone(C.version_tuple("nope"))
        self.assertIsNone(C.version_tuple(None))
        self.assertLess(C.version_tuple("2026.7.35"), C.version_tuple("2026.9.9"))
        self.assertEqual(C.fmt_version((2026, 7, 1, 2)), "2026.7.1-2")
        self.assertEqual(C.fmt_version(None), "unknown")


class PathsTests(TmpCase):
    def test_paths_defaults_and_overrides(self):
        p = C.paths()
        self.assertEqual(p["STATE"], self.tmp / "config" / ".openclaw")
        self.assertEqual(p["CONFIG_PATH"], self.tmp / "config" / ".openclaw" / "openclaw.json")
        self.assertEqual(p["WORKSPACE"], self.tmp / "config" / "clawd")
        self.assertEqual(p["SHARE"], self.tmp / "share")
        with mock.patch.dict(os.environ, {"OPENCLAW_CONFIG_PATH": "/x/y.json"}):
            self.assertEqual(C.paths()["CONFIG_PATH"], Path("/x/y.json"))


class SqliteTests(TmpCase):
    def test_header_and_user_version_without_wal(self):
        db = self.tmp / "a.sqlite"
        make_db(db, uv=7).close()
        self.assertEqual(C.header_user_version(db), 7)
        self.assertEqual(C.user_version(db), 7)
        self.assertIsNone(C.header_user_version(self.tmp / "missing.sqlite"))

    def test_query_ro_creates_no_companion_files(self):
        db = self.tmp / "b.sqlite"
        make_db(db, uv=1).close()
        before = sorted(os.listdir(self.tmp))
        rows = C.query_ro(db, "SELECT a FROM t WHERE a=?", (1,))
        self.assertEqual(rows, [(1,)])
        self.assertEqual(sorted(os.listdir(self.tmp)), before)

    def test_user_version_reads_wal(self):
        db = self.tmp / "w.sqlite"
        con = make_db(db, uv=1, wal=True)
        con.execute("PRAGMA wal_autocheckpoint=0")
        con.execute("PRAGMA user_version=19")
        con.commit()
        # header may still say 1 while the WAL carries 19
        self.assertEqual(C.user_version(db), 19)
        con.close()

    def test_progress_handler_aborts(self):
        db = self.tmp / "p.sqlite"
        make_db(db).close()
        with self.assertRaises(sqlite3.OperationalError):
            C.query_ro(db, "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c",
                       progress_handler=lambda: 1, progress_n=100)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_node_query_fallback_reader(self):
        db = self.tmp / "n.sqlite"
        make_db(db).close()
        try:
            rows = C.node_query(db, "SELECT a FROM t WHERE a=?", params=(1,))
        except C.NodeQueryError as exc:  # node without node:sqlite
            self.skipTest(str(exc))
        self.assertEqual(rows, [{"a": 1}])

    def test_node_query_missing_node(self):
        with mock.patch.object(C, "image_node", return_value=None):
            with self.assertRaises(C.NodeQueryError):
                C.node_query(self.tmp / "x.sqlite", "SELECT 1")

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_node_query_creates_no_companion_files(self):
        """F11: like query_ro, a DB without WAL content is opened immutable (node used to create -wal/-shm)."""
        d = self.tmp / "dir with space?#%"
        d.mkdir()
        db = d / "nq.sqlite"
        make_db(db, wal=True).close()
        self.assertEqual(sorted(os.listdir(d)), ["nq.sqlite"])
        with mock.patch.object(C, "image_node", return_value=shutil.which("node")):
            try:
                rows = C.node_query(db, "SELECT a FROM t WHERE a=?", params=(1,))
            except C.NodeQueryError as exc:  # node without node:sqlite
                self.skipTest(str(exc))
        self.assertEqual(rows, [{"a": 1}])
        self.assertEqual(sorted(os.listdir(d)), ["nq.sqlite"])

    def test_node_query_honours_the_stop_event(self):
        slow = self.tmp / "slow-node"
        slow.write_text("#!/bin/sh\nsleep 30\n")
        slow.chmod(0o755)
        ev = threading.Event()
        threading.Timer(0.3, ev.set).start()
        t0 = time.monotonic()
        with mock.patch.object(C, "image_node", return_value=str(slow)):
            with self.assertRaises(C.Stopped):
                C.node_query(self.tmp / "x.sqlite", "SELECT 1", stop_event=ev)
        self.assertLess(time.monotonic() - t0, 15)
        with mock.patch.object(C, "image_node", return_value=str(slow)):
            with self.assertRaises(C.NodeQueryError) as cm:
                C.node_query(self.tmp / "x.sqlite", "SELECT 1", timeout=1)
        self.assertIn("timed out", str(cm.exception))


class FileTests(TmpCase):
    def test_atomic_write_keeps_mode_and_defaults_0600(self):
        f = self.tmp / "new.json"
        C.atomic_write_json(f, {"a": 1})
        self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o600)
        self.assertEqual(json.loads(f.read_text()), {"a": 1})
        g = self.tmp / "existing.txt"
        g.write_text("old")
        os.chmod(g, 0o644)
        C.atomic_write_text(g, "new")
        self.assertEqual(g.read_text(), "new")
        self.assertEqual(stat.S_IMODE(os.stat(g).st_mode), 0o644)
        self.assertEqual([x for x in os.listdir(self.tmp) if x.endswith(".tmp")], [])

    def test_json_dumps_lone_surrogates(self):
        """F5: a lone UTF-16 surrogate (truncated emoji) must not make a config/session rewrite crash."""
        self.assertEqual(C.json_dumps({"a": "Grüße"}), '{\n  "a": "Grüße"\n}\n')
        text = C.json_dumps({"a": "Hallo \ud83d", "b": "Grüße"})
        text.encode("utf-8")
        self.assertEqual(json.loads(text), {"a": "Hallo \ud83d", "b": "Grüße"})
        f = self.tmp / "s.json"
        C.atomic_write_json(f, {"label": "x \udc00"})
        self.assertEqual(json.loads(f.read_bytes().decode("utf-8")), {"label": "x \udc00"})

    def test_read_json_strict(self):
        f = self.tmp / "c.json"
        with self.assertRaises(C.ConfigReadError) as cm:
            C.read_json_strict(f)
        self.assertEqual(cm.exception.kind, "missing")
        f.write_text('{ // comment\n "a": 1 }')
        with self.assertRaises(C.ConfigReadError) as cm:
            C.read_json_strict(f)
        self.assertEqual(cm.exception.kind, "unreadable")
        self.assertIn("JSON5", str(cm.exception))
        f.write_text('{"a": NaN}')
        with self.assertRaises(C.ConfigReadError):
            C.read_json_strict(f)
        f.write_text("[1]")
        with self.assertRaises(C.ConfigReadError) as cm:
            C.read_json_strict(f)
        self.assertEqual(cm.exception.kind, "not-object")
        f.write_text('{"a": 1}')
        obj, text = C.read_json_strict(f, with_text=True)
        self.assertEqual(obj, {"a": 1})
        self.assertEqual(text, '{"a": 1}')

    def test_sha256_and_walk_never_follow_symlinks(self):
        d = self.tmp / "tree"
        (d / "sub").mkdir(parents=True)
        (d / "f").write_text("x")
        os.symlink("/etc", d / "link")
        names = sorted(str(p.relative_to(d)) for p, _st in C.walk_lstat(d))
        self.assertEqual(names, ["f", "link", "sub"])
        with self.assertRaises(OSError):
            C.sha256_file(d / "link")
        ev = threading.Event()
        ev.set()
        with self.assertRaises(C.Stopped):
            C.sha256_file(d / "f", stop_event=ev)


class RuntimePackageTests(TmpCase):
    def _pkg(self, data):
        pkg = self.tmp / "pkg" / "openclaw"
        pkg.mkdir(parents=True, exist_ok=True)
        (pkg / "openclaw.mjs").write_text("")
        (pkg / "package.json").write_text(json.dumps(data))
        entry = self.tmp / "entry"
        entry.write_text(str(pkg / "openclaw.mjs") + "\n")
        return entry

    def test_runtime_package(self):
        entry = self._pkg({"version": "2026.9.9", "openclaw": {"schemaVersions": {"state": 19, "agent": 24}}})
        with mock.patch.dict(os.environ, {"OC_ADDON_ENTRY_FILE": str(entry)}):
            p = C.runtime_package()
        self.assertEqual((p["version"], p["schema_state"], p["schema_agent"]), ("2026.9.9", 19, 24))
        self.assertTrue(p["entry"].endswith("openclaw.mjs"))

    def test_runtime_package_1010_with_database_engines(self):
        """full5: OpenClaw 2026.10.10 adds openclaw.databaseEngines next to the schema targets 22/27."""
        entry = self._pkg({"version": "2026.10.10", "openclaw": {"schemaVersions": {"state": 22, "agent": 27},
                                                                 "databaseEngines": ["sqlite", "postgres"]}})
        with mock.patch.dict(os.environ, {"OC_ADDON_ENTRY_FILE": str(entry)}):
            p = C.runtime_package()
        self.assertEqual((p["version"], p["schema_state"], p["schema_agent"]), ("2026.10.10", 22, 27))

    def test_runtime_package_uses_the_recorded_image_node(self):
        """F8: a Homebrew node earlier on PATH must not run OpenClaw."""
        entry = self._pkg({"version": "2026.9.9", "openclaw": {"schemaVersions": {"state": 19, "agent": 24}}})
        image, brew = self.tmp / "usr-bin" / "node", self.tmp / "linuxbrew" / "node"
        for n in (image, brew):
            n.parent.mkdir(parents=True)
            n.write_text("#!/bin/sh\n")
            n.chmod(0o755)
        record = entry.parent / "openclaw-node"
        record.write_text(f"{image}\n")
        with mock.patch.dict(os.environ, {"OC_ADDON_ENTRY_FILE": str(entry),
                                          "PATH": f"{brew.parent}:{os.environ.get('PATH', '')}"}):
            self.assertEqual(C.runtime_package()["node"], str(image))
            self.assertEqual(C.image_node(), str(image))
            record.write_text(f"{self.tmp / 'gone'}\n")  # stale record: PATH fallback
            self.assertEqual(C.image_node(), str(brew))
            record.unlink()
            self.assertEqual(C.runtime_package()["node"], str(brew))

    def test_runtime_package_without_schema_targets(self):
        entry = self._pkg({"version": "2026.9.9"})
        with mock.patch.dict(os.environ, {"OC_ADDON_ENTRY_FILE": str(entry)}):
            with self.assertRaises(C.RuntimePackageError):
                C.runtime_package()
        with mock.patch.dict(os.environ, {"OC_ADDON_ENTRY_FILE": str(self.tmp / "nope")}):
            with self.assertRaises(C.RuntimePackageError):
                C.runtime_package()


class RuntimeCapsTests(TmpCase):
    """full5 prep: oc_common.runtime_caps, the one place that maps the bundled OpenClaw to gate behaviour."""

    ALL_OFF = dict.fromkeys(C.CAP_NAMES, False)
    AT_1005 = dict(ALL_OFF, runtime_files_retired=True, sandbox_registry_retired=True, config_api_cdpurl_retired=True)
    AT_1006 = dict(AT_1005, empty_installs_tolerated=True)
    AT_1010 = dict(AT_1006, retires_skill_proposals=True, cron_refusal=True, held_store_skip=True,
                   large_session_oom_issue=True, doctor_plugin_space=True)
    AT_1111 = dict(AT_1010, heartbeat_hours_kept=True)
    # the doctor cron inference-account migration was backported to 2026.11.2 (9716cc4c964e)
    AT_1112 = dict(AT_1111, cron_doctor_migration=True)
    AT_1113 = dict(AT_1112, memory_remote_scoped=True, output_cap_raised=True)
    # GHSA-pw3x-g8v8-fvj2 fixed on the release line in 2026.11.4 (#196984), and doctor no longer copies a catalog key
    # beside a stored SecretRef login (#179802): the bundled runtime of 0.5.94-full6
    AT_1114 = dict(AT_1113, delegated_change_approval=True, doctor_catalog_skips_store_refs=True)
    # the 2026.11.5+ release line (2026.11.8 and 2026.11.9 add nothing here)
    AT_1115 = dict(AT_1114, cron_partition_binding=True, retired_state_migrated=True, heartbeat_retired=True,
                   doctor_rc2_engine=True, workshop_drafts_dir=True, doctor_catalog_skips_shared_profile=True)
    # 2026.11.10, its own release line (0.5.94-full7 bundles its 2026.11.11): the gateway start's copy-and-swap state
    # upgrade, doctor's settled-exit watchdog, the cron changes and the skill-workshop plugin config; "-beta.1" counts
    # as 2026.11.10 (version_tuple ignores it)
    AT_11110 = dict(AT_1115, startup_state_upgrade=True, doctor_exit_watchdog=True, cron_backup_premigration=True,
                    cron_bound_live_fallbacks=True, cron_load_warn_stored_only=True, cron_doctor_binds_codex=True,
                    config_rows_openai_default=True,
                    skill_workshop_plugin_config=True)
    # 2026.11.13 (0.5.94-full8 bundles it; 2026.11.11 and 2026.11.12 add nothing here): doctor and the start warning
    # also cover saved system-event cron jobs
    AT_11113 = dict(AT_11110, cron_system_event_accounts=True)
    # the 2026.12 release line: in-place state migration at a gateway start, release launcher, plugin maintenance
    # after readiness, kept gateway command line, no implicit model, cron owners, keep-warm and Templates on
    AT_1201 = dict(AT_11113, startup_inplace_upgrade=True, release_launcher=True, gateway_plugin_maintenance=True,
                   gateway_keeps_argv=True, no_implicit_model=True, cron_owner_profiles=True,
                   keep_warm_and_templates_on=True)
    # 2026.12.9: the cron inference-account system is gone (RUNTIME_CAPS_UNTIL); jobs choose their account like a chat
    AT_1209 = dict(AT_1201, cron_refusal=False, cron_doctor_migration=False, cron_bound_live_fallbacks=False,
                   cron_load_warn_stored_only=False, cron_doctor_binds_codex=False, cron_system_event_accounts=False,
                   cron_unbound_chat_account=True)
    # 2026.12.20 (skipped; the add-on bundled 2026.12.21 and 2026.12.22 after it): Dreaming is retired
    AT_1220 = dict(AT_1209, dreaming_retired=True)
    # 2026.12.24 (2026.12.23 skipped; the add-on bundled 2026.12.25 and 2026.12.27 after it): a ready gateway deletes day-old plugin install
    # stage/rollback directories
    AT_1224 = dict(AT_1220, abandoned_installs_cleaned=True)

    def setUp(self):
        super().setUp()
        self.ff = self.tmp / "openclaw-features.json"
        self.envp = mock.patch.dict(os.environ, {"OC_ADDON_FEATURES_FILE": str(self.ff)})
        self.envp.start()

    def tearDown(self):
        self.envp.stop()
        super().tearDown()

    def test_version_boundaries(self):
        table = [("2026.9.9", self.ALL_OFF), ("2026.10.4", self.ALL_OFF), ("2026.10.5", self.AT_1005),
                 ("2026.10.5-beta.1", self.AT_1005), ("2026.10.6", self.AT_1006), ("2026.10.9", self.AT_1006),
                 ("2026.10.10", self.AT_1010), ("2026.11.0", self.AT_1010), ("2026.11.1", self.AT_1111),
                 ("2026.11.2", self.AT_1112), ("2026.11.3", self.AT_1113), ("2026.11.3-1", self.AT_1113),
                 ("2026.11.4", self.AT_1114), ("2026.11.5-beta.1", self.AT_1115), ("2026.11.5-beta.3", self.AT_1115),
                 ("2026.11.8", self.AT_1115), ("2026.11.9", self.AT_1115), ("2026.11.10-beta.1", self.AT_11110),
                 ("2026.11.10", self.AT_11110), ("2026.11.11", self.AT_11110), ("2026.11.12", self.AT_11110),
                 ("2026.11.13", self.AT_11113), ("2026.12.1-beta.1", self.AT_1201),
                 ("2026.12.1", self.AT_1201), ("2026.12.2", self.AT_1201), ("2026.12.3", self.AT_1201),
                 ("2026.12.4", self.AT_1201), ("2026.12.5", self.AT_1201),
                 ("2026.12.7", self.AT_1201), ("2026.12.8", self.AT_1201), ("2026.12.9-beta.1", self.AT_1209),
                 ("2026.12.9", self.AT_1209), ("2026.12.10", self.AT_1209), ("2026.12.11", self.AT_1209), ("2026.12.14", self.AT_1209),
                 ("2026.12.16", self.AT_1209), ("2026.12.17", self.AT_1209), ("2026.12.18", self.AT_1209), ("2026.12.19", self.AT_1209), ("2026.12.20", self.AT_1220), ("2026.12.21", self.AT_1220), ("2026.12.22", self.AT_1220),
                 ("2026.12.23", self.AT_1220), ("2026.12.24", self.AT_1224), ("2026.12.25", self.AT_1224), ("2026.12.26", self.AT_1224), ("2026.12.27", self.AT_1224),
                 ("2027.1.1", self.AT_1224)]
        for version, want in table:
            with self.subTest(version=version):
                self.assertEqual(C.runtime_caps(version), want)
                self.assertEqual(C.runtime_caps({"version": version, "schema_state": 22}), want)

    def test_unknown_runtime_is_all_off_and_never_raises(self):
        for pkg in (None, "", "garbage", {}, {"version": None}, {"version": 2026}, ["2026.10.10"]):
            with self.subTest(pkg=pkg):
                self.assertEqual(C.runtime_caps(pkg), self.ALL_OFF)
        self.ff.write_text("{not json")
        self.assertEqual(C.runtime_caps("2026.10.4"), self.ALL_OFF)
        self.ff.unlink()
        self.ff.mkdir()  # a directory where the file should be
        self.assertEqual(C.runtime_caps("2026.10.10"), self.AT_1010)

    def test_until_bounds_end_a_capability(self):
        self.assertTrue(set(C.RUNTIME_CAPS_UNTIL) <= set(C.CAP_NAMES))
        since = dict(C.RUNTIME_CAPS)
        for name, until in C.RUNTIME_CAPS_UNTIL.items():
            with self.subTest(cap=name):
                self.assertLess(since[name], until)
                self.assertTrue(C.runtime_caps("2026.12.8")[name])
                self.assertFalse(C.runtime_caps("2026.12.9")[name])
        # the caps the 2026.12.10, 2026.12.14, 2026.12.16 to 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 and 2026.12.27 dists still have
        for v in ("2026.12.10", "2026.12.14", "2026.12.16", "2026.12.17", "2026.12.18", "2026.12.19", "2026.12.21", "2026.12.22",
                  "2026.12.24", "2026.12.25", "2026.12.27"):
            caps = C.runtime_caps(v)
            for name in ("cron_partition_binding", "cron_backup_premigration", "cron_owner_profiles", "release_launcher"):
                self.assertTrue(caps[name], (v, name))

    def test_image_record_still_switches_on_past_an_until_bound(self):
        # a dist that still carries the refusal string (the record proves it) keeps the check
        self.ff.write_text(json.dumps({"openclaw_version": "2026.12.10", "cron_refusal": True}))
        self.assertTrue(C.runtime_caps("2026.12.10")["cron_refusal"])
        self.ff.write_text(json.dumps({"openclaw_version": "2026.12.10", "cron_refusal": False,
                                       "cron_doctor_migration": False}))
        self.assertEqual(C.runtime_caps("2026.12.10"), self.AT_1209)

    def test_table_names_are_unique_and_ordered_by_version(self):
        self.assertEqual(len(set(C.CAP_NAMES)), len(C.CAP_NAMES))
        versions = [v for _n, v in C.RUNTIME_CAPS]
        self.assertEqual(versions, sorted(versions))
        self.assertEqual(C.FEATURES_FILE, "/usr/local/lib/oc-addon/openclaw-features.json")

    def test_image_record_switches_on_for_its_own_version_only(self):
        # a doctor migration backported to 2026.11.1: only the image's dist grep can know it
        self.ff.write_text(json.dumps({"openclaw_version": "2026.11.1", "cron_refusal": True,
                                       "cron_doctor_migration": True, "retires_skill_proposals": True}))
        self.assertEqual(C.runtime_caps("2026.11.1"), dict(self.AT_1111, cron_doctor_migration=True))
        self.assertEqual(C.runtime_features("2026.11.1"),
                         {"cron_refusal": True, "cron_doctor_migration": True, "retires_skill_proposals": True})
        # a record of another version (an image rebuilt with another pin, a stale file) is ignored
        self.assertEqual(C.runtime_caps("2026.11.0"), self.AT_1010)
        self.assertEqual(C.runtime_caps("2026.11.1-1"), self.AT_1111)
        self.assertEqual(C.runtime_features("2026.11.0"), {})
        self.assertEqual(C.runtime_features("2026.11.2"), {})

    def test_image_record_never_switches_a_capability_off(self):
        # a reworded dist string must not turn a check off: the version table is the floor
        self.ff.write_text(json.dumps({"openclaw_version": "2026.10.10", "cron_refusal": False,
                                       "retires_skill_proposals": False, "cron_doctor_migration": False}))
        self.assertEqual(C.runtime_caps("2026.10.10"), self.AT_1010)
        # 2026.10.4 image: everything off, as written by the Dockerfile
        self.ff.write_text(json.dumps({"openclaw_version": "2026.10.4", "cron_refusal": False,
                                       "cron_doctor_migration": False, "retires_skill_proposals": False}))
        self.assertEqual(C.runtime_caps("2026.10.4"), self.ALL_OFF)

    def test_image_record_ignores_unknown_keys_and_non_booleans(self):
        self.ff.write_text(json.dumps({"openclaw_version": "2026.10.4", "cron_refusal": "true",
                                       "held_store_skip": 1, "something_else": True, "retires_skill_proposals": True}))
        self.assertEqual(C.runtime_features("2026.10.4"), {"retires_skill_proposals": True})
        self.assertEqual(C.runtime_caps("2026.10.4"), dict(self.ALL_OFF, retires_skill_proposals=True))
        self.ff.write_text(json.dumps(["2026.10.4"]))
        self.assertEqual(C.runtime_features("2026.10.4"), {})

    def test_dockerfile_writes_the_record_with_known_capabilities_only(self):
        text = (Path(__file__).resolve().parent.parent / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(f"> {C.FEATURES_FILE};", text)
        m = re.search(r"'\{openclaw_version: \$v, ([^}]*)\}'", text)
        self.assertIsNotNone(m, "jq object of the features RUN")
        keys = [k.split(":")[0].strip() for k in m.group(1).split(",")]
        self.assertTrue(keys and set(keys) <= set(C.CAP_NAMES), keys)
        # grep/find only: the RUN executes no OpenClaw code
        run = text[text.index("has() {"):text.index(f"> {C.FEATURES_FILE};")]
        self.assertNotIn("node ", run)
        self.assertNotIn("openclaw ", run)


class EnvTests(TmpCase):
    def test_openclaw_env(self):
        with mock.patch.dict(os.environ, {
            "NODE_OPTIONS": "--require /x/shim.cjs --max-old-space-size=2048 --dns-result-order=ipv4first",
            "OPENCLAW_UPDATE_IN_PROGRESS": "1", "OPENCLAW_SKIP_CHANNELS": "1", "OPENCLAW_CONTAINER": "x",
            "INVOCATION_ID": "y", "NODE_COMPILE_CACHE": "/tmp/c", "KEEP_ME": "1"}):
            env = C.openclaw_env()
        self.assertEqual(env["NODE_OPTIONS"], "--require /x/shim.cjs --dns-result-order=ipv4first")
        for k in ("OPENCLAW_UPDATE_IN_PROGRESS", "OPENCLAW_SKIP_CHANNELS", "OPENCLAW_CONTAINER", "INVOCATION_ID",
                  "NODE_COMPILE_CACHE"):
            self.assertNotIn(k, env)
        self.assertEqual(env["KEEP_ME"], "1")
        self.assertEqual(env["HOME"], str(self.tmp / "config"))
        self.assertEqual(env["OPENCLAW_CONFIG_PATH"], str(self.tmp / "config" / ".openclaw" / "openclaw.json"))
        self.assertEqual(env["OPENCLAW_WORKSPACE_DIR"], str(self.tmp / "config" / "clawd"))
        for k, v in (("OPENCLAW_NO_RESPAWN", "1"), ("OPENCLAW_NO_AUTO_UPDATE", "1"),
                     ("OPENCLAW_SUPERVISOR_MODE", "external"), ("OPENCLAW_SERVICE_REPAIR_POLICY", "external"),
                     ("NO_COLOR", "1"), ("FORCE_COLOR", "0")):
            self.assertEqual(env[k], v)

    def test_heap_cap_only_option(self):
        with mock.patch.dict(os.environ, {"NODE_OPTIONS": "--max-old-space-size=768"}):
            self.assertNotIn("NODE_OPTIONS", C.openclaw_env())
        self.assertEqual(C.strip_heap_cap("--a --max_old_space_size=5 --b"), "--a --b")


class RedactTests(unittest.TestCase):
    def test_review_patterns(self):
        """F12: secrets in key: value, CLI flag, URL userinfo and Telegram Bot API forms."""
        tok = "fakeGatewayTokenForUnitTests0000"  # 32 chars, like a gateway token
        for raw, want in (
                ("{ mode: 'token', token: '%s' }" % tok, "{ mode: 'token', token: '***' }"),
                ("token: %s" % tok, "token: ***"),
                ("gateway.auth.token = %s" % tok, "gateway.auth.token = ***"),
                ("openclaw gateway call health --token %s" % tok, "openclaw gateway call health --token ***"),
                ("--password hunter2 --json", "--password *** --json"),
                ("--api-key abc123", "--api-key ***"),
                ("baseUrl http://admin:S3cretPass@192.168.1.5:8000/v1 down", "baseUrl http://***@192.168.1.5:8000/v1 down"),
                ("apiKey: 'FAKE-TU-VLLM-KEY-91d0e2'", "apiKey: '***'"),
                ("x-api-key: abcdef0123456789abcdef", "x-api-key: ***"),
                ("GET /bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/getMe failed", "GET /bot***/getMe failed"),
                ("access eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlLXZhbHVl", "access ***"),
                ("gateway token " + "9f86d081" * 8 + ".", "gateway token ***."),
                ("http://127.0.0.1:18789/?token=%s&lang=de" % tok, "http://127.0.0.1:18789/?token=***&lang=de")):
            with self.subTest(raw=raw):
                self.assertEqual(C.redact_text(raw), want)

    def test_paths_and_file_names_are_not_tokens(self):
        """F12: the 40+ character rule leaves path segments and file names alone."""
        for line in (
                "Saved pre-migration SQLite backup: /config/.openclaw/state/openclaw.sqlite.pre-startup-migration-"
                "2026-10-09T12-00-00-000Z-3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b.bak",
                "npm/projects/openclaw-codex-" + "0123456789abcdef" * 3 + "/node_modules/@openclaw/codex",
                "/share/openclaw-upgrade/r-full/openclaw-state-20261009-120000-before-2026.9.9.tar.gz.tmp: Wrote only 4096",
                "https://github.com/openclaw/openclaw/commit/" + "0123456789abcdef" * 2 + "01234567",
                "Paths: gateway.auth.token, channels.telegram.botToken",
                '"maxTokens": 8, maxTokens: 8, sessionKey: agent:main:main',
                "Replaced retired openai/gpt-5.4-mini with openai/gpt-5.6-luna."):
            with self.subTest(line=line[:40]):
                self.assertEqual(C.redact_text(line), line)

    def test_redact_text(self):
        s = ('key sk-abcdefghijklmnop "apiKey": "abc123" token=deadbeef '
             '123456789:AAHbcdefghijklmnopqrstuvwxyz0123456 ' + "A" * 45 + ' Bearer abcdefghijkl')
        r = C.redact_text(s)
        for secret in ("sk-abcdefghijklmnop", "abc123", "deadbeef", "AAHbcdefghij", "A" * 45, "abcdefghijkl"):
            self.assertNotIn(secret, r)
        self.assertIn('"apiKey": "***"', r)
        self.assertEqual(C.redact_text("Doctor complete."), "Doctor complete.")

    def test_redact_text_counted_and_scoped_bak_path(self):
        """full5: the same rules with a count (Skill Workshop export); doctor's copy names are no tokens.
        (A line break after token=deadbeef: the value of a secret key now runs to the end of its line and would take
        the secrets after it into one count.)"""
        s = ('key sk-abcdefghijklmnop "apiKey": "abc123" token=deadbeef\n'
             '123456789:AAHbcdefghijklmnopqrstuvwxyz0123456 ' + "A" * 45 + ' Bearer abcdefghijkl')
        text, n = C.redact_text_counted(s)
        self.assertEqual(text, C.redact_text(s))
        self.assertGreaterEqual(n, 6)  # every secret at least once (a value can be hit by more than one rule)
        self.assertEqual(C.redact_text_counted("Doctor complete."), ("Doctor complete.", 0))
        self.assertEqual(C.redact_text_counted(""), ("", 0))
        self.assertEqual(C.redact_text_counted(None), (None, 0))
        for path in ("/config/.openclaw/state/openclaw.sqlite.pre-startup-migration-"
                     "3f2b8c1e-9a4d-8e6f-8b7a-1c2d3e4f5a6b.scoped.bak",
                     "/config/.openclaw-upgrade/gate/runs/20261104T120000Z-abc123/skill-workshop/files/proposals/"
                     "wx-pending/generations/0a1b2c3d-1111-4222-8333-444455556666/PROPOSAL.md"):
            self.assertEqual(C.redact_text_counted(path), (path, 0))


class RunProcessTests(TmpCase):
    def test_success_appends_to_log_never_pipe(self):
        log = self.tmp / "log.txt"
        log.write_text("previous\n")
        res = C.run_process(["sh", "-c", "echo out; echo err >&2; readlink /proc/self/fd/1; exit 3"],
                            timeout=30, log_path=log)
        self.assertEqual(res.rc, 3)
        rc, dur = res  # tuple unpacking (contract signature)
        self.assertEqual(rc, 3)
        self.assertFalse(res.timed_out)
        text = log.read_text()
        self.assertTrue(text.startswith("previous\n"))
        self.assertIn("out\n", text)
        self.assertIn("err\n", text)
        self.assertIn(str(log), text)  # stdout is the log file, not a pipe

    def test_separate_stdout(self):
        log, outp = self.tmp / "e.log", self.tmp / "o.json"
        res = C.run_process(["sh", "-c", 'echo \'{"a":1}\'; echo warn >&2'], timeout=30, log_path=log,
                            stdout_path=outp)
        self.assertEqual(res.rc, 0)
        self.assertEqual(json.loads(outp.read_text()), {"a": 1})
        self.assertEqual(log.read_text().strip(), "warn")

    def test_timeout_kills_process_group(self):
        log = self.tmp / "t.log"
        marker = self.tmp / "child-alive"
        t0 = time.monotonic()
        res = C.run_process(["sh", "-c", f"(sleep 5; touch {marker}) & sleep 30"], timeout=1, log_path=log,
                            kill_grace=2)
        self.assertTrue(res.timed_out)
        self.assertLess(res.rc, 0)
        self.assertLess(time.monotonic() - t0, 10)
        time.sleep(5.5)
        self.assertFalse(marker.exists(), "grandchild survived the process-group kill")

    def test_stop_event(self):
        ev = threading.Event()
        threading.Timer(0.5, ev.set).start()
        res = C.run_process(["sleep", "30"], timeout=60, log_path=self.tmp / "s.log", stop_event=ev, stop_grace=5)
        self.assertTrue(res.stopped)
        self.assertLess(res.duration, 10)

    def test_kill_after_grace_when_term_ignored(self):
        res = C.run_process(["sh", "-c", "trap '' TERM; sleep 30"], timeout=0.5, log_path=self.tmp / "k.log",
                            kill_grace=1)
        self.assertTrue(res.timed_out)
        self.assertEqual(res.rc, -9)

    def test_on_tick_and_missing_binary(self):
        ticks = []
        C.run_process(["sleep", "1.5"], timeout=10, log_path=self.tmp / "x.log", on_tick=ticks.append, tick=0.2)
        self.assertTrue(ticks)
        res = C.run_process([str(self.tmp / "nope")], timeout=10, log_path=self.tmp / "y.log")
        self.assertEqual(res.rc, 127)

    def test_run_oc_uses_node_and_entry(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        node = bindir / "node"
        node.write_text("#!/bin/sh\necho \"argv: $*\"\necho \"home=$HOME respawn=$OPENCLAW_NO_RESPAWN\"\n")
        node.chmod(0o755)
        pkg = self.tmp / "pkg"
        pkg.mkdir()
        (pkg / "openclaw.mjs").write_text("")
        (pkg / "package.json").write_text(json.dumps({"version": "2026.9.9",
                                                      "openclaw": {"schemaVersions": {"state": 19, "agent": 24}}}))
        (self.tmp / "entry").write_text(str(pkg / "openclaw.mjs"))
        with mock.patch.dict(os.environ, {"PATH": f"{bindir}:{os.environ['PATH']}",
                                          "OC_ADDON_ENTRY_FILE": str(self.tmp / "entry")}):
            res = C.run_oc(["config", "validate", "--json"], timeout=10, log_path=self.tmp / "oc.log")
        self.assertEqual(res.rc, 0)
        text = (self.tmp / "oc.log").read_text()
        self.assertIn(f"argv: {pkg / 'openclaw.mjs'} config validate --json", text)
        self.assertIn(f"home={self.tmp / 'config'} respawn=1", text)


class ParseJsonTests(unittest.TestCase):
    def test_parse_json_output(self):
        self.assertEqual(C.parse_json_output('{"a":1}'), {"a": 1})
        self.assertEqual(C.parse_json_output('noise\n{"a":2}\n'), {"a": 2})
        self.assertIsNone(C.parse_json_output("nothing"))
        self.assertIsNone(C.parse_json_output(None))


# --- 0.5.94-full2/full3: gate backup / cleanup options, Supervisor token, AGE-SECRET-KEY redaction -------

import re  # noqa: E402

BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"  # the bech32 data charset (no 1, b, i, o)
# Shape-valid fakes of an age key pair (no real key behind them): options.json of an earlier add-on version can
# still hold them, and a pasted private key must never be echoed.
FAKE_RECIPIENT = "age1" + (BECH32 * 2)[:58]
FAKE_SECRET_KEY = "AGE-SECRET-KEY-1" + (BECH32.upper() * 2)[:58]
FAKE_SECRET_BODY = FAKE_SECRET_KEY[len("AGE-SECRET-KEY-1"):]


class OptionsCase(TmpCase):
    """TmpCase with its own add-on options file (OC_ADDON_OPTIONS_FILE). TmpCase's patch.dict restores the
    whole environment in tearDown, so every variable set or removed here is undone."""

    def setUp(self):
        super().setUp()
        self.opts = self.tmp / "options.json"
        os.environ["OC_ADDON_OPTIONS_FILE"] = str(self.opts)
        for k in ("SUPERVISOR_TOKEN", "HASSIO_TOKEN"):
            os.environ.pop(k, None)

    def write(self, obj=None, raw=None):
        self.opts.write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")


class GateOptionsTests(OptionsCase):
    KEYS = {"cleanup_hours", "backup_max_age_hours", "problems"}

    def assert_defaults(self, o):
        self.assertEqual(o, {"cleanup_hours": 48, "backup_max_age_hours": 24, "problems": []})

    def test_result_shape_and_defaults_constant(self):
        self.write({})
        o = C.gate_options()
        self.assertEqual(set(o), self.KEYS)
        self.assertEqual(C.GATE_OPTION_DEFAULTS, {"gate_cleanup_hours": 48, "gate_backup_max_age_hours": 24})
        self.assertEqual(C._GATE_INT_RANGES, {"gate_cleanup_hours": (0, 720), "gate_backup_max_age_hours": (1, 168)})

    def test_defaults_match_config_yaml(self):
        """The defaults and ranges in oc_common are the ones config.yaml declares; the archive options are gone."""
        text = (ADDON / "config.yaml").read_text(encoding="utf-8")
        opts_block = text.split("\noptions:", 1)[1].split("\nschema:", 1)[0]
        schema_block = text.split("\nschema:", 1)[1]
        for key, want in C.GATE_OPTION_DEFAULTS.items():
            m = re.search(rf"^  {key}: (.*)$", opts_block, re.M)
            self.assertIsNotNone(m, key)
            self.assertEqual(m.group(1).strip(), str(want), key)
        for key, (lo, hi) in C._GATE_INT_RANGES.items():
            self.assertRegex(schema_block, rf"(?m)^  {key}: int\({lo},{hi}\)\?$")
        for block in (opts_block, schema_block):
            self.assertNotRegex(block, r"(?m)^  gate_archive")

    def test_missing_empty_or_broken_options_file_uses_the_defaults(self):
        """No options means the config.yaml defaults."""
        self.assertFalse(self.opts.exists())
        self.assert_defaults(C.gate_options())
        for raw in ("", "   \n", "{not json", '{"gate_cleanup_hours": 12', "[1, 2]", "null", '"off"', "42"):
            with self.subTest(raw=raw):
                self.write(raw=raw)
                self.assert_defaults(C.gate_options())
        self.opts.write_bytes(b"\xff\xfe{\x00")  # not UTF-8
        self.assert_defaults(C.gate_options())
        self.opts.unlink()
        self.opts.mkdir()  # unreadable as a file
        self.assert_defaults(C.gate_options())

    def test_options_file_is_read_at_call_time(self):
        self.write({"gate_cleanup_hours": 12})
        self.assertEqual(C.gate_options()["cleanup_hours"], 12)
        self.write({"gate_cleanup_hours": 0, "gate_backup_max_age_hours": 72})
        o = C.gate_options()
        self.assertEqual((o["cleanup_hours"], o["backup_max_age_hours"], o["problems"]), (0, 72, []))

    def test_integer_ranges(self):
        ok = {"gate_cleanup_hours": (0, 1, 48, 719, 720), "gate_backup_max_age_hours": (1, 24, 167, 168)}
        out_key = {"gate_cleanup_hours": "cleanup_hours", "gate_backup_max_age_hours": "backup_max_age_hours"}
        for key, values in ok.items():
            for v in values:
                with self.subTest(key=key, v=v):
                    self.write({key: v})
                    o = C.gate_options()
                    self.assertEqual(o[out_key[key]], v)
                    self.assertEqual(o["problems"], [])

    def test_out_of_range_or_wrong_type_uses_the_default_with_a_problem(self):
        bad = {"gate_cleanup_hours": (-1, 721, 10 ** 9, "48", "", 12.0, 0.5, True, False, None, [48], {"h": 1}),
               "gate_backup_max_age_hours": (0, -5, 169, "24", 24.0, True, False, None)}
        default = {"gate_cleanup_hours": ("cleanup_hours", 48, "0..720"),
                   "gate_backup_max_age_hours": ("backup_max_age_hours", 24, "1..168")}
        for key, values in bad.items():
            out_key, dflt, rng = default[key]
            for v in values:
                with self.subTest(key=key, v=v):
                    self.write({key: v})
                    o = C.gate_options()
                    self.assertEqual(o[out_key], dflt)
                    self.assertEqual(len(o["problems"]), 1, o["problems"])
                    self.assertIn(key, o["problems"][0])
                    self.assertIn(rng, o["problems"][0])
                    self.assertIn(f"using {dflt}", o["problems"][0])

    def test_bool_is_not_an_integer_even_inside_the_range(self):
        """False == 0 and True == 1 in Python, both inside the ranges: still rejected (a YAML/JSON bool)."""
        self.write({"gate_cleanup_hours": False, "gate_backup_max_age_hours": True})
        o = C.gate_options()
        self.assertEqual((o["cleanup_hours"], o["backup_max_age_hours"]), (48, 24))
        self.assertEqual(len(o["problems"]), 2)

    def test_problems_never_echo_values(self):
        self.write({"gate_cleanup_hours": FAKE_SECRET_KEY, "gate_backup_max_age_hours": "hunter2-" + FAKE_SECRET_BODY})
        o = C.gate_options()
        self.assertEqual(len(o["problems"]), 2)
        dumped = json.dumps(o)
        self.assertNotIn(FAKE_SECRET_BODY, dumped)
        self.assertNotIn("hunter2", dumped)

    # 0.5.94-full3: gate_archive / gate_archive_age_recipient are gone. An options.json that still holds them
    # (written by an earlier add-on version) is no problem, and none of their values reaches the result.
    def test_stray_archive_options_of_an_earlier_version_are_ignored_and_never_echoed(self):
        keyfile = f"# created: 2026-10-18T12:00:00Z\n# public key: {FAKE_RECIPIENT}\n{FAKE_SECRET_KEY}\n"
        for mode, rec in (("encrypted", FAKE_SECRET_KEY), ("encrypted", f"  {FAKE_SECRET_KEY.lower()}\n"),
                          ("encrypted", keyfile), ("encrypted", FAKE_RECIPIENT), ("off", FAKE_SECRET_KEY),
                          ("plaintext", FAKE_SECRET_KEY), (FAKE_SECRET_KEY, "")):
            with self.subTest(mode=mode[:12], rec=rec.strip()[:12]):
                self.write({"gate_archive": mode, "gate_archive_age_recipient": rec,
                            "gate_cleanup_hours": 12, "gate_backup_max_age_hours": 72})
                o = C.gate_options()
                self.assertEqual(o, {"cleanup_hours": 12, "backup_max_age_hours": 72, "problems": []})
                self.assertNotIn("archive", o)
                dumped = json.dumps(o, ensure_ascii=False)
                for value in (FAKE_SECRET_BODY, FAKE_RECIPIENT, "SECRET", "plaintext"):
                    self.assertNotIn(value.lower(), dumped.lower())
                # next to an invalid integer: the one problem names that integer, never a stray value
                self.write({"gate_archive": mode, "gate_archive_age_recipient": rec, "gate_cleanup_hours": "x"})
                o = C.gate_options()
                self.assertNotIn("archive", o)
                self.assertEqual(len(o["problems"]), 1, o["problems"])
                self.assertTrue(o["problems"][0].startswith("gate_cleanup_hours "), o["problems"])
                for prob in o["problems"]:
                    self.assertNotIn(FAKE_SECRET_BODY.lower(), prob.lower())
                    self.assertNotIn("SECRET", prob.upper())
                    self.assertNotIn(FAKE_RECIPIENT, prob)


class SupervisorTokenTests(OptionsCase):
    def setUp(self):
        super().setUp()
        self.f = self.tmp / "s6" / "SUPERVISOR_TOKEN"
        self.f.parent.mkdir()
        # never read a real /run/s6 file from a test
        self.s6_patch = mock.patch.object(C, "S6_TOKEN_FILE", str(self.tmp / "s6" / "default-SUPERVISOR_TOKEN"))
        self.s6_patch.start()
        self.addCleanup(self.s6_patch.stop)

    def test_default_path_is_the_s6_container_environment(self):
        self.s6_patch.stop()
        try:
            self.assertEqual(C.S6_TOKEN_FILE, "/run/s6/container_environment/SUPERVISOR_TOKEN")
        finally:
            self.s6_patch.start()
        Path(C.S6_TOKEN_FILE).write_text("s6tok\n")
        os.environ["SUPERVISOR_TOKEN"] = "envtok"
        self.assertEqual(C.supervisor_token(), "s6tok")

    def test_file_first_trailing_newline_stripped(self):
        self.f.write_text("filetok123\n")
        os.environ["SUPERVISOR_TOKEN"] = "envtok"
        self.assertEqual(C.supervisor_token(str(self.f)), "filetok123")
        self.f.write_text("  \tfiletok123 \r\n")
        self.assertEqual(C.supervisor_token(str(self.f)), "filetok123")

    def test_empty_whitespace_or_invalid_file_falls_back_to_env(self):
        os.environ["SUPERVISOR_TOKEN"] = "envtok"
        for content in ("", "\n", "   \n\t", "two words", "line1\nline2"):
            with self.subTest(content=repr(content)):
                self.f.write_text(content)
                self.assertEqual(C.supervisor_token(str(self.f)), "envtok")

    def test_missing_or_unreadable_file_falls_back_to_env(self):
        os.environ["SUPERVISOR_TOKEN"] = "  envtok \n"
        self.assertEqual(C.supervisor_token(str(self.tmp / "nope")), "envtok")
        self.assertEqual(C.supervisor_token(), "envtok")  # default (patched) s6 path is missing too
        self.assertEqual(C.supervisor_token(str(self.f.parent)), "envtok")  # a directory

    def test_neither_gives_none(self):
        self.assertIsNone(C.supervisor_token(str(self.tmp / "nope")))
        self.assertIsNone(C.supervisor_token())
        for v in ("", "   ", "\n"):
            with self.subTest(env=repr(v)):
                os.environ["SUPERVISOR_TOKEN"] = v
                self.f.write_text("")
                self.assertIsNone(C.supervisor_token(str(self.f)))

    def test_hassio_token_is_not_a_fallback(self):
        os.environ["HASSIO_TOKEN"] = "legacy"
        self.assertIsNone(C.supervisor_token(str(self.tmp / "nope")))

    # Regression: an undecodable token file falls back to SUPERVISOR_TOKEN (never an internal-error HOLD).
    def test_undecodable_file_falls_back_to_env(self):
        self.f.write_bytes(b"\xff\xfe\x00tok")
        os.environ["SUPERVISOR_TOKEN"] = "envtok"
        self.assertEqual(C.supervisor_token(str(self.f)), "envtok")
        del os.environ["SUPERVISOR_TOKEN"]
        self.assertIsNone(C.supervisor_token(str(self.f)))


class Full2RedactTests(unittest.TestCase):
    def test_age_secret_key_is_masked(self):
        for raw, want in (
                (FAKE_SECRET_KEY, "AGE-SECRET-KEY-***"),
                (f"recipient: {FAKE_SECRET_KEY}", "recipient: AGE-SECRET-KEY-***"),
                (f'age: error: malformed recipient "{FAKE_SECRET_KEY}": invalid type',
                 'age: error: malformed recipient "AGE-SECRET-KEY-***": invalid type'),
                (f"x={FAKE_SECRET_KEY}.", "x=AGE-SECRET-KEY-***."),
                (f"/share/{FAKE_SECRET_KEY}/x", "/share/AGE-SECRET-KEY-***/x"),
                (f"[{FAKE_SECRET_KEY}]", "[AGE-SECRET-KEY-***]")):
            with self.subTest(raw=raw[:30]):
                self.assertEqual(C.redact_text(raw), want)

    def test_lowercase_or_mixed_case_key_body_never_survives(self):
        for raw in (FAKE_SECRET_KEY.lower(), f"recipient={FAKE_SECRET_KEY.lower()}",
                    f"gate_archive_age_recipient: {FAKE_SECRET_KEY.lower()}",
                    f"Age-Secret-Key-1{FAKE_SECRET_BODY}"):
            with self.subTest(raw=raw[:30]):
                self.assertNotIn(FAKE_SECRET_BODY.lower(), C.redact_text(raw).lower())

    def test_age_secret_key_rule_is_first(self):
        rx, rep = C._REDACT_RES[0]
        self.assertEqual(rep, "AGE-SECRET-KEY-***")
        self.assertTrue(rx.search(FAKE_SECRET_KEY))

    def test_plain_words_untouched(self):
        for line in ("gate_archive_age_recipient holds an age PRIVATE key (AGE-SECRET-KEY-…): remove it",
                     "never the AGE-SECRET-KEY private key",
                     "Gate options: delete doctor captures, SQLite copies "
                     "and the gate's config copies 48 h after a run "
                     "(0 = never); backup max age 24 h"):
            with self.subTest(line=line[:30]):
                self.assertEqual(C.redact_text(line), line)


class LiteralSecretRedactTests(unittest.TestCase):
    """Security review (full5): the formats OpenClaw's own literal-secret check knows (LITERAL_SECRET_PATTERN,
    skills/security/scan-evidence.ts) and "API key: value" are redacted; before, a PEM body, a Google key, a short
    Slack token, a GitHub token and "API key: x" stayed readable (the Skill Workshop export uses these rules)."""
    PEM_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7+synth/etic\nk3y+Body/Zz09==\n"

    def test_pem_private_keys(self):
        for label in ("PRIVATE KEY", "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY",
                      "PGP PRIVATE KEY BLOCK"):
            pem = f"-----BEGIN {label}-----\n{self.PEM_BODY}-----END {label}-----"
            for raw, want in ((pem, f"-----BEGIN {label}-----***-----END {label}-----"),
                              (f"key:\n{pem}\nrest", f"key:\n-----BEGIN {label}-----***-----END {label}-----\nrest"),
                              (json.dumps({"pem": pem}),
                               '{"pem": "-----BEGIN %s-----***-----END %s-----"}' % (label, label))):
                with self.subTest(label=label, raw=raw[:12]):
                    self.assertEqual(C.redact_text(raw), want)
        # a block without its END line (a cut text): the body still goes
        cut = C.redact_text("-----BEGIN PRIVATE KEY-----\n" + self.PEM_BODY)
        self.assertTrue(cut.startswith("-----BEGIN PRIVATE KEY-----***"), cut)
        for part in ("MIIEvQIBADAN", "synth", "Body"):
            self.assertNotIn(part, cut)
        whole = "-----BEGIN PRIVATE KEY-----\n" + self.PEM_BODY + "-----END PRIVATE KEY-----"
        self.assertEqual(C.redact_text_counted(whole)[1], 1)

    def test_provider_token_formats(self):
        for raw, want in (("GOOGLE key AIza" + "Sy" + "A1_b-" * 6 + "xyz ok", "GOOGLE key *** ok"),
                          ("xoxb-1234567890-abcdefghij", "***"), ("slack xoxp-12345-67890-abcdefghij.", "slack ***."),
                          ("github_pat_" + "a1B2" * 6, "***"), ("ghp_" + "Z9" * 18 + " end", "*** end"),
                          ("gho_" + "x" * 20, "***"), ("API key: abc123", "API key: ***"),
                          ("api key = abcd1234efgh", "api key = ***"), ("Api-Key: abc", "Api-Key: ***")):
            with self.subTest(raw=raw[:16]):
                self.assertEqual(C.redact_text(raw), want)
                self.assertGreaterEqual(C.redact_text_counted(raw)[1], 1)

    def test_lookalikes_untouched(self):
        for line in ("-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqh\n-----END PUBLIC KEY-----",
                     "-----BEGIN CERTIFICATE-----\nMIIDdzCCAl+gAwIBAgIE\n-----END CERTIFICATE-----",
                     "memory search of agent main uses provider openai without an API key, so semantic recall does not "
                     "work until one is configured", "AIzaShort", "xoxb-short", "ghp_short", "the github_pat_ prefix"):
            with self.subTest(line=line[:30]):
                self.assertEqual(C.redact_text(line), line)

    def test_counted_without_the_long_token_rule(self):
        long_id = "weather-brief-" + "a" * 60
        self.assertEqual(C.redact_text_counted(long_id), ("***", 1))
        self.assertEqual(C.redact_text_counted(long_id, long_tokens=False), (long_id, 0))
        for secret in ("123456789:" + "A" * 35, "sk-" + "b" * 20, "eyJhbGciOiJIUzI1.eyJzdWIiOiIx.c2lnbmF0dXJl",
                       "AIza" + "C" * 35):
            with self.subTest(secret=secret[:12]):
                text, n = C.redact_text_counted(secret, long_tokens=False)
                self.assertGreaterEqual(n, 1)
                self.assertNotIn(secret[-12:], text)


class OpenClawNameRedactTests(unittest.TestCase):
    """N7 (11.3 host rehearsal): the [doctor] line naming doctor's recovery directory of an orphan task delivery
    repair became '…/openclaw-ta***' in the add-on log (the "sk-" inside "task-delivery" was taken for an sk- key).
    OpenClaw's own directory names stay readable, also named on their own; real keys are still hidden."""

    CAP = "doctor-370dde46-defe-4716-a978-6fc1f8b953ac"

    def test_doctor_recovery_and_capture_names_stay_readable(self):
        for line in (
                "Preserved and recovered 1 orphan task delivery rows; backup and row export: "
                "/config/.openclaw/state/openclaw-task-delivery-recovery-38FuVU",
                "Saved pre-repair SQLite backup: /config/.openclaw/state/openclaw-task-delivery-recovery-38FuVU/"
                "database.sqlite",
                "directory openclaw-task-delivery-recovery-38FuVU and openclaw-media-persistence-recovery-AbC123",
                "openclaw-transcript-directives-recovery-AbC123: kept",
                f"Original update capture failed; evidence retained at /config/.openclaw.update-captures/{self.CAP}",
                f"Doctor captures no gate run names: 1 in /config/.openclaw.update-captures: {self.CAP}: kept",
                f"capture: {self.CAP}.",
                "a risk-assessment-tool on the desk-organizer-2026 task-runner-0123456789",
                # wf4 N7-R1: the escape allow-list keeps 'ask-…' and capitalised names readable
                "[warning] policy/tools-exec-ask-unapproved: exec asks before it runs",
                "Task-runner-0123456789 and Desk-lamp-0123456789"):
            with self.subTest(line=line[:40]):
                self.assertEqual(C.redact_text(line), line)
                self.assertEqual(C.redact_text_counted(line), (line, 0))

    def test_keys_and_long_tokens_still_hidden(self):
        sk = "sk-" + "Ab1" * 8
        for raw, want in ((f"key {sk}", "key ***"), (f'"{sk}"', '"***"'), (f"KEY={sk}", "KEY=***"),
                          (f"({sk})", "(***)"), (f"Bearer:{sk}", "Bearer:***"), (f"x_{sk}", "x_***"),
                          (f"sk-proj-{'x' * 20}", "***"), (f"{self.CAP}abcdef0123", "***"),
                          ("doctor-" + "a" * 45, "***"), ("openclaw-x-recovery-" + "A" * 30, "***"),
                          ("token-" + "Q" * 40, "***")):
            with self.subTest(raw=raw[:20]):
                self.assertEqual(C.redact_text(raw), want)

    def test_keys_after_an_escape_or_percent_encoding_are_hidden(self):
        """wf4 N7-R1: an escape sequence or percent-encoding that ends in a letter or digit directly before the key
        ('\\n', '\\x22', '%3D', an ANSI SGR) is no word: the key is hidden, as before N7 (a short sk- key is no
        long token either)."""
        sk = "sk-" + "0123456789abcdef" * 2  # the 35-character sk- + 32 hex shape
        for raw, want in ((f"value\\n{sk}", "value\\n***"), (f"%3D{sk}", "%3D***"), (f"%22{sk}%22", "%22***%22"),
                          (f"\\x22{sk}\\x22", "\\x22***\\x22"), (f"\x1b[0m{sk}", "\x1b[0m***"),
                          (f"key\\t{sk}", "key\\t***"), (f"\\u0022{sk}", "\\u0022***"),
                          (f"q=key%20{sk}", "q=key%20***"), (f"text\\nsk-proj-{'Ab1' * 20}/v1", "text\\n***/v1"),
                          (repr(["header", "x\n" + sk]), "['header', 'x\\n***']")):
            with self.subTest(raw=raw[:24]):
                self.assertEqual(C.redact_text(raw), want)
                self.assertEqual(C.redact_text_counted(raw, long_tokens=False), (want, 1))

    def test_csk_and_hsk_keys_are_hidden(self):
        """wf4 N7-R2: Cerebras csk-… and hsk-… keys (OpenClaw's own log redactor lists hsk-) are hidden as a whole,
        also next to '/' or '.<word>' and in the export path without the long-token rule; inside a word they are not."""
        csk = "csk-" + "a1b2c3d4" * 6
        for raw, want in (("memory hsk-abcdefghij12345 rejected", "memory *** rejected"),
                          ("value 'hsk-abcdefghij12345' invalid", "value '***' invalid"),
                          ("provider cerebras key csk-a1b2c3d4e5f6g7h8i9j0 rejected",
                           "provider cerebras key *** rejected"),
                          (f"/{csk}/x", "/***/x"), (f"wrote {csk}.json", "wrote ***.json"), (f"%3D{csk}", "%3D***")):
            with self.subTest(raw=raw[:24]):
                self.assertEqual(C.redact_text(raw), want)
                self.assertEqual(C.redact_text_counted(raw, long_tokens=False), (want, 1))
        for word in ("Wachsk-0123456789ab", "Kiosk-0123456789ab"):
            with self.subTest(word=word):
                self.assertEqual(C.redact_text(word), word)


class KeyValueRedactTests(unittest.TestCase):
    """full5 rehearsal (checker findings): the value of a key that names a secret is hidden whole, not only its first
    word ('password: "correct horse battery"' gave '"*** horse battery"'); German and other keywords count
    ('Passwort: 4711' was exported in clear); a closing bracket and a sentence-final "." after the value stay
    ('(password: 4711).' gave '(password: ***'). Normal words and OpenClaw's own log lines stay readable."""

    def check(self, cases):
        for raw, want in cases:
            with self.subTest(raw=raw):
                self.assertEqual(C.redact_text(raw), want)
                text, n = C.redact_text_counted(raw)
                self.assertEqual(text, want)
                self.assertGreaterEqual(n, 1)

    def test_checker_examples_hide_the_whole_value(self):
        self.check((
            ('password: "correct horse battery"', 'password: "***"'),
            ("password: 'correct horse battery'", "password: '***'"),
            ("PASSWORD=correct horse", "PASSWORD=***"),
            ("api key: abc def ghi", "api key: ***"),
            ('Password="a b c"', 'Password="***"'),
            ("(password: 4711).", "(password: ***)."),
            ("ssh admin@192.168.1.1, Passwort: 4711", "ssh admin@192.168.1.1, Passwort: ***"),
            ("Kennwort: geheim", "Kennwort: ***"), ("PIN: 1234", "PIN: ***"), ("pwd=hunter2", "pwd=***"),
            ("pass: hunter2", "pass: ***"), ("password is 4711", "password is ***")))

    def test_quoted_value_up_to_its_closing_quote(self):
        self.check((
            ('password: "a \\"b\\" c" # note', 'password: "***" # note'),
            ("password: 'it's mine'", "password: '***'"),  # an apostrophe does not end it
            ("token: `abc def`.", "token: `***`."),
            ("{ mode: 'token', token: 'x y z', retries: 2 }", "{ mode: 'token', token: '***', retries: 2 }"),
            ('{"note": "Passwort: 4711", "x": 1}', '{"note": "Passwort: ***", "x": 1}'),
            ('- `export DB_PASSWORD="op://vault/db/password"`', '- `export DB_PASSWORD="***"`')))

    def test_unquoted_value_to_the_end_of_the_line_or_a_clear_delimiter(self):
        self.check((
            ("Passwort: correct horse battery staple\nnext line", "Passwort: ***\nnext line"),
            ("token: abc def # comment", "token: *** # comment"),
            ("| password: abc def | next |", "| password: *** | next |"),
            ("http://127.0.0.1:18789/?token=abc&lang=de", "http://127.0.0.1:18789/?token=***&lang=de"),
            ("password=x reason=y", "password=*** reason=y"),
            ("Passwort: 4711 Benutzer: admin", "Passwort: *** Benutzer: admin"),
            ("boom password=pw-1 Authorization: Bearer bt-abcdefgh12", "boom password=*** Authorization: Bearer ***"),
            ("secret: x y; next", "secret: ***; next"),
            ("{ token: abc def, mode: 1 }", "{ token: ***, mode: 1 }"),
            ('{"secret":123,"mode":"x"}', '{"secret":***,"mode":"x"}'),
            ("Passwort: 4711. Danach neu starten.", "Passwort: ***. Danach neu starten."),
            ("password: S3cret.v2 ok", "password: ***"),
            ("password: abc(1) def", "password: ***"), ("password: {{ op://vault/item }}", "password: ***"),
            ("password: a.b,c;d&e!", "password: ***"), ("Passwort: Tom&Jerry", "Passwort: ***"),
            ("token:\n  abc def", "token:\n  ***"),
            # a command line: a flag's value is one word, and the next --flag ends a value
            ("openclaw --token=abc status", "openclaw --token=*** status"),
            ("x --passwort=geheim status", "x --passwort=*** status"),
            ("password: abc --json", "password: *** --json")))

    def test_closing_brackets_and_final_dot_stay(self):
        self.check((
            ("(password: 4711).", "(password: ***)."), ("(token=abc).", "(token=***)."),
            ("[api key: abc def]", "[api key: ***]"), ("{ password: x }", "{ password: *** }"),
            ("(PIN: 1234).", "(PIN: ***)."), ("see (Passwort: a b), then", "see (Passwort: ***), then"),
            ("password: hunter2.", "password: ***.")))

    def test_german_short_and_other_locale_keywords(self):
        for key in ("Passwort", "passwort", "Kennwort", "WLAN-Passwort", "Routerkennwort", "Gerätepasswort",
                    "pwd", "PWD", "MYSQL_PWD", "dbPwd", "pass", "Pass", "SMTP_PASS", "smtp.pass", "smtpPass",
                    "passphrase", "Pass Phrase", "passcode", "API-Schlüssel", "contraseña", "Contrasena", "senha",
                    "hasło", "haslo", "Mot de passe", "wachtwoord", "парола", "Паролата", "пароль"):
            for sep in (": ", "=", " = ", ":\t"):
                raw = f"{key}{sep}geheim 4711"
                with self.subTest(raw=raw):
                    self.assertEqual(C.redact_text(raw), f"{key}{sep}***")
        self.check((("user: admin, pass: hunter2", "user: admin, pass: ***"), ("- pass: hunter2", "- pass: ***"),
                    ("login admin / pass: x y", "login admin / pass: ***")))

    def test_pin_needs_digits(self):
        self.check((
            ("PIN: 1234", "PIN: ***"), ("pin = '0000'", "pin = '***'"), ("PIN-Code: 4711, PUK: 12345678",
                                                                       "PIN-Code: ***, PUK: ***"),
            ("SIM-PIN: 1234", "SIM-PIN: ***"), ("simPin: 4321", "simPin: ***"), ("wifi_pin=98765", "wifi_pin=***"),
            ("Geräte-PIN: 4711.", "Geräte-PIN: ***."), ('{"pin": 1234}', '{"pin": ***}'),
            ('{"pin": "1234"}', '{"pin": "***"}')))

    def test_markdown_and_yaml(self):
        self.check((
            ("**Passwort:** 4711 (Router)", "**Passwort:** ***"), ("__Passwort__: 4711", "__Passwort__: ***"),
            ("- **Kennwort**: correct horse", "- **Kennwort**: ***"), ("`password`: hunter2", "`password`: ***"),
            ("Passwort: `4711`.", "Passwort: `***`."), ("**Passwort:**\n4711", "**Passwort:**\n***"),
            ("wifi:\n  ssid: Haus\n  passphrase: correct horse battery staple  # home\n  band: 5",
             "wifi:\n  ssid: Haus\n  passphrase: ***  # home\n  band: 5")))

    def test_prose_rule(self):
        self.check((
            ("Das Passwort ist 4711.", "Das Passwort ist ***."),
            ('The password is "correct horse".', 'The password is "***".'),
            ("set the password to hunter2!", "set the password to ***!"),
            ("Kennwort lautet: geheim1", "Kennwort lautet: ***"), ("la contraseña es abc123", "la contraseña es ***"),
            ("a senha é 9876", "a senha é ***"),
            ("Das WLAN-Passwort heißt „Sommer 2026“", "Das WLAN-Passwort heißt „***“")))

    def test_german_yaml_and_bare_value_forms(self):
        """11.1 rehearsal checker: synthetic notes as a user writes them came back unchanged (Schlüssel after a
        prefix, *_key in the YAML form, Zugang*, pw, PIN or Passwort followed by the value without a colon)."""
        self.check((
            ("WLAN-Schlüssel: HundKatzeMaus", "WLAN-Schlüssel: ***"),
            ("Netzwerkschlüssel: HundKatze7", "Netzwerkschlüssel: ***"),
            ("netzwerkschluessel = HundKatze7", "netzwerkschluessel = ***"),
            ("wifi_key: HundKatze7", "wifi_key: ***"), ("wlan-key: HundKatze7", "wlan-key: ***"),
            ("  wifi_key: 'HundKatze7'", "  wifi_key: '***'"),
            ("Authorization: Token abc123def456ghi", "Authorization: Token ***"),
            ("PIN 1234", "PIN ***"), ("SIM-PIN 0000 bitte merken", "SIM-PIN *** bitte merken"),
            ("Passwort 4711 fuer den Router", "Passwort *** fuer den Router"),
            ('password "correct horse" for the NAS', 'password "***" for the NAS'),
            ("pw: Sommer2024", "pw: ***"), ("router_pw = Sommer2024", "router_pw = ***"),
            ("Zugangscode: 8812", "Zugangscode: ***"), ("Zugangsdaten: admin / Sommer2024", "Zugangsdaten: ***"),
            ("WLAN-Zugang: HundKatze7", "WLAN-Zugang: ***")))
        for line in ("Schlüsselwort: Haus", "Zugangspunkt: Wohnzimmer", "sessionKey: agent:main:main",
                     "pin 2026.11.1", "PIN 12", "Passwort ist geheim", "password reset done", "spin 1234",
                     "pw_hint: dog", "pwm: 50"):
            with self.subTest(line=line):
                self.assertEqual(C.redact_text_counted(line), (line, 0))
        for key in ("WLAN-Schlüssel", "wifi_key", "Zugangsdaten", "pw"):
            self.assertIsNotNone(C.SECRET_NAME_RE.fullmatch(key), key)

    def test_normal_words_and_openclaw_log_lines_untouched(self):
        for line in (
                # bare "pass" right after a word (OpenClaw: before_agent_finalize, doctor passes)
                "First pass: collect data", "Second pass: every computed in the list",
                "before_agent_finalize requested one more pass: runId=1 attempt=2", "doctor pass 1: rc 0",
                # pin is a version or TLS pin in OpenClaw's logs; a PIN needs 3 to 12 digits
                "pin=true", "pinned: true", "TLS pin: 8f3a9c01", "pin: 2026.11.1", "PIN: 12",
                "Selected plugin x requires an exact dependency pin: @openclaw/codex@2026.11.1",
                "Plugin update retained an official plugin pin: @openclaw/acpx@2026.11.1",
                "Invalid runtime pin: v24.22.1 is not supported",
                # the keyword must end the key, and short keywords are words of their own
                "passed: 3", "bypass: true", "compass: north", "OLDPWD=/config", "resenha: um livro",
                "password_hint: my dog", "maxTokens: 8", "spin: 2",
                "Paths: gateway.auth.token, channels.telegram.botToken",
                "sessionKey: agent:main:main",
                # a bare true, false, null, undefined or none is no secret
                '"pass": true,', "apiKey: undefined", "token: null }", "password: false # unset",
                # no value
                'password: ""', "token: ...", "token:\n\nnext paragraph",
                # prose without a value that looks like one
                "gateway password is configured.", "password is required to observe this", "the password is incorrect.",
                "Change your password to something long", "token is missing", "passphrase was not set"):
            with self.subTest(line=line):
                self.assertEqual(C.redact_text(line), line)
                self.assertEqual(C.redact_text_counted(line), (line, 0))

    def test_secret_names_for_json_keys(self):
        """The key names the Skill Workshop export hides whole (oc_gate._sw_secret_key, _sw_pin)."""
        for key in ("password", "Passwort", "WLAN-Kennwort", "pass", "SMTP_PASS", "smtpPass", "pwd", "MYSQL_PWD",
                    "passphrase", "senha", "hasło", "api-key"):
            self.assertIsNotNone(C.SECRET_NAME_RE.fullmatch(key), key)
        for key in ("bypass", "compass", "passed", "password_hint", "first pass", "OLDPWD", "resenha", "pin"):
            self.assertIsNone(C.SECRET_NAME_RE.fullmatch(key), key)
        for key in ("pin", "PIN", "pinCode", "PIN-Code", "simPin", "wifi_pin", "puk"):
            self.assertIsNotNone(C.PIN_NAME_RE.fullmatch(key), key)
        for key in ("pinned", "spin", "pins", "pin_count", "pinning"):
            self.assertIsNone(C.PIN_NAME_RE.fullmatch(key), key)

    def test_linear_time_on_long_runs(self):
        """A long run of word characters joined by "-" or "." (base64url, a dashed id) and long blank or bracket runs
        are read in linear time; before, 15 kB of "ab-ab-..." took seconds (16 MiB export files are redacted)."""
        n = 8000  # about 24 kB each: well under 0.1 s now, about 20 s for "ab-" * n before
        for s in ("ab-" * n, "a." * n, "Ab_9-" * n, "token: " + "a b " * n, "password:" + " " * n + ")",
                  "pin:" + " " * n + "x", "password is " + "1a" * n + "(", "password: " + "(a " * n, "key-" * n,
                  "x pass " * n):
            with self.subTest(s=s[:12]):
                t = time.monotonic()
                C.redact_text_counted(s)
                self.assertLess(time.monotonic() - t, 2.0)


class SupervisorCredentialEnvTests(OptionsCase):
    def test_env_remove_lists_the_supervisor_credentials(self):
        self.assertIn("SUPERVISOR_TOKEN", C.ENV_REMOVE)
        self.assertIn("HASSIO_TOKEN", C.ENV_REMOVE)

    def test_openclaw_env_drops_them(self):
        with mock.patch.dict(os.environ, {"SUPERVISOR_TOKEN": "sup-secret-0123", "HASSIO_TOKEN": "hassio-secret-0123",
                                          "KEEP_ME": "1"}):
            env = C.openclaw_env()
            self.assertEqual(os.environ["SUPERVISOR_TOKEN"], "sup-secret-0123")  # the caller's env is untouched
        self.assertNotIn("SUPERVISOR_TOKEN", env)
        self.assertNotIn("HASSIO_TOKEN", env)
        self.assertEqual(env["KEEP_ME"], "1")
        self.assertNotIn("sup-secret-0123", json.dumps(env))
        self.assertNotIn("hassio-secret-0123", json.dumps(env))

    def test_openclaw_child_never_sees_them(self):
        """run_oc (OpenClaw CLI and doctor) runs with openclaw_env(): the child process has no Supervisor token."""
        bindir = self.tmp / "bin"
        bindir.mkdir()
        node = bindir / "node"
        node.write_text('#!/bin/sh\necho "sup=[${SUPERVISOR_TOKEN:-}] hassio=[${HASSIO_TOKEN:-}] keep=[${KEEP_ME:-}]"\n'
                        "env | grep -c -e '^SUPERVISOR_TOKEN=' -e '^HASSIO_TOKEN=' || true\n")
        node.chmod(0o755)
        pkg = self.tmp / "pkg"
        pkg.mkdir()
        (pkg / "openclaw.mjs").write_text("")
        (pkg / "package.json").write_text(json.dumps({"version": "2026.10.4",
                                                      "openclaw": {"schemaVersions": {"state": 19, "agent": 24}}}))
        (self.tmp / "entry").write_text(str(pkg / "openclaw.mjs"))
        log = self.tmp / "oc.log"
        with mock.patch.dict(os.environ, {"PATH": f"{bindir}:{os.environ['PATH']}",
                                          "OC_ADDON_ENTRY_FILE": str(self.tmp / "entry"),
                                          "SUPERVISOR_TOKEN": "sup-secret-0123", "HASSIO_TOKEN": "hassio-secret-0123",
                                          "KEEP_ME": "kept"}):
            res = C.run_oc(["--version"], timeout=30, log_path=log)
        self.assertEqual(res.rc, 0)
        text = log.read_text()
        self.assertIn("sup=[] hassio=[] keep=[kept]", text)
        self.assertEqual(text.strip().splitlines()[-1], "0")
        self.assertNotIn("secret-0123", text)


if __name__ == "__main__":
    unittest.main()
