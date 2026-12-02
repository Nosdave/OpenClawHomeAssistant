"""OpenClaw 2026.11.13 (0.5.94-full8 bundles it; schemas 40/42 as 2026.11.10 and 2026.11.11; REPORT ONLY).

runtime_caps cron_system_event_accounts (floor 2026.11.13; 3bc9731b12e, openclaw/openclaw#207275): doctor's
inference-account migration and the gateway's start warning also cover saved system-event cron jobs, whatever their
session target. A system-event job created with 2026.11.13 or later carries systemEventAccount "session", follows its
session's account and is neither bound nor refused. The gate only lists the others that have no recorded account:
before doctor (what it will do) and after it (the ones it left).
Synthetic jobs only.
"""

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

RT = "2026.11.13"


def job(jid, kind="systemEvent", target="main", agent="main", enabled=True, authority=False, retired=False, **extra):
    return {"id": jid, "name": f"Job {jid}", "enabled": enabled, "runtime_authority": authority,
            "retired_review": retired,
            "job": dict({"agentId": agent, "sessionTarget": target, "payload": {"kind": kind}}, **extra)}


class CapabilityTests(unittest.TestCase):
    def test_floor(self):
        for v, on in (("2026.11.4", False), ("2026.11.10", False), ("2026.11.11", False), ("2026.11.12", False),
                      ("2026.11.13-beta.1", True), ("2026.11.13", True), ("2026.12.1", True)):
            self.assertEqual(C.runtime_caps(v)["cron_system_event_accounts"], on, v)
        # the 2026.11.10 line's behaviour stays
        for cap in ("cron_bound_live_fallbacks", "cron_load_warn_stored_only", "cron_doctor_binds_codex",
                    "startup_state_upgrade", "config_rows_openai_default"):
            self.assertTrue(C.runtime_caps(RT)[cap], cap)


class SystemEventJobsTests(unittest.TestCase):
    JOBS = [
        job("legacy-main"),
        job("legacy-isolated", target="isolated", enabled=False),
        job("follows", systemEventAccount="session"),
        job("bound", inferenceBinding={"version": 1, "provider": "openai", "profileId": "openai:synthetic"}),
        job("bound-old", authProfileBinding={"profileId": "openai:synthetic"}),
        job("authority", authority=True),
        job("turn", kind="agentTurn", target="isolated"),
        job("retired", retired=True),
        job("other-agent", agent="gone"),
        {"id": "unparsable", "name": "x", "enabled": True, "runtime_authority": False, "job": None},
    ]

    def test_only_unbound_jobs_without_the_session_marker(self):
        got = G.cron_system_event_jobs(self.JOBS, "main", {"main"})
        self.assertEqual(got, [{"id": "legacy-main", "name": "Job legacy-main", "enabled": True},
                               {"id": "legacy-isolated", "name": "Job legacy-isolated", "enabled": False}])
        # without an agent check the job of the unconfigured agent is listed too
        self.assertEqual([a["id"] for a in G.cron_system_event_jobs(self.JOBS)],
                         ["legacy-main", "legacy-isolated", "other-agent"])
        self.assertEqual(G.cron_system_event_jobs([]), [])
        self.assertEqual(G.cron_system_event_jobs(None), [])

    def test_line_before_and_after_doctor(self):
        se = G.cron_system_event_jobs(self.JOBS, "main", {"main"})
        before = G.cron_system_event_line({"runtime": RT, "system_event": se, "system_event_pending": True})
        self.assertEqual(before, (
            "2 saved system-event cron job(s) (1 of them disabled) (reminders that post into a session) have no "
            "recorded inference account: OpenClaw 2026.11.13 doctor records one for such jobs too during this "
            "migration, the account of the model their session runs on, when that is a stored login (a model on a "
            "configured key needs none). A job it cannot settle is named in its output ('Automation <name> (<id>): "
            "...', oc-upgrade log) and listed again after the migration: 'Job legacy-main' (legacy-main), "
            "'Job legacy-isolated' (legacy-isolated)"))
        after = G.cron_system_event_line({"runtime": RT, "system_event": se[:1], "system_event_count": 4})
        self.assertTrue(after.startswith(
            "4 saved system-event cron job(s) (reminders that post into a session) have no recorded inference "
            "account after doctor: either their session's model runs on a configured key (nothing to record, they "
            "run as before), or doctor could not choose an account"), after)
        self.assertIn("OpenClaw 2026.11.13 refuses their runs ('Automation has no recorded inference account'), as "
                      "it did before this version", after)
        self.assertIn("openclaw automations edit <id> --model '<the session's model>@<profile id>'", after)
        self.assertTrue(after.endswith("need none: 'Job legacy-main' (legacy-main) and 3 more"), after)
        for line in (before, after):
            self.assertNotIn("openai:synthetic", line)  # never a profile id

    def test_bound_jobs_and_their_line(self):
        got = G.cron_system_event_jobs(self.JOBS, "main", {"main"}, bound=True)
        self.assertEqual(got, [{"id": "bound", "name": "Job bound", "enabled": True, "provider": "openai"},
                               {"id": "bound-old", "name": "Job bound-old", "enabled": True, "provider": None}])
        line = G.cron_system_event_bound_line({"runtime": RT, "system_event_bound": got})
        self.assertEqual(line, (
            "2 saved system-event cron job(s) (reminders that post into a session) have a recorded inference "
            "account: OpenClaw 2026.11.13 doctor records the account of the model their session runs on for such "
            "jobs (openclaw/openclaw#207275), so they are no longer refused at a stored login. To record another "
            "account: openclaw automations edit <id> --model '<the session's model>@<profile id>': 'Job bound' "
            "(bound) on openai, 'Job bound-old' (bound-old)"))
        self.assertNotIn("openai:synthetic", line)
        self.assertIsNone(G.cron_system_event_bound_line({"runtime": RT}))
        self.assertIsNone(G.cron_system_event_bound_line({"runtime": "2026.11.11", "system_event_bound": got}))
        self.assertIn("and 3 more", G.cron_system_event_bound_line(
            {"runtime": RT, "system_event_bound": got[:1], "system_event_bound_count": 4}))

    def test_no_line_without_jobs_or_before_the_floor(self):
        se = [{"id": "x", "name": "X", "enabled": True}]
        self.assertIsNone(G.cron_system_event_line({"runtime": RT}))
        self.assertIsNone(G.cron_system_event_line({"runtime": RT, "system_event": []}))
        self.assertIsNone(G.cron_system_event_line({"runtime": "2026.11.11", "system_event": se}))
        self.assertIsNone(G.cron_system_event_line(None))
        self.assertIsNotNone(G.cron_system_event_line({"runtime": RT, "system_event": se}))

    def test_job_names_are_escaped_and_cut(self):
        se = [{"id": "i" * 200, "name": "Water the plants \x1b[31m" + "and so on " * 20, "enabled": True}]
        line = G.cron_system_event_line({"runtime": RT, "system_event": se})
        self.assertNotIn("\x1b", line)
        self.assertIn("'Water the plants \\x1b[31mand so on ", line)
        self.assertIn(" (" + "i" * 80 + ")", line)
        self.assertNotIn("i" * 81, line)


class KeyOnlyNoteTests(unittest.TestCase):
    def test_note_is_right_for_both_versions(self):
        notes = [fn(m) for _lvl, rx, fn in G._NOTE_RES
                 for m in [rx.search("2 automations are not bound to the conversation that created them")] if m]
        self.assertEqual(len(notes), 1)
        self.assertIn("keep their own board and workspace", notes[0])
        self.assertIn("from OpenClaw 2026.11.13 an eligible detached run of them can read that conversation's memory",
                      notes[0])
        self.assertNotIn("without that conversation's board, memory or workspace", notes[0])


class MemoryProvenanceNoteTests(unittest.TestCase):
    """Doctor's check core/doctor/memory-provenance (2026.11.10+): the gate repeats it at the end of a run."""

    BOX = (
        "\u2502  Agent \"main\": USER.md is excluded from automatic context: its   \u2502\n"
        "\u2502  memory provenance is untrusted. Last recorded tracked write:       \u2502\n"
        "\u2502  2026-11-20T08:15:00.000Z, session agent:main:main. The record      \u2502\n"
        "\u2502  names only the latest tracked write, not necessarily the write     \u2502\n"
        "\u2502  that quarantined the file.                                         \u2502\n")

    def test_note_for_one_and_for_several_agents(self):
        notes = G.doctor_notes(self.BOX + "MEMORY.md is excluded from automatic context: its memory provenance is "
                                          "untrusted.\nusers/anna_1/USER.md is excluded from automatic context: its "
                                          "memory provenance is system.\n")
        mine = [n for n in notes if "not loaded into the agent's context automatically" in n[1]]
        self.assertEqual([n[0] for n in mine], ["warn"] * 3)
        self.assertTrue(mine[0][1].startswith(
            "USER.md of agent main is not loaded into the agent's context automatically: OpenClaw recorded its last "
            "tool write as untrusted (written in a turn that was not the owner's or that had web results before it, "
            "or changed outside OpenClaw's file tools and then written by a tool again). Doctor only reports this"),
            mine[0][1])
        self.assertTrue(mine[1][1].startswith("MEMORY.md is not loaded"), mine[1][1])
        self.assertTrue(mine[2][1].startswith("users/anna_1/USER.md is not loaded"), mine[2][1])
        self.assertIn("recorded its last tool write as system", mine[2][1])
        for n in mine:
            self.assertNotIn("agent:main:main", n[1])  # the session stays in the doctor log

    def test_other_files_and_texts_give_no_note(self):
        for text in ("AGENTS.md is excluded from automatic context: its memory provenance is untrusted.",
                     "USER.md is included in automatic context.",
                     "Memory provenance inspection failed for ~/clawd: boom"):
            self.assertEqual([n for n in G.doctor_notes(text) if "not loaded into" in n[1]], [], text)


if __name__ == "__main__":
    unittest.main()
