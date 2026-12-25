"""OpenClaw 2026.12.21 (0.5.99-full10 bundles 2026.12.21; schemas 42/48, the same as 2026.12.16 to 2026.12.19;
2026.12.20 was skipped).

No schema step: a full9 state (42/48, the version full10 updates from) and a full8 state are current under the
2026.12.21 targets. The cron and owner behaviour the
gate models is unchanged (same runtime caps; the doctor's command-owner check, the owner functions, the update
cleanup's recovery naming and the config-copy warning of `openclaw secrets apply` are the same code apart from minified
names). Synthetic names only.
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

RT = "2026.12.21"
BUILD_1221 = "2026.12.21-release-65b513ad4024-2026-12-25T07-14-20.000Z"  # dist/build-info.json buildId
# state-upgrade.ts RECOVERY_IMAGE in the 2026.12.21 dist: the same literal as in 2026.12.17 to 2026.12.19
RECOVERY_IMAGE_1221 = re.compile(
    r"^(.+)\.pre-((\d{4}\.\d+\.\d+(?:-(?:alpha|beta)\.\d+|-\d+)?)(?:-release)?(?:-[0-9a-f]{12})?"
    r"(?:-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d(?:\.\d{3})?Z)?(?:\.convergence)?(?:\.tmp-\d+)?)(-wal|-shm|-journal|\.seal)?$")


class Caps1221Tests(unittest.TestCase):
    def test_caps_as_2026_12_19_plus_dreaming_retired(self):
        """Only dreaming_retired (2026.12.20+) differs from 2026.12.19."""
        old, new = C.runtime_caps("2026.12.19"), C.runtime_caps(RT)
        self.assertEqual({k for k in new if new[k] != old.get(k)}, {"dreaming_retired"})
        self.assertTrue(new["dreaming_retired"])
        self.assertTrue(C.runtime_caps(RT)["cron_unbound_chat_account"])
        self.assertFalse(C.runtime_caps(RT)["cron_refusal"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))


class SchemaTests(unittest.TestCase):
    def test_full9_state_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.19", agents=("main", "haus"))
            cls = G.classify(st, {}, 42, 48, RT)
            self.assertEqual(cls["schema_verdict"], "ok", cls)

    def test_full8_state_is_current_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.18")
            self.assertEqual(G.classify(st, {}, 42, 48, RT)["schema_verdict"], "ok")

    def test_schemas_of_a_full10_state_are_those_of_full9(self):
        # the gate's schema check alone does not hold a rollback to full9; whether 2026.12.19 opens the config
        # 2026.12.21 wrote is another question (DOCS.md: the way back is the encrypted HA backup)
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app=RT)
            self.assertEqual(G.classify(st, {}, 42, 48, "2026.12.19")["schema_verdict"], "ok")


class RecoveryNamingTests(unittest.TestCase):
    """What 2026.12.21's update cleanup removes, against what the gate counts as a startup generation."""

    def test_the_builds_recovery_names_are_startup_generations(self):
        for name in ("openclaw.sqlite.pre-2026.12.21", f"openclaw.sqlite.pre-{BUILD_1221}",
                     f"openclaw-agent.sqlite.pre-{BUILD_1221}-wal", "openclaw.json.pre-2026.12.18", "openclaw.json.pre-2026.12.19"):
            with self.subTest(name=name):
                self.assertIsNotNone(RECOVERY_IMAGE_1221.match(name))
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_user_and_doctor_copies_are_neither(self):
        for name in ("openclaw.json.pre-manual", "openclaw.sqlite.pre-startup-migration-0f0f.bak",
                     "openclaw.json.pre-acp-2026", "exec-approvals.json.pre-exec-approvals-1"):
            with self.subTest(name=name):
                self.assertIsNone(RECOVERY_IMAGE_1221.match(name))
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))


if __name__ == "__main__":
    unittest.main()
