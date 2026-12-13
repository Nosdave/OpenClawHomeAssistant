"""OpenClaw 2026.12.9/2026.12.10 (0.5.99-full4 bundles 2026.12.10; schemas 42/47).

2026.12.9 removes the cron inference-account system (runtime_caps RUNTIME_CAPS_UNTIL): no refusal of a job without a
recorded account, no doctor binding migration, no start-time warning. Such a job chooses its account like a chat turn.
The gate's cron inference-account checks (forecast, automatic config fixup, postcondition report) must stay quiet on
these runtimes, and the precheck names the new behaviour once (cron_unbound_chat_account). Synthetic fixtures only.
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
import test_gate_cron_binding as CB  # noqa: E402

RT = "2026.12.10"


class UnboundTextTests(unittest.TestCase):
    def test_caps(self):
        caps = C.runtime_caps(RT)
        self.assertTrue(caps["cron_unbound_chat_account"])
        for name in ("cron_refusal", "cron_doctor_migration", "cron_load_warn_stored_only"):
            self.assertFalse(caps[name], name)
        self.assertFalse(C.runtime_caps("2026.12.8")["cron_unbound_chat_account"])

    def test_text(self):
        text = G.cron_unbound_chat_text(2, RT)
        self.assertTrue(text.startswith("2 enabled automation(s) have no recorded inference account: OpenClaw "
                                        "2026.12.10 no longer refuses such jobs; they choose their account like a "
                                        "chat turn"), text)


class Cron1210GateTests(T.GateEnv):
    """CB.CFG_GLM with the 2026.11.4 rehearsal jobs (none has a recorded account) on a 2026.12.10 runtime."""

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state, agents=("main", "haus"), content=True)
        CB.add_jobs(self.state, CB.GLM_JOBS)
        CB.add_jobs(self.state, R.GLM_OFF, start=20)
        self.write_cfg(CB.CFG_GLM)
        (self.upg / "gate").mkdir(parents=True, exist_ok=True)
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.10.4", "mode": "bump"}))
        self.set_runtime(RT, 42, 47)
        self.hooks()
        self.sdb = self.state / "state" / "openclaw.sqlite"

    def test_count_matches_the_jobs(self):
        n = G.cron_unbound_job_count(self.sdb)
        self.assertEqual(n, len([x for x in G.cron_jobs_inventory(self.sdb) if x["enabled"]
                                 and (x["job"] or {}).get("payload", {}).get("kind") in (None, "agentTurn")]))
        self.assertGreater(n, 0)

    def test_precheck_names_the_new_behaviour_and_no_refusal_or_fixup(self):
        lines = []
        self.quiet(G.dry_run, emit=lines.append)
        text = "\n".join(lines)
        info = [ln for ln in lines if "have no recorded inference account: OpenClaw 2026.12.10 no longer refuses" in ln]
        self.assertEqual(len(info), 1, text)
        self.assertTrue(info[0].startswith("[gate] 1/8 info: "), info[0])
        for bad in ("config fixup", "#192195", "refuses glm", "WARN [gate] cron job", "kept working by the automatic"):
            self.assertNotIn(bad, text)

    def test_no_forecast_or_fixup_state(self):
        g = G.Gate(emit=lambda s: None)
        g.pkg = C.runtime_package()
        g.cfg = json.loads((self.state / "openclaw.json").read_text())
        g.cfg_raw = (self.state / "openclaw.json").read_text()
        g.j = None
        g.dry_run = True
        g.cron_binding_forecast({}, "bump")
        self.assertNotIn("cron_binding_plan", g.facts)


if __name__ == "__main__":
    unittest.main()
