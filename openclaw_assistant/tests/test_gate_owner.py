"""Command owner WARN after the migration (report only).

OpenClaw's doctor only notes "No channel command owner is configured" when commands.ownerAllowFrom has no
non-wildcard entry (doctor-command-owner.ts, 2026.11.13 to 2026.12.7); a chat allowlist does not grant owner
authority. The gate repeats it as a WARN in its postconditions and, when the enabled channels allow exactly one
sender, names the config command. Synthetic configs only.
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

import oc_gate as G  # noqa: E402


class CommandOwnerTests(unittest.TestCase):
    def test_configured_owner_needs_no_warn(self):
        cfg = {"commands": {"ownerAllowFrom": ["telegram:1001"]},
               "channels": {"telegram": {"allowFrom": ["1001"]}}}
        self.assertEqual(G.command_owners(cfg), ["telegram:1001"])
        self.assertIsNone(G.command_owner_text(cfg))

    def test_wildcards_do_not_count_as_owner(self):
        for raw in (["*"], ["telegram:*"], [], [""], None, "telegram:1001"):
            with self.subTest(raw=raw):
                cfg = {"commands": {"ownerAllowFrom": raw}}
                self.assertEqual(G.command_owners(cfg), [])
                self.assertIn("no channel command owner", G.command_owner_text(cfg))

    def test_single_chat_sender_is_suggested(self):
        cfg = {"channels": {"telegram": {"dmPolicy": "allowlist", "allowFrom": ["1001"]}}}
        text = G.command_owner_text(cfg)
        self.assertIn("allowlist does not grant owner authority", text)
        self.assertIn("openclaw config set commands.ownerAllowFrom '" + json.dumps(["telegram:1001"]) + "'", text)

    def test_prefixed_and_account_entries(self):
        cfg = {"channels": {"telegram": {"allowFrom": ["telegram:1001"],
                                         "accounts": {"default": {"allowFrom": ["1001"]}}}}}
        self.assertEqual(G.single_chat_sender(cfg), "telegram:1001")

    def test_several_senders_get_the_generic_hint(self):
        cfg = {"channels": {"telegram": {"allowFrom": ["1001", "1002"]}}}
        self.assertIsNone(G.single_chat_sender(cfg))
        text = G.command_owner_text(cfg)
        self.assertIn('<channel>:<sender id>', text)
        self.assertNotIn("1001", text)

    def test_disabled_channels_and_wildcards_are_ignored(self):
        cfg = {"channels": {"telegram": {"allowFrom": ["*", "1001"]},
                            "discord": {"enabled": False, "allowFrom": ["42"]}}}
        self.assertEqual(G.single_chat_sender(cfg), "telegram:1001")
        self.assertIsNone(G.single_chat_sender({"channels": {"telegram": {"allowFrom": ["*"]}}}))
        self.assertIsNone(G.single_chat_sender({}))

    def test_only_from_the_version_with_the_doctor_note(self):
        cfg = {"channels": {"telegram": {"allowFrom": ["1001"]}}}
        for rt, warns in (("2026.10.4", False), ("2026.11.4", False), ("2026.11.13", True), ("2026.12.7", True),
                          ("garbage", False)):
            with self.subTest(runtime=rt):
                self.assertEqual(G.command_owner_text(cfg, rt) is not None, warns)

    def test_the_gate_runs_it_in_the_postconditions(self):
        src = (ADDON / "oc_gate.py").read_text()
        body = src.split("    def phase_postconditions(self):", 1)[1].split("\n    def ", 1)[0]
        self.assertIn('command_owner_text(cfg, self.pkg["version"])', body)
        self.assertIn('self.warn(f"7/8 {owner_text}")', body)


if __name__ == "__main__":
    unittest.main()
