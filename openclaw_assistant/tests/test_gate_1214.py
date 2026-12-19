"""OpenClaw 2026.12.14 (0.5.99-full5 bundles 2026.12.14; schemas 42/47 as in 2026.12.10, so no migration).

2026.12.11 (the first full5 target, never shipped) and 2026.12.12/2026.12.13 (skipped) have the same schemas. The cron
and owner behaviour the gate models is unchanged from 2026.12.10: the runtime caps are the same, the
precheck names the jobs without a recorded account, and no refusal or fixup line appears. Synthetic files only.
"""

import json
import sys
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
import test_gate_1113 as R  # noqa: E402
import test_gate_1207 as V  # noqa: E402
import test_gate_cron_binding as CB  # noqa: E402

RT = "2026.12.14"
BUILD_1214 = "2026.12.14-release-2b74bd89eaeb-2026-12-17T02-04-53.000Z"  # dist/build-info.json buildId


class Caps1214Tests(unittest.TestCase):
    def test_same_caps_as_2026_12_10(self):
        self.assertEqual(C.runtime_caps(RT), C.runtime_caps("2026.12.10"))
        self.assertTrue(C.runtime_caps(RT)["cron_unbound_chat_account"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))

    def test_startup_generation_names_of_the_build(self):
        # 2026.12.14 writes no .convergence copies; its plain .pre-<version> names still count as startup generations
        for name in ("openclaw.sqlite.pre-2026.12.14", f"openclaw.sqlite.pre-{BUILD_1214}.convergence"):
            with self.subTest(name=name):
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))
        self.assertTrue(V.BUILD_1210.startswith("2026.12.10-release-"))


class Cron1214GateTests(T.GateEnv):
    """CB.CFG_GLM with the 2026.11.4 rehearsal jobs (none has a recorded account) on a 2026.12.14 runtime."""

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state, agents=("main", "haus"), content=True)
        CB.add_jobs(self.state, CB.GLM_JOBS)
        CB.add_jobs(self.state, R.GLM_OFF, start=20)
        self.write_cfg(CB.CFG_GLM)
        (self.upg / "gate").mkdir(parents=True, exist_ok=True)
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.12.10", "mode": "bump"}))
        self.set_runtime(RT, 42, 47)
        self.hooks()

    def test_precheck_names_the_jobs_and_no_refusal_or_fixup(self):
        lines = []
        self.quiet(G.dry_run, emit=lines.append)
        text = "\n".join(lines)
        info = [ln for ln in lines if "have no recorded inference account: OpenClaw 2026.12.14 no longer refuses" in ln]
        self.assertEqual(len(info), 1, text)
        for bad in ("config fixup", "#192195", "refuses glm", "WARN [gate] cron job", "kept working by the automatic"):
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()
