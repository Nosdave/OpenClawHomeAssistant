"""OpenClaw 2026.12.16 (0.5.99-full6 bundles 2026.12.16; schemas 42/48: agent 47 -> 48).

2026.12.15 was skipped. Agent schema 48 adds the trajectory archive tables and the optional references index; the
state schema stays 42. A store migrated to 48 keeps its minimum reader (45), so 2026.12.14 still opens it. The cron
and owner behaviour the gate models is unchanged from 2026.12.10/2026.12.14 (same runtime caps; no .convergence copies).

New in full6: `oc-upgrade status` names OpenClaw's own config backups (openclaw.json.bak to .bak.4, .last-good) that
still hold a literal value where the live config holds a SecretRef or an ${ENV} template
(openclaw/openclaw#217380: 2026.12.16 no longer writes such a backup during `openclaw secrets apply`, but older
copies stay). Read-only. Synthetic files only.
"""

import json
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

RT = "2026.12.16"
BUILD_1216 = "2026.12.16-release-012a4574c4f1-2026-12-19T04-27-25.000Z"  # dist/build-info.json buildId
FAKE = "sk-synthetic-not-a-key-0000"


class Caps1216Tests(unittest.TestCase):
    def test_same_caps_as_2026_12_14(self):
        self.assertEqual(C.runtime_caps(RT), C.runtime_caps("2026.12.14"))
        self.assertTrue(C.runtime_caps(RT)["cron_unbound_chat_account"])
        self.assertFalse(C.runtime_caps(RT)["cron_refusal"])

    def test_owner_warn_applies(self):
        self.assertIsNotNone(G.command_owner_text({}, RT))
        self.assertIsNone(G.command_owner_text({"commands": {"ownerAllowFrom": ["telegram:1"]}}, RT))

    def test_startup_generation_names_of_the_build(self):
        for name in ("openclaw.sqlite.pre-2026.12.16", f"openclaw-agent.sqlite.pre-{BUILD_1216}.convergence"):
            with self.subTest(name=name):
                self.assertIsNotNone(G.STARTUP_GENERATION_RE.fullmatch(name))


class AgentSchema48ClassifyTests(unittest.TestCase):
    """A full5 state (42/47) under the 2026.12.16 targets (42/48): the agent stores need the gate (mode bump)."""

    def test_agent_47_below_48_is_a_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=47, app="2026.12.14", agents=("main", "haus"))
            cls = G.classify(st, {}, 42, 48, RT)
            self.assertEqual(cls["schema_verdict"], "gate", cls)
            self.assertTrue(all("agent schema 47 < 48" in g for g in cls["gate"]), cls["gate"])
            self.assertEqual(G.infer_mode(cls, {}), "bump")

    def test_already_48_is_ok_and_49_is_newer(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            T.make_1004_state(st, s=42, a=48, app="2026.12.16")
            self.assertEqual(G.classify(st, {}, 42, 48, RT)["schema_verdict"], "ok")
            self.assertEqual(G.classify(st, {}, 42, 47, "2026.12.14")["schema_verdict"], "newer")


class ConfigBackupSecretCopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name)
        self.cfg = self.state / "openclaw.json"
        self.gp = {"CONFIG_PATH": self.cfg, "STATE": self.state}
        self.live = {
            "models": {"providers": {
                "google": {"apiKey": {"source": "env", "provider": "default", "id": "GEMINI_API_KEY"}},
                "glm": {"apiKey": "${GLM_API_KEY}", "baseUrl": "http://127.0.0.1:18111/v1"}}},
            "channels": {"telegram": {"botToken": {"source": "file", "provider": "vault", "id": "/telegram"}}},
            "gateway": {"auth": {"mode": "token"}},
        }
        self.cfg.write_text(json.dumps(self.live))

    def tearDown(self):
        self.tmp.cleanup()

    def bak(self, suffix, obj):
        p = self.state / ("openclaw.json" + suffix)
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj))
        return p

    def test_backup_with_literal_where_live_has_refs(self):
        old = json.loads(json.dumps(self.live))
        old["models"]["providers"]["google"]["apiKey"] = FAKE
        old["channels"]["telegram"]["botToken"] = "123:fake"
        p = self.bak(".bak.2", old)
        found = G.config_backup_secret_copies(self.gp)
        self.assertEqual(found, [(p, 2, None)])
        lines = G._status_config_backups(self.gp)
        self.assertEqual(len(lines), 1)
        self.assertIn("openclaw.json.bak.2 (2 values)", lines[0])
        self.assertNotIn(FAKE, "\n".join(lines))  # never the value itself

    def test_backup_with_the_same_refs_or_without_the_key_is_clean(self):
        self.bak(".bak", self.live)
        self.bak(".last-good", {"gateway": {"auth": {"mode": "token"}}})
        self.assertEqual(G.config_backup_secret_copies(self.gp), [])
        self.assertEqual(G._status_config_backups(self.gp), [])

    def test_env_template_kept_in_backup_is_clean_literal_is_not(self):
        old = json.loads(json.dumps(self.live))
        self.bak(".bak.1", old)
        old["models"]["providers"]["glm"]["apiKey"] = FAKE
        p = self.bak(".bak.4", old)
        self.assertEqual(G.config_backup_secret_copies(self.gp), [(p, 1, None)])

    def test_unreadable_backup_is_named_not_parsed(self):
        p = self.bak(".bak", "{not json")
        found = G.config_backup_secret_copies(self.gp)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], p)
        self.assertIsNotNone(found[0][2])
        self.assertIn("check it yourself", G._status_config_backups(self.gp)[0])

    def test_live_config_without_refs_checks_nothing(self):
        self.cfg.write_text(json.dumps({"models": {"providers": {"glm": {"apiKey": FAKE}}}}))
        self.bak(".bak", {"models": {"providers": {"glm": {"apiKey": FAKE}}}})
        self.assertEqual(G.config_backup_secret_copies(self.gp), [])

    def test_unreadable_live_config_checks_nothing(self):
        self.cfg.write_text("{broken")
        self.bak(".bak", {"x": 1})
        self.assertEqual(G.config_backup_secret_copies(self.gp), [])

    def test_other_suffixes_and_symlinks_are_ignored(self):
        old = json.loads(json.dumps(self.live))
        old["models"]["providers"]["google"]["apiKey"] = FAKE
        self.bak(".bak.5", old)
        self.bak(".pre-2026.12.14", old)
        target = self.bak(".copy", old)
        (self.state / "openclaw.json.bak").symlink_to(target)
        self.assertEqual(G.config_backup_secret_copies(self.gp), [])


if __name__ == "__main__":
    unittest.main()
