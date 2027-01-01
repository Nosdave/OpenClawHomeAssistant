#!/usr/bin/env python3
"""Resolve the gateway token for the add-on's landing page.

The landing page button ("Open Gateway Web UI") needs the gateway token. OpenClaw lets
`gateway.auth.token` be a literal string or a reference (docs/gateway/secrets/secretref-contract.md,
OpenClaw 2026.12.17 to 2026.12.25; 2026.12.24 rewords the page, the contract is the same):

  - a SecretRef object  {"source": "env", "provider": "default", "id": "OPENCLAW_GATEWAY_TOKEN"}
  - the shorthand strings "${VAR}" and "$VAR" (env source, default provider); any other string,
    including one that only looks like a reference ("${lower}"), is a literal token, as in OpenClaw

This module resolves only `env` references, the way the gateway does (docs/help/environment.md):
process environment first, then the trusted global dotenv `$OPENCLAW_STATE_DIR/.env` (which
does not override), then the config `env` block (`env.<NAME>` and `env.vars`, applied only if missing). A workspace or
current-directory .env is not trusted for credentials and is not read. `file`, `exec` and `store`
references, unknown providers, an env provider whose allowlist excludes the name, malformed
references and missing or empty values all resolve to "" with a reason; the caller then renders the
button without a token. Values are never printed by `resolve_gateway_token`; only the CLI's
`gateway-token` command prints the value (to stdout, for the terminal user who asked for it).

With no `gateway.auth.token` at all, OpenClaw falls back to OPENCLAW_GATEWAY_TOKEN from the
environment (docs/gateway/secrets/runtime-model.md); the same fallback applies here.
"""
from __future__ import annotations

import json
import os
import re
import sys

ENV_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_SHORTHAND_RE = re.compile(r"^\$\{([A-Z][A-Z0-9_]{0,127})\}$|^\$([A-Z][A-Z0-9_]{0,127})$")
_DOTENV_LINE_RE = re.compile(
    r"^[ \t\f\v]*(?:export\s+)?([\w.-]+)(?:\s*=\s*?|:\s+?)"
    r"(\s*'(?:\\'|[^'])*'|\s*\"(?:\\\"|[^\"])*\"|\s*`(?:\\`|[^`])*`|[^#\r\n]+)?\s*(?:#.*)?$",
    re.M)
DEFAULT_CONFIG = "/config/.openclaw/openclaw.json"


def parse_dotenv(text: str) -> dict:
    """Port of the npm `dotenv` parser (lib/main.js `LINE`/`parse`) that OpenClaw uses for its global
    .env (src/infra/dotenv-global-core.ts): optional `export`, `KEY=VALUE` or `KEY: VALUE`, single,
    double or backtick quotes (multi-line allowed), a `#` comment after the value (an unquoted value
    ends at the first `#`), `\\n`/`\\r` expanded only in double quotes, no variable expansion; a key
    given twice takes the last value."""
    out = {}
    src = text.replace("\r\n", "\n").replace("\r", "\n")
    for m in _DOTENV_LINE_RE.finditer(src):
        key, val = m.group(1), (m.group(2) or "").strip()
        quote = val[:1]
        q = re.match(r"^(['\"`])([\s\S]*)\1$", val)
        if q:
            val = q.group(2)
        if quote == '"':
            val = val.replace("\\n", "\n").replace("\\r", "\r")
        out[key] = val
    return out


def state_dir(config_path: str, environ=None) -> str:
    environ = os.environ if environ is None else environ
    sd = environ.get("OPENCLAW_STATE_DIR")
    if sd:
        return os.path.expanduser(sd)
    return os.path.dirname(os.path.abspath(config_path))


def _env_lookup(name: str, cfg: dict, config_path: str, environ) -> tuple[str, str]:
    """Return (value, source) for an env name, following OpenClaw's precedence."""
    v = environ.get(name)
    if v:
        return v, "process environment"
    dotenv = os.path.join(state_dir(config_path, environ), ".env")
    try:
        with open(dotenv, encoding="utf-8") as fh:
            v = parse_dotenv(fh.read()).get(name)
    except OSError:
        v = None
    if v:
        return v, dotenv
    # The config's env block, applied only where the variable is missing: env.vars.<NAME> and direct
    # env.<NAME> string entries (collectConfigRuntimeEnvVars; a direct entry wins over env.vars, as in
    # oc_migrate.config_env_for_substitution). shellEnv and vars are not variables.
    block = cfg.get("env") if isinstance(cfg.get("env"), dict) else {}
    direct = block.get(name) if name not in ("shellEnv", "vars") else None
    if isinstance(direct, str) and direct:
        return direct, "config env"
    vars_ = block.get("vars") if isinstance(block.get("vars"), dict) else {}
    v = vars_.get(name)
    if isinstance(v, str) and v:
        return v, "config env.vars"
    return "", ""


def _env_provider_ok(provider: str, name: str, cfg: dict) -> tuple[bool, str]:
    secrets = cfg.get("secrets") if isinstance(cfg.get("secrets"), dict) else {}
    providers = secrets.get("providers") if isinstance(secrets.get("providers"), dict) else {}
    defaults = secrets.get("defaults") if isinstance(secrets.get("defaults"), dict) else {}
    default_alias = defaults.get("env") if isinstance(defaults.get("env"), str) else "default"
    entry = providers.get(provider)
    if isinstance(entry, dict) and entry.get("source") == "env":
        allow = entry.get("allowlist")
        if isinstance(allow, list) and name not in allow:
            return False, f"env provider '{provider}' allowlist excludes the name"
        return True, ""
    # OpenClaw's isBuiltInDefaultSecretProviderRef: an env ref to the default alias uses the built-in
    # env provider even when a provider of another source is configured under that alias.
    if provider == default_alias:
        return True, ""
    if isinstance(entry, dict):
        return False, f"provider '{provider}' is not an env provider"
    return False, f"env provider '{provider}' is not configured"


def resolve_secret_input(value, cfg: dict, config_path: str, environ=None) -> tuple[str, str]:
    """Resolve a SecretInput value. Returns (value, reason); reason is "" on success and never
    contains the value."""
    environ = os.environ if environ is None else environ
    if value is None:
        return "", "unset"
    if isinstance(value, str):
        # OpenClaw's parseEnvTemplateSecretRef: the trimmed string must be exactly "${VAR}" or "$VAR";
        # any other string (also "${lower}" or "$1abc") is a literal token.
        m = _SHORTHAND_RE.match(value.strip())
        if not m:
            return value, ""
        name = m.group(1) or m.group(2)
        provider = "default"
        secrets = cfg.get("secrets") if isinstance(cfg.get("secrets"), dict) else {}
        defaults = secrets.get("defaults") if isinstance(secrets.get("defaults"), dict) else {}
        if isinstance(defaults.get("env"), str):
            provider = defaults["env"]
    elif isinstance(value, dict):
        src, provider, name = value.get("source"), value.get("provider", "default"), value.get("id")
        if src in ("file", "exec", "store"):
            return "", f"{src} reference (not resolved by the add-on)"
        if src != "env":
            return "", "malformed reference (unknown source)"
        if not isinstance(provider, str) or not PROVIDER_RE.match(provider):
            return "", "malformed reference (provider)"
        if not isinstance(name, str) or not ENV_ID_RE.match(name):
            return "", "malformed reference (id)"
    else:
        return "", "malformed value"
    ok, why = _env_provider_ok(provider, name, cfg)
    if not ok:
        return "", why
    v, _src = _env_lookup(name, cfg, config_path, environ)
    if not v:
        return "", f"environment variable {name} is missing or empty"
    return v, ""


def resolve_gateway_token(config_path: str = "", environ=None) -> tuple[str, str]:
    environ = os.environ if environ is None else environ
    config_path = config_path or environ.get("OPENCLAW_CONFIG_PATH", DEFAULT_CONFIG)
    try:
        with open(config_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return "", "config not readable"
    if not isinstance(cfg, dict):
        return "", "config not an object"
    gw = cfg.get("gateway") if isinstance(cfg.get("gateway"), dict) else {}
    auth = gw.get("auth") if isinstance(gw.get("auth"), dict) else {}
    if "token" not in auth or auth.get("token") in (None, ""):
        # Same sources the gateway loads (process env, state .env, config env), not only os.environ.
        v, _src = _env_lookup("OPENCLAW_GATEWAY_TOKEN", cfg, config_path, environ)
        return (v, "") if v else ("", "unset")
    return resolve_secret_input(auth.get("token"), cfg, config_path, environ)


def main(argv) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "landing-token":
        # run.sh: token on stdout (captured, never echoed); one NOTICE line on stderr.
        tok, why = resolve_gateway_token()
        if why and why not in ("unset", "config not readable"):
            print(f"NOTICE: gateway.auth.token could not be resolved for the landing page ({why}); "
                  "the Open Gateway Web UI button opens without a token.", file=sys.stderr)
        sys.stdout.write(tok)
        return 0
    if cmd == "gateway-token":
        tok, why = resolve_gateway_token()
        if not tok:
            print(f"gateway token not available: {why}", file=sys.stderr)
            return 1
        print(tok)
        return 0
    print("usage: oc_secret_ref.py landing-token|gateway-token", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
