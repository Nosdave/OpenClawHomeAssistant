"""OpenClaw 2026.12.6 to 2026.12.10 (0.5.99-full4 bundles 2026.12.10; schemas 42/47).

From 2026.12.6 the first gateway start of a new build copies the targets of a pending startup migration (or config
repair) to <file>.pre-<build id>.convergence (state-upgrade-startup.ts captureStateUpgradeConvergenceRestore). The
manifest stays in memory and nothing removes the copies outside a release trial, so the add-on treats them as startup
generations (deleted after a healthy start, cleanup D2). Synthetic files only.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ADDON = TESTS.parent
for _p in (str(ADDON), str(TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import oc_gate as G  # noqa: E402

BUILD = "2026.12.7-release-717efdcffbbe-2026-12-09T21-38-30.896Z"
BUILD_1208 = "2026.12.8-release-d62c5728597f-2026-12-10T18-08-53.513Z"  # dist/build-info.json buildId
BUILD_1210 = "2026.12.10-release-0f68edcaed4a-2026-12-12T02-10-21.797Z"  # dist/build-info.json buildId


class ConvergenceCopyTests(unittest.TestCase):
    def test_regex_matches_the_convergence_copies(self):
        for name in (f"openclaw.sqlite.pre-{BUILD}.convergence",
                     f"openclaw-agent.sqlite.pre-{BUILD}.convergence",
                     f"openclaw.sqlite.pre-{BUILD}.convergence-wal",
                     f"openclaw.sqlite.pre-{BUILD}.convergence-shm",
                     f"openclaw.json.pre-{BUILD}.convergence",
                     f"openclaw.sqlite.pre-{BUILD_1208}.convergence",
                     f"openclaw-agent.sqlite.pre-{BUILD_1210}.convergence",
                     "openclaw.sqlite.pre-2026.12.7", "openclaw.sqlite.pre-2026.11.10-beta.1"):
            with self.subTest(name=name):
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_regex_rejects_other_copies(self):
        for name in ("openclaw.sqlite.pre-startup-migration-5b159c65-067f-8181-8a66-84f697c13798.bak",
                     "openclaw.sqlite.pre-startup-migration-x.scoped.bak", "acp.json.pre-acp-1",
                     "exec-approvals.json.pre-exec-approvals-2", "openclaw.sqlite.pre-2026.12.7-release-zz.convergence",
                     f"openclaw.sqlite.pre-{BUILD}.convergence.bak", "openclaw.sqlite"):
            with self.subTest(name=name):
                self.assertIsNone(G.STARTUP_GENERATION_RE.fullmatch(name))

    def test_leftovers_list_them_as_generations(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            (st / "state").mkdir()
            (st / "agents" / "mail_reader" / "agent").mkdir(parents=True)
            files = [Path("state") / f"openclaw.sqlite.pre-{BUILD}.convergence",
                     Path("agents/mail_reader/agent") / f"openclaw-agent.sqlite.pre-{BUILD}.convergence"]
            for f in files:
                (st / f).write_bytes(b"x" * 10)
            (st / "state" / "openclaw.sqlite").write_bytes(b"db")
            (st / "state" / "openclaw.sqlite.pre-startup-migration-abc.bak").write_bytes(b"bak")
            left = G.startup_upgrade_leftovers(st, {})
            self.assertEqual(set(left["generations"]), {str(f) for f in files})
            real = os.path.realpath(st)
            for f in files:
                self.assertEqual(G._startup_leftover_parts(real, os.path.join(real, str(f))), str(f).split("/"))


if __name__ == "__main__":
    unittest.main()
