"""OpenClaw 2026.12.18 (0.5.99-full8 bundles 2026.12.18; schemas 42/48, the same as 2026.12.16 and 2026.12.17).

No schema step: a full7 state (42/48) is current under the 2026.12.18 targets. The cron and owner behaviour the gate
models is unchanged from 2026.12.17 (same runtime caps; the doctor's command-owner check and the owner functions are the
same code apart from minified names).

2026.12.18 keeps the update cleanup's recovery naming of 2026.12.17 (state-upgrade.ts RECOVERY_IMAGE is the same
literal), so `openclaw.json.pre-manual` and other `.pre-*` copies a user made stay, and the gate's startup-generation
pattern still matches every recovery name of the build the add-on ships. New in 2026.12.18: a gateway start or restart
skips an agent database OpenClaw has already refused as corrupt instead of failing (state-upgrade-databases.ts
discoverDatabases skipCorruptAgentStores). The gate still checks every database itself before the start (quick_check,
the hard finding sqlite-corrupt, tested in test_gate.py), so a corrupt store holds the update as before. Synthetic names
only.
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

RT = "2026.12.18"
BUILD_1218 = "2026.12.18-release-1cb84450d50a-2026-12-22T13-23-17.000Z"  # dist/build-info.json buildId
# state-upgrade.ts RECOVERY_IMAGE in the 2026.12.18 dist: the same literal as in 2026.12.17
RECOVERY_IMAGE_1218 = re.compile(
    r"^(.+)\.pre-((\d{4}\.\d+\.\d+(?:-(?:alpha|beta)\.\d+|-\d+)?)(?:-release)?(?:-[0-9a-f]{12})?"
    r"(?:-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d(?:\.\d{3})?Z)?(?:\.convergence)?(?:\.tmp-\d+)?)(-wal|-shm|-journal|\.seal)?$")


class Caps1218Tests(unittest.TestCase):
    def test_same_caps_as_2026_12_17(self):
        self.assertEqual(C.runtime_caps(RT), C.runtime_caps("2026.12.17"))
        self.assertTrue(C.runtime_caps(RT)["cron_unbound_chat_account"])
        self.assertFalse(C.runtime_caps(RT)["cron_refusal"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))


class SchemaTests(unittest.TestCase):
    def test_full7_state_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.17", agents=("main", "haus"))
            cls = G.classify(st, {}, 42, 48, RT)
            self.assertEqual(cls["schema_verdict"], "ok", cls)

    def test_schemas_of_a_full8_state_are_those_of_full7(self):
        # the gate's schema check alone does not hold a rollback to full7; whether 2026.12.17 opens the config
        # 2026.12.18 wrote is another question (DOCS.md: the way back is the encrypted HA backup)
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app=RT)
            self.assertEqual(G.classify(st, {}, 42, 48, "2026.12.17")["schema_verdict"], "ok")


class RecoveryNamingTests(unittest.TestCase):
    """What 2026.12.18's update cleanup removes, against what the gate counts as a startup generation."""

    def test_the_builds_recovery_names_are_startup_generations(self):
        for name in ("openclaw.sqlite.pre-2026.12.18", f"openclaw.sqlite.pre-{BUILD_1218}",
                     f"openclaw-agent.sqlite.pre-{BUILD_1218}-wal", "openclaw.json.pre-2026.12.17"):
            with self.subTest(name=name):
                self.assertIsNotNone(RECOVERY_IMAGE_1218.match(name))
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_user_and_doctor_copies_are_neither(self):
        for name in ("openclaw.json.pre-manual", "openclaw.sqlite.pre-startup-migration-0f0f.bak",
                     "openclaw.json.pre-acp-2026", "exec-approvals.json.pre-exec-approvals-1"):
            with self.subTest(name=name):
                self.assertIsNone(RECOVERY_IMAGE_1218.match(name))
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))


if __name__ == "__main__":
    unittest.main()
