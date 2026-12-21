"""Unit tests for oc_secret_ref (gateway token for the landing page; synthetic values only)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parent.parent
if str(ADDON) not in sys.path:
    sys.path.insert(0, str(ADDON))

import oc_secret_ref as R  # noqa: E402

TOK = "synthetic-gw-token-0123456789"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / ".openclaw"
        self.dir.mkdir()
        self.cfg = self.dir / "openclaw.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, token=None, extra=None, omit=False):
        cfg = {"gateway": {"mode": "local", "auth": {"mode": "token"}}}
        if not omit:
            cfg["gateway"]["auth"]["token"] = token
        cfg.update(extra or {})
        self.cfg.write_text(json.dumps(cfg))

    def resolve(self, environ=None):
        return R.resolve_gateway_token(str(self.cfg), environ or {})


class TestResolve(Base):
    def test_literal(self):
        self.write(TOK)
        self.assertEqual(self.resolve(), (TOK, ""))

    def test_shorthand_braces_from_process_env(self):
        self.write("${OC_GW_TOKEN}")
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))

    def test_shorthand_dollar(self):
        self.write("$OC_GW_TOKEN")
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))

    def test_secretref_env_default_provider(self):
        self.write({"source": "env", "provider": "default", "id": "OC_GW_TOKEN"})
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))

    def test_state_dotenv(self):
        self.write("${OC_GW_TOKEN}")
        (self.dir / ".env").write_text("# comment\nexport OTHER=x\nOC_GW_TOKEN=\"%s\"\n" % TOK)
        self.assertEqual(self.resolve(), (TOK, ""))

    def test_process_env_wins_over_dotenv(self):
        self.write("${OC_GW_TOKEN}")
        (self.dir / ".env").write_text("OC_GW_TOKEN=from-dotenv\n")
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))

    def test_state_dir_override(self):
        other = Path(self.tmp.name) / "state"
        other.mkdir()
        (other / ".env").write_text("OC_GW_TOKEN=%s\n" % TOK)
        self.write("${OC_GW_TOKEN}")
        self.assertEqual(self.resolve({"OPENCLAW_STATE_DIR": str(other)}), (TOK, ""))

    def test_config_env_vars_last(self):
        self.write("${OC_GW_TOKEN}", {"env": {"vars": {"OC_GW_TOKEN": TOK}}})
        self.assertEqual(self.resolve(), (TOK, ""))

    def test_config_env_direct_entry(self):
        # Codex P2: OpenClaw also reads direct env.<NAME> string entries; they win over env.vars.
        self.write("${OC_GW_TOKEN}", {"env": {"OC_GW_TOKEN": TOK, "vars": {"OC_GW_TOKEN": "other"}}})
        self.assertEqual(self.resolve(), (TOK, ""))
        self.write({"source": "env", "provider": "default", "id": "OC_GW_TOKEN"}, {"env": {"OC_GW_TOKEN": TOK}})
        self.assertEqual(self.resolve(), (TOK, ""))
        # process environment still wins; shellEnv/vars are not variables
        self.assertEqual(self.resolve({"OC_GW_TOKEN": "fromenv"})[0], "fromenv")

    def test_missing_var(self):
        self.write({"source": "env", "provider": "default", "id": "OC_GW_TOKEN"})
        tok, why = self.resolve()
        self.assertEqual(tok, "")
        self.assertIn("OC_GW_TOKEN", why)

    def test_empty_var_is_missing(self):
        self.write("${OC_GW_TOKEN}")
        self.assertEqual(self.resolve({"OC_GW_TOKEN": ""})[0], "")

    def test_non_env_sources(self):
        for src, ident in (("file", "/gateway/token"), ("exec", "vault/gw#token"), ("store", "OC_GW")):
            self.write({"source": src, "provider": "p", "id": ident})
            tok, why = self.resolve({"OC_GW": TOK})
            self.assertEqual(tok, "")
            self.assertIn(src, why)

    def test_malformed(self):
        cases = [
            {"source": "env", "provider": "default", "id": "lower_case"},
            {"source": "env", "provider": "Bad Provider", "id": "OC_GW_TOKEN"},
            {"source": "nope", "provider": "default", "id": "OC_GW_TOKEN"},
            ["not", "a", "token"],
            12345,
        ]
        for value in cases:
            self.write(value)
            tok, why = self.resolve({"OC_GW_TOKEN": TOK})
            self.assertEqual(tok, "", value)
            self.assertTrue(why)
            self.assertNotIn(TOK, why)

    def test_reference_lookalikes_are_literal_and_shorthand_is_trimmed(self):
        # OpenClaw (parseEnvTemplateSecretRef) treats a string that is not exactly ${VAR} / $VAR as a literal
        for value in ("${lower}", "$1abc", "${OC_GW_TOKEN", "pre${OC_GW_TOKEN}"):
            self.write(value)
            self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (value, ""), value)
        self.write("  ${OC_GW_TOKEN}\n")
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))

    def test_unconfigured_named_provider(self):
        self.write({"source": "env", "provider": "team", "id": "OC_GW_TOKEN"})
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK})[0], "")

    def test_named_env_provider_and_allowlist(self):
        secrets = {"secrets": {"providers": {"team": {"source": "env", "allowlist": ["OC_GW_TOKEN"]},
                                             "strict": {"source": "env", "allowlist": []},
                                             "vault": {"source": "exec", "command": "/bin/false"}}}}
        self.write({"source": "env", "provider": "team", "id": "OC_GW_TOKEN"}, secrets)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))
        self.write({"source": "env", "provider": "strict", "id": "OC_GW_TOKEN"}, secrets)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK})[0], "")
        self.write({"source": "env", "provider": "vault", "id": "OC_GW_TOKEN"}, secrets)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK})[0], "")

    def test_builtin_default_env_provider_on_alias_collision(self):
        # Codex P2: OpenClaw's isBuiltInDefaultSecretProviderRef: a file/exec provider named "default"
        # does not stop an env ref to the default alias from using the built-in env provider.
        extra = {"secrets": {"providers": {"default": {"source": "file", "path": "/x"}}}}
        self.write("${OC_GW_TOKEN}", extra)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))
        self.write({"source": "env", "provider": "default", "id": "OC_GW_TOKEN"}, extra)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK}), (TOK, ""))
        # a non-default alias of another source is still refused
        extra2 = {"secrets": {"providers": {"vault": {"source": "exec", "command": "x"}}}}
        self.write({"source": "env", "provider": "vault", "id": "OC_GW_TOKEN"}, extra2)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK})[0], "")

    def test_default_alias_for_shorthand(self):
        secrets = {"secrets": {"defaults": {"env": "team"},
                               "providers": {"team": {"source": "env", "allowlist": ["OTHER"]}}}}
        self.write("${OC_GW_TOKEN}", secrets)
        self.assertEqual(self.resolve({"OC_GW_TOKEN": TOK})[0], "")

    def test_unset_falls_back_to_env(self):
        self.write(omit=True)
        self.assertEqual(self.resolve({"OPENCLAW_GATEWAY_TOKEN": TOK}), (TOK, ""))
        self.assertEqual(self.resolve(), ("", "unset"))

    def test_unset_fallback_uses_loaded_sources(self):
        # Codex P2: OPENCLAW_GATEWAY_TOKEN only in the state .env or the config env block.
        (self.dir / ".env").write_text("OPENCLAW_GATEWAY_TOKEN=" + TOK + "\n")
        self.write(omit=True)
        self.assertEqual(self.resolve(), (TOK, ""))
        (self.dir / ".env").unlink()
        self.write(omit=True, extra={"env": {"vars": {"OPENCLAW_GATEWAY_TOKEN": TOK}}})
        self.assertEqual(self.resolve(), (TOK, ""))

    def test_unreadable_config(self):
        self.assertEqual(R.resolve_gateway_token(str(self.dir / "missing.json"), {}), ("", "config not readable"))
        self.cfg.write_text("{not json")
        self.assertEqual(self.resolve(), ("", "config not readable"))


class TestDotenv(unittest.TestCase):
    def test_parse(self):
        d = R.parse_dotenv("A=1\n export B='two words'\nC=\"x\\ny\"\nD=val # note\nE=\n#F=no\nbad line\nA=ignored\n")
        # npm dotenv semantics: a key given twice takes the last value
        self.assertEqual(d, {"A": "ignored", "B": "two words", "C": "x\ny", "D": "val", "E": ""})

    def test_quoted_value_with_inline_comment(self):
        # Codex P2: dotenv strips the comment before the quotes ("abc123" # gateway token -> abc123)
        d = R.parse_dotenv('OC_GW_TOKEN="abc123" # gateway token\nS=\'s v\' # c\nU=plain#nospace\nK: colon\n')
        self.assertEqual(d, {"OC_GW_TOKEN": "abc123", "S": "s v", "U": "plain", "K": "colon"})


class TestCli(Base):
    def run_cli(self, cmd, env):
        e = {"PATH": os.environ.get("PATH", ""), "OPENCLAW_CONFIG_PATH": str(self.cfg)}
        e.update(env)
        return subprocess.run([sys.executable, str(ADDON / "oc_secret_ref.py"), cmd], env=e,
                              capture_output=True, text=True)

    def test_landing_token_resolved(self):
        self.write("${OC_GW_TOKEN}")
        p = self.run_cli("landing-token", {"OC_GW_TOKEN": TOK})
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, TOK, ""))

    def test_landing_token_notice_without_value(self):
        self.write({"source": "file", "provider": "f", "id": "/gw"})
        p = self.run_cli("landing-token", {"OC_GW_TOKEN": TOK})
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertTrue(p.stderr.startswith("NOTICE: gateway.auth.token could not be resolved"))
        self.assertEqual(p.stderr.count("\n"), 1)
        self.assertNotIn(TOK, p.stderr)

    def test_landing_token_quiet_when_unset(self):
        self.write(omit=True)
        p = self.run_cli("landing-token", {})
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))

    def test_gateway_token(self):
        self.write("${OC_GW_TOKEN}")
        p = self.run_cli("gateway-token", {"OC_GW_TOKEN": TOK})
        self.assertEqual((p.returncode, p.stdout), (0, TOK + "\n"))
        p = self.run_cli("gateway-token", {})
        self.assertEqual(p.returncode, 1)
        self.assertNotIn(TOK, p.stdout + p.stderr)


class TestRenderNginxEscapesToken(unittest.TestCase):
    def test_token_is_percent_encoded(self):
        src = (ADDON / "render_nginx.py").read_text()
        self.assertIn("urllib.parse.quote(token, safe='')", src)
        import urllib.parse
        self.assertEqual(urllib.parse.quote("ab-_.~09", safe=""), "ab-_.~09")
        self.assertNotIn("'", urllib.parse.quote("x'\"<>&", safe=""))


if __name__ == "__main__":
    unittest.main()
