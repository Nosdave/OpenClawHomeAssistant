"""OpenClaw 2026.12.24 (0.5.99-full12 bundles 2026.12.24; 2026.12.23 was skipped; schemas 42/48, the same as 2026.12.16
to 2026.12.22).

No schema step: a full11 state (42/48, the version full12 updates from) and a full10 state are current under the
2026.12.24 targets. The cron and owner behaviour the gate models is unchanged (the doctor's command-owner check is the
same code; only its example commands are formatted with formatRecoveryCommand). New for the gate: a ready gateway
deletes the stage/rollback directories of interrupted plugin installs once they are more than 24 hours old
(plugins/abandoned-installs.ts; runtime_caps abandoned_installs_cleaned), so the install-leftover text no longer says
OpenClaw never removes them. The update cleanup's recovery naming is the same literal; a release trial (which the add-on
never runs) now also captures each agent's HEARTBEAT.md as a recovery image when it retires legacy heartbeat config.
Synthetic names only.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ADDON = TESTS.parent
for _p in (str(ADDON), str(TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import oc_common as C  # noqa: E402
import oc_gate as G  # noqa: E402
import test_gate as T  # noqa: E402

RT = "2026.12.24"
BUILD_1224 = "2026.12.24-release-f9a7b8a84b70-2026-12-29T23-13-52.000Z"  # dist/build-info.json buildId
# state-upgrade.ts RECOVERY_IMAGE in the 2026.12.24 dist: the same literal as in 2026.12.17 to 2026.12.22
RECOVERY_IMAGE_1224 = re.compile(
    r"^(.+)\.pre-((\d{4}\.\d+\.\d+(?:-(?:alpha|beta)\.\d+|-\d+)?)(?:-release)?(?:-[0-9a-f]{12})?"
    r"(?:-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d(?:\.\d{3})?Z)?(?:\.convergence)?(?:\.tmp-\d+)?)(-wal|-shm|-journal|\.seal)?$")


class Caps1224Tests(unittest.TestCase):
    def test_caps_as_2026_12_22_plus_abandoned_install_cleanup(self):
        """Only abandoned_installs_cleaned (2026.12.24+) differs from 2026.12.22."""
        new, old = C.runtime_caps(RT), C.runtime_caps("2026.12.22")
        self.assertEqual({k for k in new if new[k] != old.get(k)}, {"abandoned_installs_cleaned"})
        self.assertTrue(new["abandoned_installs_cleaned"])
        self.assertFalse(old["abandoned_installs_cleaned"])
        self.assertFalse(C.runtime_caps("2026.12.23")["abandoned_installs_cleaned"])  # skipped, and not in its dist
        self.assertTrue(new["dreaming_retired"])
        self.assertTrue(new["cron_unbound_chat_account"])
        self.assertFalse(new["cron_refusal"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))


class InstallLeftoverText1224Tests(unittest.TestCase):
    """D8 text: from 2026.12.24 a ready gateway deletes day-old stage/rollback directories in extensions and
    npm/projects (not those directly in git, nor the backups)."""

    STAGE = ("npm/projects/.openclaw-install-stage-Ab12Cd", "stage")
    ROLLBACK = ("extensions/.openclaw-install-rollback-Zz99Yy", "rollback")
    GIT = ("git/.openclaw-install-stage-Qq11Ww", "stage")
    BACKUPS = ("npm/projects/.openclaw-install-backups", "backups")

    def test_up_to_2026_12_22_the_text_is_unchanged(self):
        text = G.install_leftovers_text([self.STAGE], C.runtime_caps("2026.12.22")["abandoned_installs_cleaned"])
        self.assertEqual(text, G.install_leftovers_text([self.STAGE]))
        self.assertIn("OpenClaw does not use or remove them, delete them by hand while OpenClaw is not installing "
                      "plugins", text)

    def test_the_gateway_removes_them_from_2026_12_24(self):
        text = G.install_leftovers_text([self.STAGE, self.ROLLBACK], C.runtime_caps(RT)["abandoned_installs_cleaned"])
        self.assertIn("2 staging/rollback director(ies)", text)
        self.assertIn("the running gateway deletes them once they are more than 24 hours old", text)
        self.assertNotIn("does not use or remove them", text)

    def test_those_directly_in_git_stay_manual(self):
        self.assertIn("does not use or remove them", G.install_leftovers_text([self.GIT], True))
        mixed = G.install_leftovers_text([self.STAGE, self.GIT], True)
        self.assertIn("deletes those in extensions and npm/projects once they are more than 24 hours old, the others "
                      "only by hand", mixed)

    def test_backups_are_never_removed_by_openclaw(self):
        for cleans in (False, True):
            with self.subTest(cleans=cleans):
                text = G.install_leftovers_text([self.BACKUPS], cleans)
                self.assertIn("delete it by hand once the plugins work", text)
                self.assertNotIn("24 hours", text)


class SchemaTests(unittest.TestCase):
    def test_full11_state_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.22", agents=("main", "haus"))
            cls = G.classify(st, {}, 42, 48, RT)
            self.assertEqual(cls["schema_verdict"], "ok", cls)

    def test_full10_state_is_current_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.21")
            self.assertEqual(G.classify(st, {}, 42, 48, RT)["schema_verdict"], "ok")

    def test_schemas_of_a_full12_state_are_those_of_full11(self):
        # the gate's schema check alone does not hold a rollback to full11; whether 2026.12.22 opens the config
        # 2026.12.24 wrote is another question (DOCS.md: the way back is the encrypted HA backup)
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app=RT)
            self.assertEqual(G.classify(st, {}, 42, 48, "2026.12.22")["schema_verdict"], "ok")


class RecoveryNamingTests(unittest.TestCase):
    """What 2026.12.24's update cleanup removes, against what the gate counts as a startup generation."""

    def test_the_builds_recovery_names_are_startup_generations(self):
        for name in ("openclaw.sqlite.pre-2026.12.24", f"openclaw.sqlite.pre-{BUILD_1224}",
                     f"openclaw-agent.sqlite.pre-{BUILD_1224}-wal", "openclaw.json.pre-2026.12.22",
                     f"HEARTBEAT.md.pre-{BUILD_1224}"):  # a release trial's heartbeat capture (never in the add-on)
            with self.subTest(name=name):
                self.assertIsNotNone(RECOVERY_IMAGE_1224.match(name))
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_user_and_doctor_copies_are_neither(self):
        for name in ("openclaw.json.pre-manual", "openclaw.sqlite.pre-startup-migration-0f0f.bak",
                     "openclaw.json.pre-acp-2026", "exec-approvals.json.pre-exec-approvals-1", "HEARTBEAT.md.pre-edit"):
            with self.subTest(name=name):
                self.assertIsNone(RECOVERY_IMAGE_1224.match(name))
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))


if __name__ == "__main__":
    unittest.main()
