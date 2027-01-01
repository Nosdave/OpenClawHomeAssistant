"""OpenClaw 2026.11.1 (the image default since the full5 prep): what changed in the gate against 2026.10.10.

- openclaw/openclaw#186305: doctor keeps an invalid heartbeat.activeHours window instead of removing it, and with
  #187192 `doctor --fix` then exits 1 ("Doctor blocked; required repairs remain incomplete.") after the migration has
  started. The precheck holds first with the hard code config-heartbeat-hours (oc_common.runtime_caps
  heartbeat_hours_kept); nothing changes for 2026.10.4 or 2026.10.10, whose doctor removes the window.
- #187192: a blocked doctor is its own hard code doctor-blocked whose reason lists doctor's [error] findings, instead of
  the generic doctor-failed (or doctor-held-back when a held-store warning came first).
Doctor texts are the 2026.11.1 ones (doctor-health.ts, doctor-config-validation-findings.ts,
doctor-health-contribution.ts renderStructuredHealthFindings, legacy-config-core-migrate.ts).
"""

import json
import os
import shutil
import sqlite3
import sys
import unittest
import unittest.mock
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ADDON = TESTS.parent
for _p in (str(ADDON), str(TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import oc_common as C  # noqa: E402
import oc_gate as G  # noqa: E402
import oc_migrate as M  # noqa: E402
import test_gate as T  # noqa: E402

CAPS_1111 = C.runtime_caps("2026.11.1")
BLOCKED_OUTRO = "└  Doctor blocked; required repairs remain incomplete."
FIX_CONFIG = ("  fix: Run `openclaw doctor --fix` to migrate or remove retired keys. If no migration applies, correct the "
              "value or use `openclaw config unset <key>` with the rejected key path, then rerun Doctor.")
KEPT_WARNING = ('│  - Kept invalid agents.defaults.heartbeat.activeHours.start="25:00": invalid time (use "HH:MM" 24h '
                'format). Heartbeat config remains invalid; fix the value, then rerun "openclaw doctor --fix".')


def blocked_text(*findings, before=()):
    lines = list(before)
    for check, path, message, fix in findings:
        lines.append(f"[error] {check}{' ' + path if path else ''} - {message}")
        lines.append(fix)
    lines.append(BLOCKED_OUTRO)
    return "\n".join(lines) + "\n"


class HeartbeatHoursFindingTests(unittest.TestCase):
    def codes(self, cfg, caps=CAPS_1111):
        return M.heartbeat_hours_findings(cfg, caps=caps, runtime="2026.11.1")

    def hb(self, **active):
        return {"agents": {"defaults": {"heartbeat": {"every": "30m", "activeHours": active}}}}

    def test_capability_by_version(self):
        self.assertTrue(CAPS_1111["heartbeat_hours_kept"])
        for v in ("2026.10.4", "2026.10.10", "2026.11.0"):
            self.assertFalse(C.runtime_caps(v)["heartbeat_hours_kept"], v)
        self.assertTrue(C.runtime_caps("2026.11.5-beta.1")["heartbeat_hours_kept"])

    def test_off_before_2026_11_1(self):
        bad = self.hb(start="25:00", end="08:00")
        self.assertEqual(self.codes(bad, caps=None), [])
        self.assertEqual(self.codes(bad, caps=C.runtime_caps("2026.10.10")), [])
        self.assertEqual(self.codes(bad, caps=C.runtime_caps("2026.10.4")), [])

    def test_valid_windows_pass(self):
        for active in ({"start": "08:00", "end": "22:30"}, {"start": "00:00", "end": "24:00", "timezone": "UTC"},
                       {"start": "", "end": ""}, {}, {"timezone": "Europe/Berlin"}, {"start": "23:59"}):
            with self.subTest(active=active):
                self.assertEqual(self.codes(self.hb(**active)), [])
        self.assertEqual(self.codes({"agents": {"defaults": {"heartbeat": {"every": "1h"}}}}), [])
        self.assertEqual(self.codes({}), [])
        self.assertEqual(self.codes({"agents": "x"}), [])

    def test_doctor_rules_with_exact_field_and_value(self):
        cases = [
            ({"start": "25:00"}, 'agents.defaults.heartbeat.activeHours.start="25:00" '
                                 '(invalid time (use "HH:MM" 24h format))'),
            ({"start": "8:00"}, 'activeHours.start="8:00" (invalid time (use "HH:MM" 24h format))'),
            ({"end": "24:30"}, 'activeHours.end="24:30" (invalid time (24:00 is the only allowed 24:xx value))'),
            ({"start": "24:00"}, 'activeHours.start="24:00" (invalid time (start cannot be 24:00))'),
            ({"start": "08:00\n"}, 'activeHours.start="08:00\\n"'),  # JS $ without the m flag: end of string only
            ({"start": "０８:00"}, 'activeHours.start="０８:00"'),  # JS \d is ASCII only
            ({"start": 800}, "activeHours.start=800 (expected a string)"),
            ({"from": "08:00"}, 'activeHours.from="08:00" (unknown key)'),
        ]
        for active, want in cases:
            with self.subTest(active=active):
                f = self.codes(self.hb(**active))
                self.assertEqual([(x["code"], x["cls"], x["phase"]) for x in f],
                                 [("config-heartbeat-hours", "hard", "precheck")])
                self.assertIn(want, f[0]["message"])
                self.assertIn("OpenClaw 2026.11.1 refuses", f[0]["message"])
                self.assertIn("openclaw/openclaw#186305", f[0]["message"])
                self.assertIn("then oc-upgrade retry", f[0]["message"])
        f = self.codes({"agents": {"defaults": {"heartbeat": {"activeHours": None}}}})
        self.assertIn("agents.defaults.heartbeat.activeHours=null (expected an object", f[0]["message"])
        f = self.codes({"agents": {"defaults": {"heartbeat": {"activeHours": "08:00-22:00"}}}})
        self.assertIn('agents.defaults.heartbeat.activeHours="08:00-22:00"', f[0]["message"])

    def test_env_templates_checked_as_openclaw_substitutes_them(self):
        """OpenClaw validates the config after its ${NAME} / ${NAME:-default} substitution (resolveConfigForRead), so
        a template that yields a valid time is no finding; an unset variable without a default stays as written."""
        def codes(cfg, env):
            return M.heartbeat_hours_findings(cfg, caps=CAPS_1111, runtime="2026.11.1", env=env)

        ok = [("${QUIET_END:-07:00}", {}), ("${QUIET_END:-07:00}", {"QUIET_END": ""}),  # empty: the default
              ("${QUIET_END}", {"QUIET_END": "06:30"}), ("${QUIET_END:-7am}", {"QUIET_END": "07:15"}),
              ("${QUIET_END:-}", {})]  # empty after substitution: no window bound
        for start, env in ok:
            with self.subTest(start=start, env=env):
                self.assertEqual(codes(self.hb(start=start, end="22:00"), env), [])
        bad = [("${QUIET_END}", {}), ("${QUIET_END:-7am}", {}), ("${QUIET_END}", {"QUIET_END": "25:00"}),
               ("$${QUIET_END}", {"QUIET_END": "07:00"}),  # escaped: the literal "${QUIET_END}"
               ("$QUIET_END", {"QUIET_END": "07:00"})]  # no ${...}: OpenClaw does not substitute it
        for start, env in bad:
            with self.subTest(start=start, env=env):
                f = codes(self.hb(start=start, end="22:00"), env)
                self.assertEqual([x["code"] for x in f], ["config-heartbeat-hours"])
                self.assertIn(f"agents.defaults.heartbeat.activeHours.start={json.dumps(start)}", f[0]["message"])
        f = codes(self.hb(start="${QUIET_END}"), {"QUIET_END": "25:00"})
        self.assertIn(", after OpenClaw's ${VAR} substitution)", f[0]["message"])
        self.assertNotIn("25:00", f[0]["message"])  # the value as written, not the variable's value
        # the config's own env.vars / env.<NAME> when the process has none (applyConfigEnvVars)
        for block in ({"vars": {"QUIET_END": "06:00"}}, {"QUIET_END": "06:00"}):
            with self.subTest(block=block):
                cfg = dict(self.hb(start="${QUIET_END}", end="22:00"), env=block)
                self.assertEqual(codes(cfg, {}), [])
                self.assertEqual(codes(cfg, {"QUIET_END": " "}), [])  # a blank process value does not win
                self.assertEqual(len(codes(cfg, {"QUIET_END": "25:00"})), 1)  # the process value wins

    def test_agent_roster_like_read_agent_roster_property(self):
        bad = {"heartbeat": {"activeHours": {"start": "7:30", "end": "22:00"}}}
        f = self.codes({"agents": {"list": [{"id": "main"}, dict(bad, id="ops")]}})
        self.assertIn('agents.list[1].heartbeat.activeHours.start="7:30"', f[0]["message"])
        f = self.codes({"agents": {"entries": {"ops": bad}}})
        self.assertIn('agents.entries.ops.heartbeat.activeHours.start="7:30"', f[0]["message"])
        # agents.entries, when present, is the roster: agents.list is not read (readAgentRosterProperty)
        self.assertEqual(self.codes({"agents": {"entries": {"ops": {"id": "ops"}}, "list": [bad]}}), [])
        self.assertEqual(self.codes({"agents": {"entries": [bad]}}), [])  # entries must be an object
        self.assertEqual(self.codes({"agents": {"list": {"ops": bad}}}), [])  # list must be an array
        # defaults and every agent in one finding
        f = self.codes({"agents": {"defaults": {"heartbeat": {"activeHours": {"end": "25:00"}}},
                                   "list": [dict(bad, id="a"), dict(bad, id="b")]}})
        self.assertEqual(len(f), 1)
        for path in ("agents.defaults.heartbeat.activeHours.end", "agents.list[0].heartbeat.activeHours.start",
                     "agents.list[1].heartbeat.activeHours.start"):
            self.assertIn(path, f[0]["message"])

    def test_advice(self):
        self.assertIn("config-heartbeat-hours", G.ADVICE)
        self.assertNotIn("config-heartbeat-hours", G.ACCEPTABLE)
        self.assertNotIn("--accept", G.advice_for(["config-heartbeat-hours"]))
        # N4 (11.3 rehearsal): during the HOLD the wrapper refuses openclaw config set and openclaw config get calls
        # the config invalid; only a hand edit of the file works
        adv = G.ADVICE["config-heartbeat-hours"]
        self.assertTrue(adv.startswith("edit /config/.openclaw/openclaw.json by hand "), adv)
        self.assertIn("the wrapper refuses openclaw config set", adv)
        self.assertTrue(adv.endswith("then oc-upgrade retry"), adv)
        f = self.codes({"agents": {"defaults": {"heartbeat": {"activeHours": {"start": "25:00"}}}}})
        self.assertIn("Fix, by hand in /config/.openclaw/openclaw.json (while the add-on holds, openclaw config set is "
                      "refused): set each to HH:MM", f[0]["message"])


class DoctorBlockedTests(unittest.TestCase):
    def test_blocked_is_its_own_code_with_the_findings(self):
        text = blocked_text(
            ("core/doctor/final-config-validation", "agents.defaults.heartbeat.activeHours.start",
             'invalid time (use "HH:MM" 24h format)', FIX_CONFIG),
            ("core/doctor/plugin-state-migration", "", "Required migration plugin-state-migration was deferred.",
             "  fix: Resolve the reported blocker, then rerun `openclaw doctor --fix` before restarting the Gateway."),
            before=["◇  Doctor warnings ──────╮", KEPT_WARNING, "├──────╯"])
        ev = G.evaluate_doctor(1, text)
        self.assertEqual((ev["code"], ev["cls"]), ("doctor-blocked", "hard"))
        self.assertEqual(ev["message"],
                         'doctor rc 1: doctor blocked, required repairs remain incomplete: '
                         'agents.defaults.heartbeat.activeHours.start: invalid time (use "HH:MM" 24h format); '
                         'core/doctor/plugin-state-migration: Required migration plugin-state-migration was deferred.')
        self.assertNotIn("fix:", ev["message"])
        self.assertIn("doctor-blocked", G.ADVICE)
        self.assertNotIn("doctor-blocked", G.ACCEPTABLE)
        self.assertIn("oc-upgrade retry", G.advice_for(["doctor-blocked"]))

    def test_blocked_wins_over_held_back_and_schema_markers(self):
        # before: a held-store warning or a "schema migration required" finding decided the code
        for line in ("Warning: Agent deletion journal reconstructed; 1 store held back.",
                     "[error] core/doctor/agent-database-migration - agent schema migration required for ops."):
            text = blocked_text(before=[line])
            self.assertEqual(G.evaluate_doctor(1, text)["code"], "doctor-blocked", line)
        # the specific refusals keep their codes (their own advice)
        text = blocked_text(("core/doctor/final-config-validation", "plugins.installs",
                             "Config contains retired pre-July-2026 settings: plugins.installs.", FIX_CONFIG))
        self.assertEqual(G.evaluate_doctor(1, text)["code"], "doctor-retired-format")

    def test_many_findings_are_capped_and_redacted(self):
        findings = [("core/doctor/final-config-validation", f"channels.x{i}.botToken",
                     "token 123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA is invalid", FIX_CONFIG) for i in range(7)]
        ev = G.evaluate_doctor(1, blocked_text(*findings))
        self.assertEqual(ev["code"], "doctor-blocked")
        self.assertIn("(+2 more in oc-upgrade log)", ev["message"])
        self.assertNotIn("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", ev["message"])
        # no parseable finding: the text around the marker
        ev = G.evaluate_doctor(1, BLOCKED_OUTRO + "\n")
        self.assertEqual(ev["code"], "doctor-blocked")
        self.assertIn("Doctor blocked; required repairs remain incomplete", ev["message"])

    def test_secret_named_path_keeps_doctor_message(self):
        # the path and doctor's message are redacted apart: "<…apiKey>: <message>" joined reads as key: value
        cases = [("plugins.entries.brave.config.webSearch.apiKey", 'SecretRef provider "vault" is not configured'),
                 ("channels.telegram.botToken", "Invalid input: expected string, received object"),
                 ("gateway.auth.token", "Too small: expected string to have >=16 characters"),
                 ("models.providers.glm.apiKey", "Invalid input: expected string, received number"),
                 # 2026.11.1 doctor-gateway-auth findings (security review)
                 ("gateway.auth.token", "Gateway token is a known redaction sentinel, not a usable secret."),
                 ("gateway.auth.token", "Gateway token is managed via SecretRef and is currently unavailable.")]
        for path, msg in cases:
            with self.subTest(path=path):
                ev = G.evaluate_doctor(1, blocked_text(("core/doctor/final-config-validation", path, msg,
                                                        FIX_CONFIG)))
                self.assertEqual(ev["code"], "doctor-blocked")
                self.assertTrue(ev["message"].endswith(f"remain incomplete: {path}: {msg}"), ev["message"])
                self.assertNotIn("***", ev["message"])
        # a secret in doctor's message itself is still hidden
        ev = G.evaluate_doctor(1, blocked_text(("core/doctor/final-config-validation", "models.providers.x.apiKey",
                                                "apiKey: sk-AAAAAAAAAAAAAAAAAAAA is not accepted", FIX_CONFIG)))
        self.assertNotIn("sk-AAAAAAAAAAAAAAAAAAAA", ev["message"])
        self.assertIn("models.providers.x.apiKey: apiKey: ***", ev["message"])

    def test_rc0_and_older_doctor_texts_unchanged(self):
        # only a failing doctor is classified by markers (2026.11.1 exits 1 when blocked)
        self.assertIsNone(G.evaluate_doctor(0, "Doctor complete.\n")["code"])
        # 2026.10.4/2026.10.10 print no "Doctor blocked": their texts keep their codes
        self.assertEqual(G.evaluate_doctor(1, "Invalid config:\n- agents.defaults.x: bad")["code"], "doctor-failed")
        self.assertEqual(G.evaluate_doctor(1, "2 agent database(s) held back")["code"], "doctor-held-back")


class Gate1111Tests(T.GateEnv):
    BAD = {"heartbeat": {"every": "30m", "activeHours": {"start": "25:00", "end": "08:00"}}}

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state)
        self.cfg = {"meta": {"lastTouchedVersion": "2026.10.4"}, "gateway": {"mode": "local"},
                    "agents": {"defaults": self.BAD, "list": [{"id": "main", "default": True}]}}
        self.write_cfg(self.cfg)
        (self.upg / "gate").mkdir(parents=True)
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.10.4", "mode": "bump"}))
        self.set_runtime("2026.11.1", 22, 27)
        self.hooks()

    def state_uv(self):
        return C.user_version(self.state / "state" / "openclaw.sqlite")

    def test_invalid_heartbeat_window_holds_in_precheck_on_1111(self):
        self.assertEqual(self.run_gate(), 20, self.out)
        j = self.journal()
        self.assertEqual((j["hold"]["codes"], j["phase"]), (["config-heartbeat-hours"], "precheck"))
        self.assertFalse(j.get("first_write_at"))
        self.assertEqual(self.state_uv(), 20, "nothing migrated")
        hold = (self.upg / "hold.txt").read_text()
        self.assertIn('agents.defaults.heartbeat.activeHours.start="25:00" (invalid time (use "HH:MM" 24h format))',
                      hold)
        self.assertIn("OpenClaw 2026.11.1 refuses", hold)
        self.assertNotIn("--accept config-heartbeat-hours", hold)
        self.assertEqual(json.loads((self.state / "openclaw.json").read_text()), self.cfg, "the gate never fixes it")
        # the dry run and oc-upgrade check name it too
        lines = []
        self.assertEqual(G.dry_run(emit=lines.append), 20)
        self.assertIn("config-heartbeat-hours", "\n".join(lines))
        # fixed by hand: the next run passes
        cfg = json.loads(json.dumps(self.cfg))
        cfg["agents"]["defaults"]["heartbeat"]["activeHours"]["start"] = "07:00"
        self.write_cfg(cfg)
        self.assertEqual(G.retry_cmd([], emit=lambda s: None), 0)
        self.assertEqual(self.run_gate(), 0, self.out)
        self.assertEqual(self.state_uv(), 22)

    def test_env_template_window_as_doctor_reads_it(self):
        # a ${VAR:-default} that yields a valid time: OpenClaw's final validation passes, so no HOLD
        cfg = json.loads(json.dumps(self.cfg))
        cfg["agents"]["defaults"]["heartbeat"]["activeHours"] = {"start": "${OC_TEST_HB_UNSET_7F3:-07:00}",
                                                                 "end": "22:00"}
        self.write_cfg(cfg)
        self.assertEqual(self.run_gate(), 0, self.out)
        self.assertNotIn("config-heartbeat-hours", self.out)
        self.assertEqual(self.state_uv(), 22)

    def test_env_template_without_value_holds(self):
        # unset and no default: OpenClaw keeps the placeholder and its validation fails ("Doctor blocked")
        cfg = json.loads(json.dumps(self.cfg))
        cfg["agents"]["defaults"]["heartbeat"]["activeHours"] = {"start": "${OC_TEST_HB_UNSET_7F3}", "end": "22:00"}
        self.write_cfg(cfg)
        self.assertEqual(self.run_gate(), 20, self.out)
        self.assertEqual(self.journal()["hold"]["codes"], ["config-heartbeat-hours"])
        self.assertIn('activeHours.start="${OC_TEST_HB_UNSET_7F3}" (invalid time (use "HH:MM" 24h format), after '
                      "OpenClaw's ${VAR} substitution)", (self.upg / "hold.txt").read_text())

    def test_no_hold_before_2026_11_1(self):
        # 2026.10.10 doctor removes the invalid window itself (unrestricted hours afterwards)
        self.set_runtime("2026.10.10", 22, 27)
        self.assertEqual(self.run_gate(), 0, self.out)
        self.assertNotIn("config-heartbeat-hours", self.out)

    def test_no_hold_on_the_1004_target(self):
        shutil.rmtree(self.state / "state")
        shutil.rmtree(self.state / "agents")
        T.make_1004_state(self.state, s=19, a=24, app="2026.9.9")
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.9.9", "mode": "from-7x"}))
        self.set_runtime("2026.10.4", 20, 24)
        self.write_cfg(dict(self.cfg, meta={"lastTouchedVersion": "2026.9.9"}))
        self.assertEqual(self.run_gate(), 0, self.out)
        self.assertNotIn("config-heartbeat-hours", self.out)

    def test_blocked_doctor_holds_with_its_findings(self):
        self.write_cfg(dict(self.cfg, agents={"list": [{"id": "main", "default": True}]}))
        blocked = blocked_text(("core/doctor/final-config-validation", "channels.telegram.streaming",
                                "Invalid option: expected one of off|partial|block", FIX_CONFIG),
                               before=["Warning: 1 store held back."]).splitlines()
        self.doctor_script(box=False, rc=1, state_uv=22, agent_uv=27, app_version="2026.11.1", print=blocked)
        self.assertEqual(self.run_gate(), 20, self.out)
        j = self.journal()
        self.assertEqual((j["hold"]["code"], j["phase"]), ("doctor-blocked", "doctor1"))
        hold = (self.upg / "hold.txt").read_text()
        self.assertIn("doctor blocked, required repairs remain incomplete: channels.telegram.streaming: Invalid "
                      "option: expected one of off|partial|block", hold)
        self.assertIn(G.ADVICE["doctor-blocked"], hold)


class PluginConfigOffTests(unittest.TestCase):
    """plugin_config_off: OpenClaw's resolvePluginActivationStateShared for an npm (global) plugin from openclaw.json
    (config-activation-shared.ts, the same order in 2026.10.4 and 2026.11.1)."""

    def off(self, plugins=None, channels=None, pid="acpx", channel_ids=()):
        cfg = {}
        if plugins is not None:
            cfg["plugins"] = plugins
        if channels is not None:
            cfg["channels"] = channels
        return G.plugin_config_off(cfg, pid, channel_ids)

    def test_rules_in_openclaws_order(self):
        on = {"entries": {"acpx": {"enabled": True}}}
        self.assertIsNone(self.off())
        self.assertIsNone(self.off(on))
        self.assertEqual(self.off(dict(on, enabled=False)), "plugins disabled")
        self.assertEqual(self.off(dict(on, deny=["ACPX "])), "blocked by denylist")
        self.assertEqual(self.off({"entries": {"acpx": {"enabled": False}}}), "disabled in config")
        # a non-empty allowlist without it wins over entries.<id>.enabled true; an empty one allows everything
        self.assertEqual(self.off(dict(on, allow=["brave", "codex"])), "not in allowlist")
        self.assertIsNone(self.off(dict(on, allow=[])))
        self.assertIsNone(self.off({"allow": ["Acpx"]}))
        # a selected slot passes the allowlist (unset memory slot: memory-core)
        self.assertIsNone(self.off({"allow": ["brave"], "slots": {"contextEngine": " acpx "}}))
        self.assertIsNone(self.off({"allow": ["brave"], "slots": {"memory": "acpx"}}))
        self.assertEqual(self.off({"allow": ["brave"], "slots": {"memory": "none"}}), "not in allowlist")
        self.assertIsNone(self.off({"allow": ["brave"]}, pid="memory-core"))
        # its channels (manifest channels, else its id): all disabled -> disabled; one enabled or unset -> not
        self.assertEqual(self.off(on, {"matrix": {"enabled": False}}, pid="matrix"), "channel disabled in config")
        self.assertEqual(self.off(on, {"a": {"enabled": False}, "b": {"enabled": False}}, pid="x",
                                  channel_ids=["a", "b"]), "channel disabled in config")
        self.assertIsNone(self.off(on, {"a": {"enabled": False}, "b": {}}, pid="x", channel_ids=["a", "b"]))
        self.assertIsNone(self.off(on, {"a": {"enabled": False}, "b": {"enabled": True}}, pid="x",
                                   channel_ids=["a", "b"]))


class PluginStatus1111Tests(T.GateEnv):
    """oc-upgrade status says to delete the plugin marker only for plugins plugins-sync updates: OpenClaw's own verdict
    (plugins.enabled, plugins.deny, plugins.allow), not only plugins.entries.<id>.enabled."""

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state)
        self.set_runtime("2026.11.1", 22, 27)
        idx = {"index": {"installRecords": {
            "acpx": {"source": "npm", "spec": "@openclaw/acpx@2026.10.4", "resolvedVersion": "2026.10.4"},
            "codex": {"source": "npm", "spec": "@openclaw/codex@2026.11.1", "resolvedVersion": "2026.11.1"}}}}
        con = sqlite3.connect(str(self.state / "state" / "openclaw.sqlite"))
        con.execute("INSERT INTO config_machine_state VALUES ('plugins.installedIndex', ?, 0)", (json.dumps(idx),))
        con.commit()
        con.close()
        self.marker = G.plugin_cohort_marker(self.state, "2026.11.1")
        self.marker.write_text("2026.11.1\n")

    def status_line(self, plugins):
        self.write_cfg({"meta": {"lastTouchedVersion": "2026.11.1"}, "gateway": {"mode": "local"},
                        "plugins": plugins})
        return next(x for x in G.status_lines() if x.startswith("Official plugins:"))

    def test_plugins_openclaw_disables_get_no_marker_advice(self):
        for plugins in ({"allow": ["brave", "codex"]}, {"deny": ["acpx"]}, {"enabled": False},
                        {"allow": ["brave", "codex"], "entries": {"acpx": {"enabled": True}}}):
            with self.subTest(plugins=plugins):
                line = self.status_line(plugins)
                self.assertIn("@openclaw/acpx 2026.10.4 (disabled)", line)
                self.assertNotIn(".plugin_cohort_", line)
                self.assertNotIn("not at OpenClaw", line)
                # plugins-sync agrees: a list without the disabled acpx does not keep the marker away
                installs = G.official_plugin_installs(self.state, G._read_cfg_lenient())
                listed = T.plugins_list_output([T.listed_plugin("codex", "@openclaw/codex", "2026.11.1")])
                self.assertEqual(G.unlisted_official_installs(listed, installs), [])
        # enabled by OpenClaw's rules (allowlisted, or no allowlist): the advice stays
        for plugins in ({"allow": ["acpx", "codex"]}, {}):
            with self.subTest(plugins=plugins):
                line = self.status_line(plugins)
                self.assertIn(f"not at OpenClaw 2026.11.1: @openclaw/acpx (enabled or changed after the add-on's "
                              f"update step for 2026.11.1; to update: delete {self.marker}", line)


    def test_status_during_a_hold_does_not_promise_the_next_start(self):
        """Rehearsal finding: during a HOLD the status said the plugins are retried "at the next start", but
        plugins-sync skips while OpenClaw is held; it now says when they are updated."""
        self.marker.unlink()
        line = self.status_line({})
        self.assertIn("not yet at OpenClaw 2026.11.1: @openclaw/acpx (the add-on retries at the next start: "
                      "oc-upgrade plugins-sync)", line)
        (self.upg / "hold.txt").write_text("HOLD\n")
        line = self.status_line({})
        self.assertIn("not yet at OpenClaw 2026.11.1: @openclaw/acpx (not while OpenClaw is held: the add-on updates "
                      "them at the first start after the HOLD is cleared, after the migration gate, whose doctor passes "
                      "update them too: oc-upgrade plugins-sync)", line)
        self.assertNotIn("next start", line)

    def test_status_during_a_hold_with_the_marker_waits_for_the_hold(self):
        """Recheck finding: a plugin enabled after the update step (marker present) during a HOLD: deleting the
        marker and restarting, or `openclaw plugins update`, works only once the HOLD is cleared (plugins-sync skips
        and the wrapper refuses `plugins` while OpenClaw is held)."""
        (self.upg / "hold.txt").write_text("HOLD\n")
        line = self.status_line({})
        self.assertIn(f"not at OpenClaw 2026.11.1: @openclaw/acpx (enabled or changed after the add-on's update step "
                      f"for 2026.11.1; not while OpenClaw is held: once the HOLD is cleared, delete {self.marker} and "
                      "restart the add-on, or by hand: openclaw plugins update <package>@2026.11.1)", line)
        self.assertNotIn("to update:", line)


class PluginSpace1111Tests(T.GateEnv):
    """Rehearsal A3: OpenClaw 2026.10.10+ doctor brings the enabled official plugins to its release (a new npm
    generation beside the old one, plus the npm cache, in /config) and copies their files into os.tmpdir()
    (openclaw-plugin-captures-*, 1.1-1.4 GiB per pass in the 2026.11.1 rehearsal). The precheck's space check counts
    the installed size of the enabled ones twice on /config and once in the temporary directory; disabled plugins
    and 2026.10.4 count nothing."""

    def setUp(self):
        super().setUp()
        T.make_1004_state(self.state)
        self.write_cfg({"meta": {"lastTouchedVersion": "2026.10.4"}, "gateway": {"mode": "local"},
                        "plugins": {"entries": {"acpx": {"enabled": False}}}})
        (self.upg / "gate").mkdir(parents=True, exist_ok=True)
        (self.upg / "gate" / "migrated.json").write_text(json.dumps({"runtime": "2026.10.4", "mode": "bump"}))
        self.set_runtime("2026.11.1", 22, 27)
        self.hooks(skip_space_check=False)
        projects = self.state / "npm" / "projects"
        recs = {}
        self.sizes = {}
        for pid, blob in (("codex", 300_000), ("acpx", 500_000)):
            proj = projects / f"openclaw-{pid}-0123456789__openclaw-generation__g-0123456789abcdef"
            ip = proj / "node_modules" / "@openclaw" / pid
            ip.mkdir(parents=True)
            (ip / "package.json").write_text(json.dumps({"name": f"@openclaw/{pid}", "version": "2026.10.4"}))
            dep = proj / "node_modules" / "dep"
            dep.mkdir()
            (dep / "native.node").write_bytes(b"\0" * blob)
            (proj / "package-lock.json").write_text("{}")
            (dep / "link").symlink_to(self.root)  # never followed
            self.sizes[pid] = sum(f.stat().st_size for f in proj.rglob("*") if f.is_file() and not f.is_symlink())
            recs[pid] = {"source": "npm", "spec": f"@openclaw/{pid}@2026.10.4", "installPath": str(ip)}
        con = sqlite3.connect(str(self.state / "state" / "openclaw.sqlite"))
        con.execute("INSERT INTO config_machine_state VALUES ('plugins.installedIndex', ?, 0)",
                    (json.dumps({"index": {"installRecords": recs}}),))
        con.commit()
        con.close()

    def needs(self, rt):
        self.set_runtime(rt, 22, 27)
        seen = []

        def space(needs, **_kw):
            seen.append(needs)
            return [], "mocked"
        fixed = {"sqlite_total": 10 * C.MIB, "transcripts_total": 0, "max_db": 5 * C.MIB, "largest_agent": 0,
                 "s_mib": 10}

        def measure(gate):
            gate.sizes = dict(fixed)
            return gate.sizes
        with unittest.mock.patch.object(G, "space_check", side_effect=space), \
                unittest.mock.patch.object(G.Gate, "measure", measure), \
                unittest.mock.patch.object(G.Gate, "skill_workshop_precheck", lambda g: 0), \
                unittest.mock.patch.dict(os.environ, {"TMPDIR": str(self.tmp)}):
            self.quiet(G.dry_run, emit=lambda _s: None)
        self.assertEqual(len(seen), 1, self.out)
        return {label: (str(path), need, code) for label, path, need, code in seen[0]}

    def test_enabled_official_plugins_count_on_config_and_in_tmp(self):
        base = 2 * 10 * C.MIB + 2 * C.GIB
        n = self.needs("2026.11.1")
        codex = self.sizes["codex"]
        self.assertGreater(codex, 300_000)
        self.assertEqual(n["/config"][1:], (base + 2 * codex, "low-disk-config"))  # acpx is disabled
        self.assertEqual(n["sqlite-tmp"][1:], (5 * C.MIB + C.GIB, "low-disk-tmp"))
        self.assertEqual(n["plugin-tmp"], (str(self.tmp), codex, "low-disk-tmp"))
        # 2026.10.4 (runtime_caps doctor_plugin_space off): nothing added, so no plugin-tmp need either
        g = G.Gate(emit=lambda _s: None)
        g.cfg = {}
        for rt, want in (("2026.10.4", 0), ("2026.10.10", self.sizes["codex"] + self.sizes["acpx"])):
            g.pkg = {"version": rt}
            self.assertEqual(g.plugin_space_bytes(), want, rt)

    def test_helpers(self):
        installs = G.official_plugin_installs(self.state, {}, with_path=True)
        self.assertEqual([(x["id"], x["install_path"].name) for x in installs], [("acpx", "acpx"), ("codex", "codex")])
        self.assertNotIn("install_path", G.official_plugin_installs(self.state, {})[0])
        self.assertEqual(G.plugin_install_bytes(self.state, installs), self.sizes["codex"] + self.sizes["acpx"])
        self.assertEqual(G.plugin_install_bytes(self.state, [{"install_path": None}]), 0)
        self.assertEqual(G.node_tmpdir({"TMPDIR": "/var/tmp/x/"}), "/var/tmp/x")
        self.assertEqual(G.node_tmpdir({"TMP": "/t"}), "/t")
        self.assertEqual(G.node_tmpdir({}), "/tmp")


class Docs1111Tests(unittest.TestCase):
    """The texts say what the image bundles (Dockerfile ARG OPENCLAW_VERSION), not the 2026.10.10 stand-in."""

    REPO = ADDON.parent

    def dockerfile_arg(self, name):
        for line in (ADDON / "Dockerfile").read_text().splitlines():
            if line.startswith(f"ARG {name}="):
                return line.split("=", 1)[1]
        self.fail(f"Dockerfile has no ARG {name}")

    def test_pins_and_texts_name_the_bundled_version(self):
        version = self.dockerfile_arg("OPENCLAW_VERSION")
        self.assertEqual(version, "2026.12.27")
        # after openclaw@2026.12.27 (npm, 2027-01-01T15:34:50.140Z), the last package the image resolves with this cutoff
        # (its newest exact dependency @openclaw/ai@2026.12.27: 2027-01-01T15:18:50.968Z; the lockstep plugins:
        # 15:01-15:06Z), and close to it, so later releases of the tree's packages are not resolved
        self.assertGreater(self.dockerfile_arg("NPM_BEFORE"), "2027-01-01T15:34:50.140Z")
        self.assertLess(self.dockerfile_arg("NPM_BEFORE"), "2027-01-01T15:50:00Z")
        # the NPM_BEFORE comment names the publish time of the pinned version, not an older pin's
        docker = (ADDON / "Dockerfile").read_text()
        self.assertIn(f"(openclaw@{version},\n#                         2027-01-01T15:34:50.140Z", docker)
        for older in ("2026-11-10T18:00:00Z", "2026-11-24T10:14:12.508Z", "2026-11-24T10:15:00Z",
                      "2026-11-25T05:07:34.288Z", "2026-11-25T05:08:00Z", "2026-12-03T20:11:23.078Z",
                      "2026-12-03T20:12:00Z", "2026-12-10T21:08:26.791Z", "2026-12-10T21:09:00Z",
                      "2026-12-14T09:53:31.012Z", "2026-12-14T09:54:00Z",
                      "2026-12-19T08:02:59.021Z",  # 2026.12.16's @openclaw/ai (its rollback entry keeps only HH:MM:SSZ)
                      "2026-12-21T10:21:41.124Z",  # and 2026.12.17's
                      "2026-12-22T16:30:33.487Z",  # and 2026.12.18's
                      "2026-12-23T23:15:43.570Z",  # and 2026.12.19's
                      "2026-12-25T12:42:06.245Z",  # and 2026.12.21's
                      "2026-12-27T13:34:06.188Z",  # and 2026.12.22's
                      "2026-12-30T03:30:37.985Z",  # and 2026.12.24's
                      "2026-12-31T12:14:19.764Z"):  # and 2026.12.25's
            self.assertNotIn(older, docker)
        docs = (self.REPO / "DOCS.md").read_text(encoding="utf-8")
        self.assertIn(f"This fork now ships **OpenClaw `{version}`**", docs)
        log = (ADDON / "CHANGELOG.md").read_text(encoding="utf-8")
        top = log.split("\n## [", 1)[1].split("\n## [", 1)[0]  # the newest section (the release that ships it)
        self.assertIn(f"**The image now bundles OpenClaw `{version}`**", top)
        for rel, body in (("DOCS.md", docs), ("CHANGELOG.md, newest section", top),
                          ("SECURITY.md", (self.REPO / "SECURITY.md").read_text(encoding="utf-8")),
                          ("Dockerfile", (ADDON / "Dockerfile").read_text())):
            for stale in ("still ships OpenClaw", "2026.11.1 candidate", "not on npm yet", "preparation for OpenClaw",
                          "Next OpenClaw line (in preparation)"):
                with self.subTest(file=rel, phrase=stale):
                    self.assertNotIn(stale, body)


if __name__ == "__main__":
    unittest.main()
