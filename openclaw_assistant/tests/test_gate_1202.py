"""OpenClaw 2026.12.2 (0.5.99-full1 bundles it; schemas 41/43).

What the 2026.12 line changes for the add-on (runtime_caps floors 2026.12.1):
- startup_inplace_upgrade (openclaw/openclaw#205165): the gateway start migrates outdated databases on the live
  files instead of by copy and swap; startup_upgrade_pending(inplace=True) mirrors its discovery.
- release_launcher (#203194): OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1 for every OpenClaw process, the marker
  <package root>/.openclaw-launcher is a runtime problem, the image holds an install-owner record.
- gateway_keeps_argv: the gateway process is found by its command line.
- no_implicit_model (#203271): the precheck names agents without a primary model.
- cron_owner_profiles (#201287): doctor's owner lines are repeated as gate notes.
- keep_warm_and_templates_on: the precheck names the two features that are on unless the config says false.
Synthetic states and configs only.
"""

import json
import os
import re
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
import test_gate_1110 as B  # noqa: E402

RT = "2026.12.2"
PREV = "2026.11.13"
S, A = 41, 43
AGENT = B.AGENT
NEW_CAPS = ("startup_inplace_upgrade", "release_launcher", "gateway_plugin_maintenance", "gateway_keeps_argv",
            "no_implicit_model", "cron_owner_profiles", "keep_warm_and_templates_on")
CFG = {"meta": {"lastTouchedVersion": PREV},
       "agents": {"defaults": {"model": {"primary": "vllm/qwen3.5-122b"}}, "list": [{"id": "main", "default": True}]},
       "models": {"providers": {"vllm": {"baseUrl": "http://127.0.0.1:8000/v1", "apiKey": "sk-local-synthetic",
                                         "auth": "api-key", "api": "openai-completions",
                                         "models": [{"id": "qwen3.5-122b"}]}}},
       "gateway": {"mode": "local", "auth": {"token": "SECRET-GATEWAY-TOKEN"}}}


def without_primary(**agents):
    """CFG without agents.defaults.model; `agents` replaces the agents block's other keys."""
    return dict(CFG, agents=dict({"list": [{"id": "main", "default": True}]}, **agents))


class CapabilityTests(unittest.TestCase):
    def test_floors(self):
        for v, on in (("2026.11.4", False), ("2026.11.10", False), (PREV, False), ("2026.12.1-beta.1", True),
                      ("2026.12.1", True), (RT, True), ("2027.1.1", True)):
            for cap in NEW_CAPS:
                self.assertEqual(C.runtime_caps(v)[cap], on, (v, cap))
        # the 2026.11 line's behaviour stays
        for cap in ("startup_state_upgrade", "cron_system_event_accounts", "cron_bound_live_fallbacks",
                    "config_rows_openai_default"):
            self.assertTrue(C.runtime_caps(RT)[cap], cap)

    def test_every_openclaw_process_runs_the_image_tree(self):
        self.assertIn("OPENCLAW_LAUNCHER_IPC", C.ENV_REMOVE)
        old = dict(os.environ)
        try:
            os.environ.update({"OPENCLAW_LAUNCHER_IPC": "/tmp/synthetic.sock",
                               "OPENCLAW_RELEASE_LAUNCHER_FORWARDED": "0"})
            env = C.openclaw_env()
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertEqual(env["OPENCLAW_RELEASE_LAUNCHER_FORWARDED"], "1")
        self.assertNotIn("OPENCLAW_LAUNCHER_IPC", env)
        self.assertEqual(env["OPENCLAW_SUPERVISOR_MODE"], "external")


class Env1202(T.GateEnv):
    """A state at the 2026.12.2 schemas (41/43) and a 2026.12.2 runtime package."""

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state, s=S, a=A, app=RT)
        self.write_cfg(dict(CFG, meta={"lastTouchedVersion": RT}))
        self.set_runtime(RT, S, A)
        self.sdb = self.state / "state" / "openclaw.sqlite"

    def pend(self, inplace=True):
        return G.startup_upgrade_pending(self.state, S, A, CFG, inplace=inplace)

    def paths_of(self, res):
        return [o["path"] for o in res["outdated"]]


class InplacePendingTests(Env1202):
    def test_a_current_state_has_nothing_pending(self):
        self.assertEqual(self.pend(), {"work_dirs": [], "outdated": []})
        self.assertEqual(self.pend(inplace=False), {"work_dirs": [], "outdated": []})

    def test_the_schemas_of_2026_11_13_are_outdated(self):
        B.sql(self.sdb, "PRAGMA user_version=40")
        B.sql(self.state / AGENT.format("main"), "PRAGMA user_version=42")
        self.assertEqual(self.pend()["outdated"], [
            {"path": "state/openclaw.sqlite", "kind": "state", "id": None, "uv": 40, "role": "state"},
            {"path": AGENT.format("main"), "kind": "agent", "id": "main", "uv": 42, "role": "configured"}])
        text = G.startup_upgrade_text(self.pend(), RT, S, A, inplace=True)
        self.assertIn("the gateway start of OpenClaw 2026.12.2 would migrate the state itself, on the live files "
                      "(one-way, outside the gate and its backup check; a .upgrade-* folder with a swap plan is "
                      "applied first): ", text)
        self.assertIn("state/openclaw.sqlite", text)
        self.assertIn(f"{AGENT.format('main')} (agent main, configured; schema 42 < 43)", text)
        self.assertNotIn("copy and swap", text)
        # the copy-and-swap wording of the 2026.11 line is unchanged
        self.assertIn("would upgrade the state by copy and swap (a full plaintext copy in .upgrade-*, then the "
                      "replaced files kept as *.pre-2026.11.13)", G.startup_upgrade_text(self.pend(), PREV, S, A))

    def test_a_state_database_at_version_0_no_longer_turns_the_agents_off(self):
        T.make_1004_agent_db(self.state, "old", uv=42)
        T.make_1004_agent_db(self.state, "fresh", uv=0)  # version 0 is never migrated
        B.sql(self.sdb, "PRAGMA user_version=0")
        self.assertEqual(self.pend(inplace=False), {"work_dirs": [], "outdated": []})
        self.assertEqual(self.pend()["outdated"], [{"path": AGENT.format("old"), "kind": "agent", "id": "old",
                                                    "uv": 42, "role": "orphan"}])

    def test_a_database_below_a_symlinked_directory_is_a_target(self):
        real = self.tmp / "elsewhere"
        T.make_1004_agent_db(real, "linked", uv=42)
        os.symlink(real / "agents" / "linked", self.state / "agents" / "linked")
        self.assertEqual(self.paths_of(self.pend(inplace=False)), [])
        self.assertEqual(self.paths_of(self.pend()), [AGENT.format("linked")])

    def test_what_the_deletion_journal_or_its_reconstruction_holds_stays_out(self):
        # the 2026.12 start leaves out only a completed deletion that keeps its files and migrates the other two;
        # the gate's doctor migrates none of them, so none is a reason to hold
        for aid in ("gone", "going", "held1", "tomb"):
            T.make_1004_agent_db(self.state, aid, uv=42)
        B.journal_row(self.state, "gone", 1, 0)  # retained
        B.journal_row(self.state, "going", 0, 1)  # pending
        B.recovery_hold(self.state, "held1", AGENT.format("held1"))
        B.journal_row(self.state, "tomb", 1, 1)  # a status-only tombstone holds nothing
        self.assertEqual(self.paths_of(self.pend()), [AGENT.format("tomb")])
        self.assertEqual(self.paths_of(self.pend(inplace=False)), [AGENT.format("tomb")])

    def test_work_dirs_still_count(self):
        (self.state / B.WORK).mkdir()
        planned = self.state / ".upgrade-2026.11.13-77-1764000000001"
        planned.mkdir()
        (planned / "plan.json").write_text('{"appVersion": "2026.11.13", "ops": []}')
        self.assertEqual(self.pend()["work_dirs"], [{"name": B.WORK, "plan": False},
                                                    {"name": planned.name, "plan": True}])

    def test_plan_holds_with_the_in_place_wording(self):
        B.sql(self.state / AGENT.format("main"), "PRAGMA user_version=42")
        gp = C.paths()
        got = G.plan_startup_upgrade(gp, C.runtime_package(), CFG)
        self.assertIsNotNone(got)
        self.assertIn("would migrate the state itself, on the live files", json.dumps(got))
        self.assertNotIn("copy and swap (a full plaintext copy", json.dumps(got))


class OrphanTextTests(unittest.TestCase):
    O = {"path": AGENT.format("old"), "id": "old", "uv": 42, "uv_after": 42, "outcome": "not-migrated"}

    def test_a_store_doctor_left_below_the_target(self):
        self.assertIn("still at schema 42 (target 43): doctor did not migrate it (refused or held back; oc-upgrade "
                      "log says why); the gateway start would migrate it itself, on the live file "
                      "(pc-startup-upgrade)", G.orphan_outcome_text(self.O, 43, True, True))
        self.assertIn("the gateway start would copy the state to upgrade it (pc-startup-upgrade)",
                      G.orphan_outcome_text(self.O, 43, True))
        self.assertIn("the gateway does not open it", G.orphan_outcome_text(self.O, 43))
        # inplace without the startup upgrade (no such runtime) changes nothing
        self.assertEqual(G.orphan_outcome_text(self.O, 43, False, True), G.orphan_outcome_text(self.O, 43))


class DoctorNoteTests(unittest.TestCase):
    def test_owner_lines(self):
        log = ("Paused automation nightly-report.2: the recorded creator profile has no ID. Select its owner in "
               "Automations, then enable it.\n"
               "Saved the recorded creator profile as the owner for 3 automation(s); existing tool permissions were "
               "preserved.\n")
        notes = G.doctor_notes(log)
        self.assertIn(["warn", "doctor paused automation nightly-report.2: its recorded human creator has no profile "
                               "id, so no owner could be saved for it. Select its owner on the Automations page of "
                               "the Control UI, review it, then re-enable it (openclaw automations enable <id>)"],
                      notes)
        self.assertIn(["info", "doctor saved the creator's profile as the owner of 3 automation(s) (tool permissions "
                               "unchanged); OpenClaw refuses a run whose owner profile no longer exists"], notes)
        self.assertEqual(len([n for n in notes if "automation" in n[1]]), 2)

    def test_one_automation_and_the_written_model(self):
        notes = G.doctor_notes("Saved the recorded creator profile as the owner for 1 automation; existing tool "
                               "permissions were preserved.\n"
                               "Set agents.defaults.model.primary to openai/gpt-6-astra: the model earlier releases "
                               "ran when no model was configured.\n"
                               "Set agents.entries.helper-2.model.primary to openai/gpt-6-astra: the model earlier "
                               "releases ran when no model was configured.\n")
        self.assertIn(["info", "doctor saved the creator's profile as the owner of 1 automation(s) (tool permissions "
                               "unchanged); OpenClaw refuses a run whose owner profile no longer exists"], notes)
        wrote = [n for n in notes if n[1].startswith("doctor wrote ")]
        self.assertEqual([n[0] for n in wrote], ["warn", "warn"])
        self.assertTrue(wrote[0][1].startswith("doctor wrote openai/gpt-6-astra into agents.defaults.model.primary: "
                                               "no model was configured there, and this OpenClaw no longer picks "
                                               "one by itself"), wrote[0][1])
        self.assertIn("into agents.entries.helper-2.model.primary", wrote[1][1])

    def test_other_text_is_no_note(self):
        for text in ("Paused automation: nothing to do", "Saved the recorded creator profile",
                     "Set agents.defaults.model.primary to openai/gpt-6-astra", "Doctor complete."):
            self.assertEqual([n for n in G.doctor_notes(text) if "automation" in n[1] or "doctor wrote" in n[1]], [],
                             text)


class AgentsWithoutPrimaryTests(unittest.TestCase):
    def test_a_default_primary_covers_every_agent(self):
        self.assertEqual(G.agents_without_primary(CFG), [])
        self.assertEqual(G.agents_without_primary({"agents": {"defaults": {"model": "vllm/q"},
                                                              "list": [{"id": "a"}, {"id": "b"}]}}), [])

    def test_without_a_default_each_agent_needs_its_own(self):
        cfg = {"agents": {"defaults": {"model": {"fallbacks": ["vllm/q"]}},
                          "list": [{"id": "main"}, {"id": "own", "model": "vllm/q"},
                                   {"id": "obj", "model": {"primary": "vllm/q"}},
                                   {"id": "blank", "model": {"primary": "  "}}, {"id": "", "model": "x"}, "junk"],
                          "entries": {"entry": {}, "entry-own": {"model": {"primary": "vllm/q"}},
                                      "main": {"model": "vllm/q"}, "blank": "junk"}}}
        self.assertEqual(G.agents_without_primary(cfg), ["blank", "entry"])

    def test_an_install_without_an_agent_list_has_the_agent_main(self):
        for cfg in ({}, {"agents": {}}, {"agents": {"defaults": {}}}, {"agents": "junk"}, None, [],
                    {"agents": {"defaults": {"model": {"primary": ""}}, "list": "junk"}}):
            self.assertEqual(G.agents_without_primary(cfg), ["main"], cfg)

    def test_text_for_a_config_of_the_implicit_era(self):
        for meta in ({"lastTouchedVersion": "2026.11.4"}, {"lastTouchedVersion": "2026.11.6"}, {}):
            text = G.no_primary_text(["main"], dict(without_primary(), meta=meta), RT)
            self.assertTrue(text.startswith("model selection: 1 agent(s) have no primary model configured (main), "
                                            "and OpenClaw 2026.12.2 no longer runs a model of its own choice for "
                                            "them (earlier releases ran openai/gpt-6-astra). "), text)
            self.assertTrue(text.endswith("This config was last written by OpenClaw 2026.11.6 or earlier, so doctor "
                                          "writes that former model into the config during this migration (its line "
                                          "is repeated at the end of the run)."), text)

    def test_text_with_provider_rows(self):
        text = G.no_primary_text(["main", "helper"], without_primary(), RT)
        self.assertIn("2 agent(s) have no primary model configured (main, helper)", text)
        self.assertIn("It takes the first model of models.providers instead (vllm comes first in openclaw.json), "
                      "which can be another model than before.", text)
        self.assertNotIn("doctor writes", text)

    def test_text_without_any_model(self):
        cfg = dict(without_primary(), models={"providers": {"empty": {"models": []}, "junk": "x"}})
        text = G.no_primary_text(["main"], cfg, RT)
        self.assertIn('answer "No model is configured" until one is chosen', text)
        self.assertTrue(text.endswith("Doctor does not set one: it does so only for a config last written by "
                                      "OpenClaw 2026.11.6 or earlier, and this one was written by 2026.11.13."), text)

    def test_many_agents_are_cut_and_no_secret_is_named(self):
        ids = [f"a{i:02d}" for i in range(11)]
        text = G.no_primary_text(ids, without_primary(), RT)
        self.assertIn("11 agent(s) have no primary model configured (a00, a01, a02, a03, a04, a05, a06, a07, "
                      "+3 more)", text)
        for bad in ("sk-local-synthetic", "SECRET-GATEWAY-TOKEN", "127.0.0.1"):
            self.assertNotIn(bad, text)


class PrecheckTests(Env1202):
    """The two precheck lines of a bump from 2026.11.13 (dry run; nothing is written)."""

    def precheck_lines(self, cfg, rt=RT):
        B.sql(self.sdb, "PRAGMA user_version=40",
              f"UPDATE schema_meta SET schema_version=40, app_version='{PREV}' WHERE meta_key='primary'")
        B.sql(self.state / AGENT.format("main"), "PRAGMA user_version=42",
              f"UPDATE schema_meta SET schema_version=42, app_version='{PREV}' WHERE meta_key='primary'")
        self.write_cfg(cfg)
        (self.upg / "gate").mkdir(parents=True, exist_ok=True)
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.11.4", "mode": "bump"}))
        self.set_runtime(rt, S if rt == RT else 40, A if rt == RT else 42)
        self.hooks()
        lines = []
        self.quiet(G.dry_run, emit=lines.append)
        return lines

    def test_new_defaults_are_named_for_each_unset_key(self):
        info = [ln for ln in self.precheck_lines(CFG) if "turns on what this config does not set" in ln]
        self.assertEqual(info, [
            "[gate] 1/8 info: OpenClaw 2026.12.2 turns on what this config does not set: "
            "agents.defaults.promptCacheKeepWarm (read-only prewarm requests to the model provider that keep the "
            "prompt cache of an idle chat warm; they count as model usage); "
            "gateway.controlUi.experimental.templates (ClawHub Templates in the Control UI: discover and add agent "
            "templates). To turn one off after the update: openclaw config set <key> false"])

    def test_a_key_the_config_sets_is_not_named(self):
        cfg = dict(CFG, agents=dict(CFG["agents"], defaults=dict(CFG["agents"]["defaults"],
                                                                  promptCacheKeepWarm=True)))
        info = [ln for ln in self.precheck_lines(cfg) if "turns on what this config does not set" in ln]
        self.assertEqual(len(info), 1)
        self.assertNotIn("promptCacheKeepWarm", info[0])
        self.assertIn("gateway.controlUi.experimental.templates", info[0])
        cfg["gateway"] = dict(CFG["gateway"], controlUi={"experimental": {"templates": False}})
        self.assertEqual([ln for ln in self.precheck_lines(cfg) if "turns on what this config does not set" in ln],
                         [])

    def test_agents_without_a_primary_model_are_a_warning(self):
        lines = self.precheck_lines(without_primary())
        warn = [ln for ln in lines if "model selection:" in ln]
        self.assertEqual(len(warn), 1, lines)
        self.assertTrue(warn[0].startswith("WARN [gate] 1/8 model selection: 1 agent(s) have no primary model "
                                           "configured (main), and OpenClaw 2026.12.2 no longer runs a model of its "
                                           "own choice for them"), warn[0])
        self.assertIn("It takes the first model of models.providers instead (vllm comes first", warn[0])
        for bad in ("sk-local-synthetic", "SECRET-GATEWAY-TOKEN"):
            self.assertNotIn(bad, "\n".join(lines))
        self.assertEqual([ln for ln in self.precheck_lines(CFG) if "model selection:" in ln], [])

    def test_neither_line_before_the_2026_12_line(self):
        lines = self.precheck_lines(without_primary(), rt=PREV)
        self.assertEqual([ln for ln in lines if "model selection:" in ln or "turns on what" in ln], [])


class ImageAndScriptTests(unittest.TestCase):
    """What the shell side does for the 2026.12 line (static checks; the sandbox rehearsal runs it)."""

    RUN = (ADDON / "run.sh").read_text(encoding="utf-8")
    WRAPPER = (ADDON / "openclaw-wrapper.sh").read_text(encoding="utf-8")
    DOCKERFILE = (ADDON / "Dockerfile").read_text(encoding="utf-8")
    PATTERN = r"openclaw-gateway|/openclaw\.mjs gateway run( |$)"

    def test_the_gateway_is_found_by_title_or_command_line(self):
        for name in ("run.sh", "oc-health.sh", "oc-gateway"):
            self.assertIn(f"'{self.PATTERN}'", (ADDON / name).read_text(encoding="utf-8"), name)
        self.assertEqual(self.RUN.count('pgrep -f "$GATEWAY_PROC_PATTERN"'), 3)
        self.assertNotRegex(self.RUN, r"pgrep -f \"?openclaw-gateway")
        rx = re.compile(self.PATTERN)  # the same in POSIX ERE (pgrep) and here
        for cmd in ("openclaw-gateway", "node /usr/local/lib/node_modules/openclaw/openclaw.mjs gateway run",
                    "node /usr/local/lib/node_modules/openclaw/openclaw.mjs gateway run --port 18789"):
            self.assertTrue(rx.search(cmd), cmd)
        for cmd in ("node /usr/local/lib/node_modules/openclaw/openclaw.mjs gateway running",
                    "node /usr/local/lib/node_modules/openclaw/openclaw.mjs gateway status",
                    "node /usr/local/lib/node_modules/openclaw/openclaw.mjs doctor --fix",
                    "node /usr/local/lib/node_modules/openclaw/openclaw.mjs update plugins --json",
                    "node openclaw_mjs gateway run"):
            self.assertFalse(rx.search(cmd), cmd)

    def test_the_package_entry_never_hands_over_to_a_release_launcher(self):
        for name, text in (("run.sh", self.RUN), ("openclaw-wrapper.sh", self.WRAPPER)):
            self.assertRegex(text, r"(?m)^export OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1$", name)
        self.assertIn('for candidate in "${pkg_dir}/.openclaw-launcher" "${pkg_dir}/.git/openclaw-launcher"; do',
                      self.RUN)
        self.assertIn("which redirects it to another OpenClaw release", self.RUN)
        self.assertIn("if [ -d /config/.openclaw/git-install ]; then", self.RUN)
        # 2026.12.3: OPENCLAW_LAUNCHER_IPC wins over OPENCLAW_NO_RESPAWN in the restart decision (#211114)
        unset = self.RUN.split("\nunset INVOCATION_ID ", 1)[1].split("\nwhile ", 1)[0]
        self.assertIn("OPENCLAW_LAUNCHER_IPC", unset)

    def test_the_image_names_itself_as_the_owner_of_the_install(self):
        lines = [ln for ln in self.DOCKERFILE.splitlines()
                 if '> "$pkg/openclaw-install-owner.json"' in ln and "printf" in ln]
        self.assertEqual(len(lines), 1)
        a = lines[0].index("'{") + 1
        owner = json.loads(lines[0][a:lines[0].index("}'", a) + 1])
        self.assertEqual({k: owner[k] for k in ("schemaVersion", "owner")},
                         {"schemaVersion": 1, "owner": "container-image"})
        self.assertEqual(sorted(owner), ["displayName", "owner", "schemaVersion", "updateHint"])
        self.assertIn("Update the add-on in Home Assistant", owner["updateHint"])
        self.assertIn('test ! -e "$pkg/.openclaw-launcher" && test ! -e "$pkg/.git/openclaw-launcher"',
                      self.DOCKERFILE)

    def test_the_wrapper_refuses_what_writes_outside_the_gate(self):
        self.assertIn("--client-credentials", self.WRAPPER)
        self.assertIn("openclaw setup --terminal-path is disabled in this Home Assistant add-on.", self.WRAPPER)


if __name__ == "__main__":
    unittest.main()
