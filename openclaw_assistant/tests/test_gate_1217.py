"""OpenClaw 2026.12.17 (0.5.99-full7 bundles 2026.12.17; schemas 42/48, the same as 2026.12.16).

No schema step: a full6 state (42/48) is current under the 2026.12.17 targets, and a rollback to full6 opens it too.
The cron and owner behaviour the gate models is unchanged from 2026.12.16 (same runtime caps).

2026.12.17 narrows the files an update's cleanup removes beside the state files to its recovery naming
(openclaw/openclaw#228439, state-upgrade.ts parseRecoveryImage / RECOVERY_IMAGE): `openclaw.json.pre-manual` and
other `.pre-*` copies a user made stay. The gate's own startup-generation pattern never matched those, so its cleanup
(D2) is unchanged; every recovery name of a build the add-on ships is one the gate recognises. Synthetic names only.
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

RT = "2026.12.17"
BUILD_1217 = "2026.12.17-release-db01929db97d-2026-12-21T06-37-40.000Z"  # dist/build-info.json buildId
# state-upgrade.ts RECOVERY_IMAGE in the 2026.12.17 dist (the names pruneGenerations removes after an update)
RECOVERY_IMAGE_1217 = re.compile(
    r"^(.+)\.pre-((\d{4}\.\d+\.\d+(?:-(?:alpha|beta)\.\d+|-\d+)?)(?:-release)?(?:-[0-9a-f]{12})?"
    r"(?:-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d(?:\.\d{3})?Z)?(?:\.convergence)?(?:\.tmp-\d+)?)(-wal|-shm|-journal|\.seal)?$")


class Caps1217Tests(unittest.TestCase):
    def test_same_caps_as_2026_12_16(self):
        self.assertEqual(C.runtime_caps(RT), C.runtime_caps("2026.12.16"))
        self.assertTrue(C.runtime_caps(RT)["cron_unbound_chat_account"])
        self.assertFalse(C.runtime_caps(RT)["cron_refusal"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))


class SchemaTests(unittest.TestCase):
    def test_full6_state_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.16", agents=("main", "haus"))
            cls = G.classify(st, {}, 42, 48, RT)
            self.assertEqual(cls["schema_verdict"], "ok", cls)

    def test_rollback_to_full6_opens_a_full7_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app=RT)
            self.assertEqual(G.classify(st, {}, 42, 48, "2026.12.16")["schema_verdict"], "ok")


class RecoveryNamingTests(unittest.TestCase):
    """#228439: what 2026.12.17's update cleanup removes, against what the gate counts as a startup generation."""

    def test_the_builds_recovery_names_are_startup_generations(self):
        for name in ("openclaw.sqlite.pre-2026.12.17", f"openclaw.sqlite.pre-{BUILD_1217}",
                     f"openclaw-agent.sqlite.pre-{BUILD_1217}.convergence",
                     f"openclaw-agent.sqlite.pre-{BUILD_1217}.convergence-wal", "openclaw.json.pre-2026.12.16"):
            with self.subTest(name=name):
                self.assertIsNotNone(RECOVERY_IMAGE_1217.match(name))
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_user_and_doctor_copies_are_neither(self):
        # 2026.12.16 removed openclaw.json.pre-manual after an update; 2026.12.17 leaves it, and so does the gate
        for name in ("openclaw.json.pre-manual", "openclaw.sqlite.pre-startup-migration-0f0f.bak",
                     "openclaw.json.pre-acp-2026", "exec-approvals.json.pre-exec-approvals-1"):
            with self.subTest(name=name):
                self.assertIsNone(RECOVERY_IMAGE_1217.match(name))
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))


if __name__ == "__main__":
    unittest.main()
