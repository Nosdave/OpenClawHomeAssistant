"""OpenClaw 2026.12.27 (0.5.99-full14 bundles it, 2026.12.26 was skipped; schemas 42/48, the same as from 2026.12.16).

No schema step: a full13 state (the version full14 updates from) and full12 and full11 states are current under the
2026.12.27 targets. The gate's capabilities, the command-owner check and the update cleanup's recovery naming are those
of 2026.12.25. Synthetic names only.
"""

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

RT = "2026.12.27"
BUILD_1227 = "2026.12.27-release-b93f6a2acf78-2027-01-01T09-42-51.000Z"  # dist/build-info.json buildId


class Caps1227Tests(unittest.TestCase):
    def test_same_caps_as_2026_12_25(self):
        self.assertEqual(C.runtime_caps(RT), C.runtime_caps("2026.12.25"))
        self.assertTrue(C.runtime_caps(RT)["abandoned_installs_cleaned"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))


class SchemaTests(unittest.TestCase):
    def verdict(self, app, runtime):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app=app, agents=("main", "haus"))
            return G.classify(st, {}, 42, 48, runtime)["schema_verdict"]

    def test_full13_to_full11_states_are_current(self):
        for app in ("2026.12.25", "2026.12.24", "2026.12.22"):
            with self.subTest(app=app):
                self.assertEqual(self.verdict(app, RT), "ok")

    def test_schemas_of_a_full14_state_are_those_of_full13(self):
        # the schema check alone does not hold a rollback; the state guard does (DOCS.md: restore the encrypted backup)
        self.assertEqual(self.verdict(RT, "2026.12.25"), "ok")


class RecoveryNamingTests(unittest.TestCase):
    def test_the_builds_recovery_names_are_startup_generations(self):
        for name in ("openclaw.sqlite.pre-2026.12.27", f"openclaw.sqlite.pre-{BUILD_1227}",
                     f"openclaw-agent.sqlite.pre-{BUILD_1227}-wal", "openclaw.json.pre-2026.12.25"):
            with self.subTest(name=name):
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_user_and_doctor_copies_are_not(self):
        for name in ("openclaw.json.pre-manual", "openclaw.sqlite.pre-startup-migration-0f0f.bak"):
            with self.subTest(name=name):
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))


if __name__ == "__main__":
    unittest.main()
