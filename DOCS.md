# OpenClaw Assistant — Home Assistant Add-on Documentation

This add-on runs [OpenClaw](https://github.com/openclaw/openclaw) inside Home Assistant OS (HAOS). It provides a fully self-contained environment with a web terminal, gateway server, and all the tools OpenClaw needs — no manual Docker setup required.

**Table of Contents**

1. [Architecture Overview](#1-architecture-overview)
2. [Installation](#2-installation)
3. [First-Time Setup](#3-first-time-setup)
4. [Accessing the Gateway Web UI](#4-accessing-the-gateway-web-ui)
5. [Configuration Reference](#5-configuration-reference)
6. [Use Case Guides](#6-use-case-guides)
7. [Data Persistence & Skills](#7-data-persistence--skills)
8. [Bundled Tools](#8-bundled-tools)
9. [Updating & Backup](#9-updating--backup)
10. [Troubleshooting](#10-troubleshooting)
11. [FAQ](#11-faq)

> **Important**: Before using this add-on, please read the [Security Risks & Disclaimer](SECURITY.md).

---

## 1. Architecture Overview

### What runs inside the add-on

The add-on container runs three services:

| Service | Port | Purpose |
|---|---|---|
| **OpenClaw Gateway** | 18789 (configurable) | The AI agent server — handles skills, chat, automations |
| **nginx** (Ingress proxy) | 48099 (fixed, Ingress-only) | Serves the landing page inside Home Assistant; direct LAN access is denied |
| **ttyd** (Web terminal) | 7681 (configurable) | Provides a browser-based terminal for setup and management |

When you open the add-on page in Home Assistant, nginx serves a landing page with:
- An **Open Gateway Web UI** button (opens in a new tab — see [why](#4-accessing-the-gateway-web-ui))
- An embedded **terminal** for running commands

### Key directories

| Path | Persistent? | Contents |
|---|---|---|
| `/config/` | Yes | All user data — survives add-on updates and rebuilds |
| `/config/.openclaw/` | Yes | OpenClaw configuration (`openclaw.json`), skills, agent data |
| `/config/clawd/` | Yes | Agent workspace (ClawHub-installed skills, files) |
| `/config/.node_global/` | Optional | User-installed npm packages when `persist_node_global=true` |
| `/config/secrets/` | Yes | Tokens (e.g., `homeassistant.token`) |
| `/config/keys/` | Yes | SSH keys (e.g., router SSH key) |
| `/config/.linuxbrew/` | Optional | Homebrew install and brew-installed CLI tools when `persist_brew_tools=true` |
| `/config/gogcli/` | Yes | gog OAuth credentials for Google APIs |
| `/usr/lib/node_modules/openclaw/` | No | OpenClaw installation (rebuilt with each image update) |

> **Important**: Everything under `/config/` persists across add-on updates. The container filesystem (`/usr/`, `/opt/`, etc.) is rebuilt each time the image changes.

---

## 2. Installation

1. In Home Assistant, go to **Settings → Add-ons → Add-on store**
2. Click ⋮ (top-right) → **Repositories** → paste one of:
   - **Stable**: `https://github.com/techartdev/OpenClawHomeAssistant`
   - **Dev/Experimental**: `https://github.com/techartdev/OpenClawHomeAssistant-dev`
3. Find and install **OpenClaw Assistant**
4. Click **Start**

**Supported architectures**: amd64, aarch64 (Raspberry Pi 4/5), armv7

---

## 3. First-Time Setup

### What happens on first boot

When the add-on starts for the first time, it automatically:
1. Creates persistent directories under `/config/`
2. Generates a minimal `openclaw.json` with a random gateway auth token
3. Syncs built-in skills to persistent storage
4. Starts the gateway, terminal, and nginx

### Step 1 — Run onboarding

Open the add-on page in Home Assistant. You'll see a landing page with an embedded terminal.

In the terminal, run:

```sh
openclaw onboard
```

This interactive wizard walks you through connecting your AI providers (OpenAI, Google, Anthropic, etc.) and basic configuration.

> **Note (v0.5.54+)**: If onboarding triggers a gateway runtime restart, the add-on now keeps nginx/terminal alive and auto-recovers the runtime instead of restarting the whole container.

Alternatively, for more granular control:

```sh
openclaw configure
```

### Step 2 — Get your Gateway token

The gateway requires a token for authentication. To retrieve it, run in the add-on terminal:

```sh
oc-config gateway-token
```

It prints the token whether `openclaw.json` holds it literally or as a reference (`"${VAR}"`, or an env SecretRef
`{"source": "env", "provider": "default", "id": "VAR"}`), resolved the way the gateway resolves it: from the
process environment, then `/config/.openclaw/.env`, then the config's `env` block (`env.<NAME>`, then `env.vars`). A reference with another source
(`file`, `exec`, the secret store) or a variable that is not set prints nothing and exits with code 1 and the reason
(never the value); read such a token where it is stored.

> **Note**: `openclaw config get` redacts sensitive values (returns `openclaw_redacted`), and `jq -r '.gateway.auth.token' /config/.openclaw/openclaw.json` prints only the reference when the token is stored as one. Moving the token out of `openclaw.json`: [Gateway token as a reference](#gateway-token-as-a-reference-0599-full7).

Save this token — you'll need it to access the Gateway Web UI and for API integrations.

### Step 3 — Verify everything works

1. In the terminal, confirm the gateway is running:
   ```sh
   oc-gateway status
   ```
   > In this add-on, the gateway is supervised by `run.sh` (not systemd), so `openclaw gateway status` can show misleading service-manager warnings.
2. Click the **Open Gateway Web UI** button on the landing page
3. If prompted for a token, paste the one from Step 2 or go to the Overview tab, paste the token in the 'Gateway Token' field and press Connect.

---

## 4. Accessing the Gateway Web UI

The Gateway Web UI (Control UI) is OpenClaw's main web interface. It opens in a **separate browser tab**, not inside the add-on page.

The reason is asset paths, not WebSockets — Ingress proxies WebSockets fine, which is how the embedded terminal works. Home Assistant serves add-on pages under a per-add-on prefix (`/api/hassio_ingress/<token>/`), while the Control UI emits its assets from the origin root unless `gateway.controlUi.basePath` matches that prefix exactly. Serving it under Ingress would therefore require pinning the gateway to that prefix, which would break direct LAN access at the same time.

> **Depends on the bundled OpenClaw version.** This fork now ships **OpenClaw `2026.12.27`** (from `0.5.99-full14`; `0.5.99-full13` shipped `2026.12.25`; `0.5.99-full12` shipped `2026.12.24`; `0.5.99-full11` shipped `2026.12.22`; `0.5.99-full10` shipped `2026.12.21`; `0.5.99-full9` shipped `2026.12.19`; `0.5.99-full8` shipped `2026.12.18`; `0.5.99-full7` shipped `2026.12.17`; `0.5.99-full6` shipped `2026.12.16`; `0.5.99-full5` shipped `2026.12.14`; `0.5.99-full4` shipped `2026.12.10`; `0.5.99-full3` shipped `2026.12.5`; `0.5.99-full2` shipped `2026.12.4`; `0.5.99-full1` shipped `2026.12.3`; `0.5.94-full8` shipped `2026.11.13`; `0.5.94-full7` shipped `2026.11.11`; `0.5.94-full6` shipped `2026.11.4`; `0.5.94-full5` bundled `2026.11.3` but was not installed anywhere and must be skipped; `0.5.94-full1` to `0.5.94-full4` shipped `2026.10.4`, `0.5.93-full2` shipped `2026.7.35`):
>
> - **On `2026.7.x` (up to `0.5.93-full2`):** plain HTTP from the LAN is a non-secure browser context, WebCrypto is blocked, and OpenClaw rejects Control UI connections without device identity. **Use HTTPS** (`lan_https`, a reverse proxy or Tailscale Serve) or `http://127.0.0.1` on the host. The only built-in exception is `controlui_disable_device_auth: true` (default), which sets the break-glass `gateway.controlUi.dangerouslyDisableDeviceAuth` — token auth is still enforced, but over plain HTTP the token travels in clear text.
> - **From OpenClaw `2026.8.2` on (current):** the Control UI no longer requires a secure context — device identity is signed with pure-JS Ed25519 on any origin. `dangerouslyDisableDeviceAuth` is retired (inert), so **every browser must be paired once**; see [Device pairing](#device-pairing-first-connection) below. HTTPS remains strongly recommended because a plaintext page exposes the gateway token.

### Choosing an access mode

Set `access_mode` in **Settings → Add-ons → OpenClaw Assistant → Configuration**:

| Mode | Best for | What it does |
|---|---|---|
| **`lan_https`** | Phones, tablets, LAN browsers | Adds a built-in HTTPS proxy inside the add-on. No external setup needed. |
| **`lan_reverse_proxy`** | Users with NPM / Caddy / Traefik | Binds gateway to LAN; your proxy terminates TLS. |
| **`tailnet_https`** | Tailscale users | Binds to Tailscale interface; use Tailscale HTTPS certs. |
| **`local_only`** | Terminal/Ingress only | Loopback — gateway not reachable from other devices. |
| **`custom`** | Advanced / backward compat | Uses the individual `gateway_bind_mode` / `gateway_auth_mode` settings. |

### Method A — Built-in HTTPS proxy (`lan_https` — recommended)

This is the simplest way to get secure LAN access, especially for phones and tablets.

1. Go to **Settings → Add-ons → OpenClaw Assistant → Configuration**
2. Set `access_mode`: **lan_https**
3. Restart the add-on

**What happens automatically:**
- The add-on generates a local CA certificate and a TLS server certificate
- nginx listens on the gateway port (default 18789) with HTTPS on all interfaces
- The gateway process itself binds to loopback on an internal port (gateway_port + 1)
- The landing page shows a **Download CA Certificate** button

**Phone/tablet setup (one-time):**
1. Open the add-on page in HA and click **Download CA Certificate**
2. Install the certificate on your device:
   - **Android**: Settings → Security → Install certificate → CA certificate → select file
   - **iOS**: Open the `.crt` file → Install Profile → Settings → General → About → Certificate Trust Settings → enable the OpenClaw CA
3. After installing the CA, your browser will trust the gateway without warnings

> **Note**: If you skip CA installation, you can still access the gateway — just accept the browser's certificate warning once.

### Method B — HTTPS via external reverse proxy (tested recipe: NPM)

Use this when you already run Nginx Proxy Manager (or Caddy/Traefik).

**OpenClaw add-on settings**
1. Set `access_mode`: **lan_reverse_proxy**
2. Set `gateway_trusted_proxies` to your proxy source CIDR/IP.
   - Example for NPM add-on network: `172.30.0.0/16`
   - Or strict single IP: `172.30.x.y/32`
3. Set `gateway_public_url` to your final HTTPS URL (example: `https://openclaw.example.com`)
4. Restart OpenClaw add-on

**NPM host config (known-good pattern)**
1. Create Proxy Host: `openclaw.example.com`
2. Forward to: `http://<HA-LAN-IP>:18789`
3. Enable **Websockets Support**
4. SSL tab: request/attach certificate, enable **Force SSL**
5. Add custom header for trusted-proxy auth:
   - `X-Forwarded-User: openclaw`

Then open `https://openclaw.example.com`.

> **Important**: Nabu Casa remote access only proxies port 8123. It does not expose custom add-on ports directly.

### Method C — SSH port forwarding (secure, no config changes)

Forward the gateway port from your HA host to your local machine:

```sh
ssh -L 18789:127.0.0.1:18789 your-user@your-ha-ip
```

Then open `http://localhost:18789` in your browser.

> **Limitation**: SSH forwarding doesn't work on phones/tablets. Use `lan_https` for mobile access.

### Method D — Tailnet flow (tested with HA Tailscale add-on + NPM)

This is the practical flow users report as stable in HAOS.

1. In **Tailscale add-on**:
   - Disable `userspace_networking` (must be `false` so other add-ons can reach tailnet interface)
2. In **OpenClaw add-on**:
   - Preferred: set `access_mode` to **tailnet_https**
   - Alternative (equivalent): `gateway_bind_mode: tailnet`, token auth
3. In **NPM**:
   - Forward target to `http://<HA-TAILNET-IP>:18789`
   - Enable websockets
   - Configure TLS cert on the public host
4. Set `gateway_public_url` to the final HTTPS URL and restart OpenClaw

> **Why this flow**: `tailnet_https` in this add-on is a bind/auth preset. It does not automatically run `tailscale serve` inside OpenClaw.

### Setting up the "Open Gateway Web UI" button

Set `gateway_public_url` in the add-on configuration to the URL where the gateway is reachable from your browser.

**Examples**:
- LAN HTTPS (built-in): `https://192.168.1.119:18789`
- External HTTPS: `https://openclaw.example.com`
- Tailscale: `https://ha-machine.ts.net:18789`

> **Tip**: In `lan_https` mode, if you leave `gateway_public_url` empty, the add-on auto-constructs it from the detected LAN IP.

### Device pairing (first connection)

The first time a browser opens the Gateway Web UI it shows **Device pairing required** with a request ID. This is normal and happens once per browser.

The "Gateway host" the message refers to is **the add-on container itself**, and the add-on's web terminal is a root shell on it — no SSH required.

1. Open the add-on page in Home Assistant and use the embedded terminal (or **Open Terminal (full page)**).
2. List the pending request:
   ```sh
   openclaw devices list
   ```
   ```
   Pending (1)
   Request                               Device                    Requested            Age
   5dd686b0-2a01-4f3e-b532-873914bfe829  1a6ad91d... 192.168.1.106 roles: operator; ... 2m ago
   ```
3. Approve it, using the ID shown in the browser (or in the table above):
   ```sh
   openclaw devices approve 5dd686b0-2a01-4f3e-b532-873914bfe829
   ```
4. Click **Connect** again in the browser.

**Useful variations**

```sh
openclaw devices approve --latest   # preview the newest request (exits 1), then rerun with the exact ID
openclaw devices list --json        # machine-readable
openclaw devices rename --device <id> --name "Living room tablet"
openclaw devices reject <requestId> # deny a request you do not recognise
openclaw devices remove <deviceId>  # un-pair a device later
```

> **Ignore the `ssh -N -L ...` hint.** Running `openclaw dashboard` in the add-on prints "No GUI detected" and suggests an SSH tunnel — that guidance is for headless servers. In this add-on you already have a shell on the gateway host, so `openclaw devices list` / `approve` is all you need.

> **Security note:** approve only requests you just triggered yourself. The table shows the requesting IP — check it matches the device you are pairing.

### Unauthorized error

If the Gateway UI shows **Unauthorized**, re-check your token (`oc-config gateway-token` in the terminal also resolves a `${VAR}` or env SecretRef reference):

```sh
oc-config gateway-token
```

> **Note**: `openclaw config get` redacts sensitive values (v2026.2.22+) — read the token from the config file with `jq`.

---

## 5. Configuration Reference

All options are set via **Settings → Apps/Add-ons → OpenClaw Assistant → Configuration** in Home Assistant. They are applied automatically on each add-on restart.

### General

| Option | Type | Default | Description |
|---|---|---|---|
| `timezone` | string | `Europe/Sofia` | Timezone for the add-on (e.g., `America/New_York`, `Europe/London`) |

### Gateway

| Option | Type | Default | Description |
|---|---|---|---|
| `gateway_mode` | `local` / `remote` | `local` | **local**: run gateway in this add-on. **remote**: connect to an external gateway |
| `gateway_remote_url` | string | _(empty)_ | Remote gateway WebSocket URL used when `gateway_mode: remote` (example: `ws://192.168.1.20:18789` or `wss://gateway.example.com:443`) |
| `gateway_bind_mode` | `loopback` / `lan` / `tailnet` | `loopback` | **loopback**: 127.0.0.1 only (secure). **lan**: all interfaces (LAN-accessible). **tailnet**: Tailscale interface only. Only applies when `gateway_mode` is `local` |
| `gateway_port` | int | `18789` | Port for the gateway. Only applies when `gateway_mode` is `local` |
| `access_mode` | `custom` / `local_only` / `lan_https` / `lan_reverse_proxy` / `tailnet_https` | `custom` | **Simplifies secure access setup.** `custom`: use individual settings (backward-compatible). `lan_https`: built-in HTTPS proxy for LAN (recommended for phones). `lan_reverse_proxy`: external reverse proxy. `tailnet_https`: Tailscale. `local_only`: Ingress only. See [Accessing the Gateway Web UI](#4-accessing-the-gateway-web-ui) |
| `gateway_public_url` | string | _(empty)_ | Public URL for the "Open Gateway Web UI" button. Auto-constructed in `lan_https` mode if empty. Example: `https://192.168.1.119:18789`. In newer versions this origin is also merged into `gateway.controlUi.allowedOrigins` to reduce reverse-proxy origin errors. |
| `enable_openai_api` | bool | `false` | Enable the OpenAI-compatible `/v1/chat/completions` endpoint. Required for [Assist pipeline integration](#6c-assist-pipeline-integration-openai-api) |
| `gateway_auth_mode` | `token` / `trusted-proxy` | `token` | Gateway auth mode. Use `trusted-proxy` when terminating HTTPS in a reverse proxy and forwarding trusted auth headers. |
| `gateway_trusted_proxies` | string | _(empty)_ | Comma-separated trusted proxy IP/CIDR list used with `gateway_auth_mode: trusted-proxy`. |
| `gateway_additional_allowed_origins` | string | _(empty)_ | Comma-separated additional origins merged into `gateway.controlUi.allowedOrigins` in `lan_https` mode (example: `https://ha.example.com:8443,capacitor://localhost`). |
| `controlui_disable_device_auth` | bool | `true` | Skips the one-time Control UI browser pairing by setting `gateway.controlUi.dangerouslyDisableDeviceAuth` (token auth is still enforced). **Only effective while the bundled OpenClaw is `2026.7.x`** (up to `0.5.93-full2`; this fork now ships `2026.9.9`). OpenClaw retired the key in the `2026.8.x` line — it is inert there and doctor removes it during the migration — so on those runtimes the add-on strips it and every browser pairs once; see [Device pairing](#device-pairing-first-connection). |
| `force_ipv4_dns` | bool | `true` | Force IPv4-first DNS ordering for Node network calls. **Recommended ON** — most HAOS VMs lack IPv6 egress, causing `web_fetch` and Telegram timeouts. Set to `false` only if your network has working IPv6. |
| `gateway_env_vars` | list of `{name, value}` | `[]` | Environment variables exported to the gateway process at startup. UI format: list entries with `name` and `value` (example: `name=OPENAI_API_KEY`, `value=sk-...`). Limits: max 50 vars, key length 255, value length 10000. Reserved runtime keys are blocked (for example `PATH`, `HOME`, `NODE_OPTIONS`, `NODE_PATH`, `OPENCLAW_*`, proxy vars). Legacy string/object formats are still accepted for backward compatibility. |
| `nginx_log_level` | `full` / `minimal` | `minimal` | Nginx access log verbosity. `minimal` suppresses repetitive Home Assistant health-check and polling requests (`GET /`, `GET /v1/models`). `full` logs everything. |

When `gateway_auth_mode: trusted-proxy` is used, the add-on sets `gateway.auth.trustedProxy.userHeader` to `x-forwarded-user` by default.

### Terminal

| Option | Type | Default | Description |
|---|---|---|---|
| `enable_terminal` | bool | `true` | Show the web terminal on the add-on page |
| `terminal_port` | int | `7681` | Port for the terminal (ttyd). Change if 7681 conflicts. Range: 1024-65535 |

The terminal remains available inside the authenticated Home Assistant Ingress
page. Port `48099` is intentionally not a direct LAN endpoint: opening
`http://<ha-host>:48099/` outside Home Assistant returns `403`. This prevents
bypassing Home Assistant authentication for the landing page and writable ttyd
shell. The internal ttyd listener remains bound to loopback only.

### Security & Tokens

| Option | Type | Default | Description |
|---|---|---|---|
| `homeassistant_token` | string | _(empty)_ | Optional HA long-lived access token (use at own risk, can be very unsecure but very powerful). Saved to `/config/secrets/homeassistant.token` for use by scripts/skills |
| `http_proxy` | string | _(empty)_ | Optional outbound proxy URL for HTTP/HTTPS requests from OpenClaw and Node tools. Example: `http://192.168.2.1:3128` |

### Router SSH

For skills or scripts that need SSH access to a router, firewall, or other network device:

| Option | Type | Default | Description |
|---|---|---|---|
| `router_ssh_host` | string | _(empty)_ | Hostname or IP of the SSH target |
| `router_ssh_user` | string | _(empty)_ | SSH username |
| `router_ssh_key_path` | string | `/data/keys/router_ssh` | Path to the private key inside the container |

To provide the SSH key: place the private key file in the add-on config directory so it appears at the configured path inside the container. Set permissions: `chmod 600`. (use at own risk, can be very unsecure but very powerful)

### Maintenance

| Option | Type | Default | Description |
|---|---|---|---|
| `clean_session_locks_on_start` | bool | `true` | Remove stale session lock files on startup (safe — only removes locks when gateway isn't running) |
| `clean_session_locks_on_exit` | bool | `true` | Remove session lock files on clean shutdown |
| `persist_node_global` | bool | `false` | Persist user-installed npm global skills/packages in `/config/.node_global/`. Turn on only if you want those installs to survive add-on rebuilds. |
| `persist_brew_tools` | bool | `false` | Persist Homebrew and brew-installed CLI tools in `/config/.linuxbrew/`. Turn on only if you want those installs to survive add-on rebuilds. |
| `auto_configure_mcp` | bool | `false` | Auto-register Home Assistant as an MCP server on startup (requires `homeassistant_token`) |
| `config_backup_keep` | int | `10` | How many `openclaw.json` snapshots to keep in `/config/.openclaw/backups`. See [Config snapshots & rollback](#7a-config-snapshots--rollback). `0` disables snapshots. Range: 0-100 |
| `glm_thinking_levels` | bool | `true` | GLM models set up with the `qwen-chat-template` thinking format only get thinking on/off. When `true`, the migration gate switches them to `reasoning_effort` at its next run (an OpenClaw update, or `oc-upgrade retry --doctor` and a restart; a normal restart does not apply it). Your GLM server must treat `reasoning_effort: "none"` as no thinking. Set it to `false` before the update to keep on/off only; switching it off later does not undo the change. See [GLM thinking levels](#glm-thinking-levels-option-glm_thinking_levels) |

### Migration gate: backup check, cleanup

These options control what the [migration gate](#upgrading-to-openclaw-202610-0594-full1--the-migration-gate) checks before it changes the OpenClaw state (an OpenClaw update, or `oc-upgrade retry --doctor` and a restart), and when the add-on deletes what the gate left behind. The gate writes no archive of its own: the encrypted Home Assistant backup it checks is the only rollback point.

| Option | Type | Default | Description |
|---|---|---|---|
| `gate_cleanup_hours` | int | `48` | Hours after a gate run (from `[gate] done`, or from when a hold after the run was cleared, whichever is later) before the add-on deletes the doctor captures that run created in `/config/.openclaw.update-captures/`, the SQLite copies its doctor passes saved beside the databases (`*.pre-startup-migration-*.bak`, `.scoped.bak`, doctor's pre-repair cron backups `state/openclaw.sqlite.doctor-cron-*.bak`, its pre-repair recovery directories `openclaw-*-recovery-*/` and its pre-repair SQLite snapshots `*.auth-profile-migration-*.bak`, `*.pre-acp-*-migration-*.bak`, `*.pre-exec-approvals-migration-*.bak`, `*.doctor-gateway-token.*.bak`; with OpenClaw 2026.11.11 and later also its copies of an agent's `models.json`, `models.json.bak-*`) and the gate's own plaintext copies of `openclaw.json` in the run directory (`/config/.openclaw-upgrade/gate/runs/<run>/config.*.json`, with the saved `models status` output). Also what the own state upgrade of a gateway start of OpenClaw 2026.11.10 to 2026.11.13 left (`.upgrade-*` without a swap plan, `*.pre-<version>`, `logs/state-upgrade-*.log`, `.<file>.upgrade-*`), the same hours after the newest of it and only after a healthy gateway start; a `.upgrade-*` with `plan.json` is never deleted, one without is deleted by the next gate run at once ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)). Copies that earlier add-on versions left (gate archives in `/share/openclaw-upgrade/`, rehearsal exports in `/share/openclaw-rehearsal/`, the plaintext 2026.7 archives in `/config/.openclaw/upgrade-backups/`) are deleted after the same number of hours, counted from their own time. `0` = never delete. A changed value applies from the next add-on start. Range: 0-720. See [Automatic deletion](#automatic-deletion-gate_cleanup_hours) |
| `gate_backup_max_age_hours` | int | `24` | Before it changes the state, the gate requires an encrypted Home Assistant backup that contains this add-on and is at most this many hours old (for an OpenClaw update: taken before the update). Otherwise it holds (`ha-backup-missing`, acceptable). There is no value that switches the check off; to go ahead without a backup, accept the HOLD for that run. Range: 1-168 |

**Supervisor API access (accepted risk).** For the backup check the add-on has
`hassio_api: true` with the `default` role. The Supervisor token is readable by every
process in the add-on container, including the OpenClaw agent and its shell tools.
With it they can read every `…/info` endpoint of the Supervisor: the backup list and
backup details, host, network, OS, Supervisor, Core and hardware information, and other
add-ons' info. Current Supervisor versions leave other add-ons' options out (`{}`);
older ones returned them. The role adds no write access: no creating, restoring or
deleting backups. Details: [SECURITY.md](SECURITY.md), section 9.

### Performance

| Option | Type | Default | Description |
|---|---|---|---|
| `resource_profile` | `auto` / `low` / `balanced` / `high` | `auto` | Caps the Node.js heap used by the gateway so it cannot grow until the OOM killer intervenes. See [Resource profiles](#8a-resource-profiles) |

### Home Assistant Integration

| Option | Type | Default | Description |
|---|---|---|---|
| `ha_health_sensors` | bool | `false` | Publish `sensor.openclaw_*` health entities to Home Assistant. Requires `homeassistant_token`. See [Health sensors](#6g-home-assistant-health-sensors) |
| `ha_health_interval` | int | `60` | Seconds between health sensor updates. Range: 15-3600 |
| `ha_base_url` | string | _(empty)_ | Base URL of Home Assistant for the health sensors. Empty auto-detects (tries `https` and `http` on `127.0.0.1`, `localhost`, `homeassistant`, `homeassistant.local`, port 8123). Set it if Home Assistant uses a non-default port or host, e.g. `https://192.168.1.10:8123` |

---

## 6. Use Case Guides

### 6a. LAN Access Setup

This is the most common setup — accessing the Gateway Web UI from a browser on your local network (including phones and tablets).

> HTTPS is not strictly required by OpenClaw any more, but it is strongly recommended on a LAN: over plain HTTP your gateway token travels in the clear. The `access_mode` option sets it up for you.

#### Option 1 — Built-in HTTPS proxy (recommended)

1. Go to **Settings → Add-ons → OpenClaw Assistant → Configuration**
2. Set `access_mode`: **lan_https**
3. Restart the add-on
4. Click the **Open Gateway Web UI** button — it uses HTTPS automatically

**Phone/tablet (one-time):** Click **Download CA Certificate** on the landing page, then install it on your device for trusted access without browser warnings.

#### Option 2 — External reverse proxy

1. Go to **Settings → Add-ons → OpenClaw Assistant → Configuration**
2. Set these options:

| Option | Value |
|---|---|
| `access_mode` | **lan_reverse_proxy** |
| `gateway_trusted_proxies` | **127.0.0.1,192.168.88.0/24** |
| `gateway_public_url` | `https://<your-domain>` |

3. Configure your reverse proxy to forward HTTPS to `<HA-IP>:18789`
4. Restart the add-on

**Security note**: Always use HTTPS for Control UI access. The `lan_https` mode handles this automatically; for reverse proxy setups, ensure your proxy terminates TLS.

### 6b. Remote Gateway Mode

If you have an OpenClaw gateway running on a different machine (e.g., a more powerful server), you can configure this add-on to connect to it instead of running its own.

1. Set `gateway_mode`: **remote**
2. Set `gateway_remote_url` in add-on configuration (example: `wss://gateway.example.com:443`)
3. Restart the add-on

When `gateway_mode` is `remote`:
- The add-on does **not** start a local gateway process
- The add-on writes `gateway.remote.url` from `gateway_remote_url` on startup
- `gateway_bind_mode` and `gateway_port` are ignored
- The terminal and landing page still work normally
- You still need the remote gateway's auth token

### 6c. Assist Pipeline Integration (OpenAI API)

OpenClaw's Gateway exposes an **OpenAI-compatible Chat Completions endpoint** (`POST /v1/chat/completions`). This lets you use OpenClaw as a **conversation agent** in Home Assistant's Assist pipeline — enabling voice control, automations, and smart home commands.

There are two ways to connect it to Home Assistant:

---

#### Option 1 — OpenClaw Integration (recommended)

The **native OpenClaw integration** provides auto-discovery, a Lovelace chat card, voice mode, tool invocation services, and status sensors — all in one package.

**Step 1 — Enable the endpoint**

In the add-on configuration, set `enable_openai_api`: **true**, then restart.

Or via terminal:
```sh
openclaw config set gateway.http.endpoints.chatCompletions.enabled true
```

**Step 2 — Install the OpenClaw integration**

Via HACS:
1. In HACS, add as a custom repository:
   - Repository: `https://github.com/techartdev/OpenClawHomeAssistantIntegration`
   - Category: **Integration**
2. Install and restart Home Assistant

Or manually: copy `custom_components/openclaw` from the repo into your HA config directory.

**Step 3 — Add the integration**

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **OpenClaw**
3. If the addon is running locally, it will be **auto-discovered** — just click Submit
4. If connecting to a remote instance, fill in host, port, token, and SSL settings manually

> **`lan_https` mode**: The integration auto-detects this and connects to the internal gateway port on loopback — no certificate setup needed for local addons.

**Step 4 — Set as conversation agent**

1. Go to **Settings → Voice Assistants**
2. Edit your assistant (or create a new one)
3. Under **Conversation agent**, select **OpenClaw**

**Step 5 — Expose entities**

Go to **Settings → Voice Assistants → Expose** and toggle on the entities you want OpenClaw to control.

**Step 6 — Add the chat card (optional)**

The integration auto-registers a Lovelace card. Add it to any dashboard:
```yaml
type: custom:openclaw-chat-card
```

The card includes message history, typing indicator, voice input, wake-word support, and TTS responses.

> **Works with standalone OpenClaw too.** The integration doesn't require the HA addon — it connects to any reachable OpenClaw gateway over HTTP/HTTPS. See the [integration README](https://github.com/techartdev/OpenClawHomeAssistantIntegration) for remote connection details.

---

#### Option 2 — Extended OpenAI Conversation (alternative)

If you prefer to use the [Extended OpenAI Conversation](https://github.com/jekalmin/extended_openai_conversation) integration instead:

**Prerequisites:**
- [HACS](https://hacs.xyz/) installed on your Home Assistant

**Step 1 — Enable the endpoint**

In the add-on configuration, set `enable_openai_api`: **true**, then restart.

Or via terminal:
```sh
openclaw config set gateway.http.endpoints.chatCompletions.enabled true
```

**Step 2 — Install Extended OpenAI Conversation**

1. In HACS, add as a custom repository:
   - Repository: `https://github.com/jekalmin/extended_openai_conversation`
   - Category: **Integration**
2. Install and restart Home Assistant

**Step 3 — Configure the integration**

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Extended OpenAI Conversation**
3. Configure:
   - **API Key**: your gateway token — run `oc-config gateway-token` in the terminal
   - **Base URL**: `http://127.0.0.1:18789/v1`
   - **API Version**: leave empty
   - **Organization**: leave empty
   - **Skip Authentication**: **true**

> If using `gateway_bind_mode: lan`, you can also use `http://<your-ha-ip>:18789/v1` — this allows other HA instances on your network to connect too.

**Step 4 — Set as conversation agent**

1. Go to **Settings → Voice Assistants**
2. Edit your assistant (or create a new one)
3. Under **Conversation agent**, select **Extended OpenAI Conversation**

**Step 5 — Expose entities**

Go to **Settings → Voice Assistants → Expose** and toggle on the entities you want OpenClaw to control.

You can now use Assist (voice or text) and OpenClaw will handle conversations, control devices, answer questions, and create automations.

### 6d. Browser Automation (Chromium)

The add-on includes **Chromium** for browser-based automation tasks. OpenClaw can use it for web scraping, form filling, website testing, and other browser automation skills.

### 6d-mcp. MCP Integration (Home Assistant Control)

The **Model Context Protocol (MCP)** lets OpenClaw communicate directly with Home Assistant — reading entity states, calling services, creating automations, and more. This is the recommended way to give OpenClaw full control over your smart home.

#### Automatic setup (recommended)

1. Create a **long-lived access token** in Home Assistant:
   - Go to your HA profile page (click your user avatar at the bottom of the sidebar)
   - Scroll to **Long-Lived Access Tokens** → **Create Token**
   - Give it a name (e.g. "OpenClaw") and copy the token
2. Paste the token into the add-on option **Home Assistant Token** (`homeassistant_token`) in **Settings → Add-ons → OpenClaw Assistant → Configuration**
3. Set **Auto-Configure MCP for Home Assistant** (`auto_configure_mcp`) to **ON**
4. Restart the add-on

The add-on bundles `mcporter` and automatically registers Home Assistant as an MCP server named `HA`. It auto-detects the HA API URL (supervisor proxy when available, otherwise `localhost:8123`). Check the logs for:
```
INFO: MCP server 'HA' registered — OpenClaw can now control Home Assistant
```

On subsequent restarts, the configuration is skipped if the token hasn’t changed.

#### Manual setup

If you prefer to configure MCP manually (or `auto_configure_mcp` is off), run this in the add-on terminal:

```sh
mcporter config add HA "http://localhost:8123/api/mcp" \
  --header "Authorization=Bearer YOUR_LONG_LIVED_TOKEN" \
  --scope home
```

Replace `YOUR_LONG_LIVED_TOKEN` with your HA long-lived access token.

#### Verifying MCP works

After setup, ask OpenClaw something like:
- _"Turn off the living room lights"_
- _"What’s the temperature of the bedroom sensor?"_
- _"List all entities in the kitchen"_

If OpenClaw can execute HA actions, MCP is working.

#### Refreshing HA context after upgrades

If OpenClaw has stale or missing Home Assistant data after an upgrade, run:

```sh
mcporter call home-assistant.GetLiveContext
```

This refreshes the entity/service metadata that OpenClaw uses.

#### Model requirements

MCP setup requires an AI model that understands tool/skill invocation. Budget models (e.g. Gemini 2.5 Flash) may struggle with the initial MCP discovery. For the **first-time setup**, use a capable model (e.g. Gemini 3.1 Pro, Claude Sonnet 4, GPT-4.1). After MCP is configured, you can switch back to a cheaper model for daily use.

#### Troubleshooting MCP

| Symptom | Fix |
|---|---|
| `mcporter: command not found` | Upgrade to add-on `0.5.84` or newer. Older builds did not bundle `mcporter`; as a temporary workaround, install it manually in the add-on terminal and restart. |
| MCP add fails with auth error | Verify your long-lived token is valid and not expired |
| OpenClaw doesn’t see HA entities | Run `mcporter call home-assistant.GetLiveContext` to refresh |
| Model says “what’s MCP?” | Switch to a more capable model for the initial session (see above) |

To enable it, add to `/config/.openclaw/openclaw.json`:

```json
{
  "browser": {
    "enabled": true,
    "headless": true,
    "noSandbox": true
  }
}
```

> **Note**: `noSandbox` is required inside Docker containers due to security namespace restrictions.

### 6e. Router / Network Device SSH

If you have skills or scripts that need SSH access to a router, firewall, or other network device:

1. Generate an SSH key pair (if you don't have one):
   ```sh
   ssh-keygen -t ed25519 -f /config/keys/router_ssh -N ""
   ```
2. Copy the public key to your router:
   ```sh
   cat /config/keys/router_ssh.pub
   ```
   Add it to the router's authorized keys.
3. Configure the add-on options:
   - `router_ssh_host`: your router's IP (e.g., `192.168.1.1`)
   - `router_ssh_user`: SSH username (e.g., `admin`)
   - `router_ssh_key_path`: `/config/keys/router_ssh` (or wherever you saved it)
4. Test from the terminal:
   ```sh
   ssh -i /config/keys/router_ssh admin@192.168.1.1
   ```

The connection details are also saved to `/config/CONNECTION_NOTES.txt` for reference by scripts.

### 6f. Google Sheets / Google APIs (gog OAuth)

Some OpenClaw skills use [gog](https://github.com/deftdawg/gog) to interact with Google APIs (Sheets, Drive, etc.). Because the add-on runs inside a container, the standard browser-based OAuth flow won't work — the localhost redirect can't reach your PC. Use the **manual** flow instead.

#### Step 1 — Prepare OAuth credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → **APIs & Services → Credentials**
2. Create an **OAuth 2.0 Client ID** (type: **Web application**) or use an existing one
3. In the client's **Authorized redirect URIs**, add: `http://localhost:1`
4. Download the client JSON file and copy it into the add-on:
   ```sh
   # From your PC, copy the file to the HA config directory
   # Then in the add-on terminal:
   mkdir -p /config/secrets
   # Place the downloaded JSON as:
   /config/secrets/gmail_oauth_client.json
   ```

#### Step 2 — Register credentials with gog

```sh
gog auth credentials /config/secrets/gmail_oauth_client.json
```

This tells gog where to find your OAuth client configuration.

#### Step 3 — Authorize with `--manual`

```sh
gog auth add your-email@gmail.com --services sheets --manual
```

The `--manual` flag avoids the localhost redirect problem. gog will:

1. Print an authorization URL — **open it in your PC's browser**
2. Sign in with your Google account and grant access
3. You'll be redirected to a URL starting with `http://localhost:1?...` — the page will fail to load, **that's expected**
4. **Copy the full URL** from your browser's address bar
5. Paste it back into the add-on terminal when prompted
6. If prompted for a **passphrase**, enter one to encrypt the stored token (remember it — you'll need it if gog asks again)

#### Step 4 — Verify

```sh
gog auth list
```

You should see your account listed with the `sheets` service.

> **Why `--manual`?** The default OAuth flow starts a temporary HTTP server on localhost to receive the callback. Since the add-on runs on your HA device (not your PC), the browser redirect to `localhost` can't reach the add-on's server. The `--manual` flag skips the local server and lets you paste the redirect URL directly.

> **Persistence**: gog stores credentials under `/config/gogcli/` which is persistent storage — your auth survives add-on updates.

### 6g. Home Assistant Health Sensors

The add-on can publish its own health as Home Assistant entities, so you can alert on problems instead of discovering them in the add-on log.

**Setup**

1. Create a long-lived access token: click your user profile in Home Assistant → **Security** tab → **Create Token**
2. Paste it into the add-on's `homeassistant_token` option
3. Set `ha_health_sensors`: **true** (optionally adjust `ha_health_interval`, default 60 s)
4. Restart the add-on

**Entities published**

| Entity | State | Attributes |
|---|---|---|
| `sensor.openclaw_gateway` | `running` / `stopped` | pid, bind_mode, access_mode, port, resource_profile |
| `sensor.openclaw_version` | OpenClaw runtime version | addon_version |
| `sensor.openclaw_gateway_memory` | Gateway RSS in MB | heap_limit_mb, resource_profile |
| `sensor.openclaw_disk_used` | `/config` usage in % | total, used, available |
| `sensor.openclaw_certificate_expiry` | Days until the TLS cert expires | — (only in `lan_https` mode) |

**Example automation**

```yaml
automation:
  - alias: OpenClaw gateway down
    trigger:
      - platform: state
        entity_id: sensor.openclaw_gateway
        to: "stopped"
        for: "00:05:00"
    action:
      - service: notify.persistent_notification
        data:
          message: "OpenClaw gateway has been down for 5 minutes."
```

**Notes**

- These entities are created through the REST API, so they are **not** backed by an integration. After a Home Assistant restart they reappear at the next update interval (up to `ha_health_interval` seconds).
- Preview the values without publishing anything — no token required:
  ```sh
  oc-health show
  ```
- Publish a single round manually:
  ```sh
  oc-health once
  ```
- Cost is one `curl` per interval; there is no resident process.

---

## 7. Data Persistence & Skills

### What persists across add-on updates

| Data | Location | Persists? |
|---|---|---|
| OpenClaw config | `/config/.openclaw/openclaw.json` | Yes |
| Built-in skills | `/config/.openclaw/skills/` | Yes |
| Agent sessions & data | `/config/.openclaw/agents/` | Yes |
| ClawHub workspace | `/config/clawd/` | Yes |
| User-installed npm skills | `/config/.node_global/` | Optional (`persist_node_global=true`) |
| SSH keys | `/config/keys/` | Yes |
| Tokens | `/config/secrets/` | Yes |
| Homebrew & brew-installed tools | `/config/.linuxbrew/` | Optional (`persist_brew_tools=true`) |
| gog OAuth credentials | `/config/gogcli/` | Yes |
| TLS certificates (lan_https) | `/config/certs/` | Yes (CA persists; server cert regenerated if IP changes) |
| Config snapshots | `/config/.openclaw/backups/` | Yes |
| OpenClaw binary | `/usr/lib/node_modules/openclaw/` | **No** — reinstalled from image |

### 7a. Config Snapshots & Rollback

The add-on rewrites `openclaw.json` on **every start** — gateway bind/port/auth from your add-on options, `controlUi.allowedOrigins`, and repair rules for settings that would stop the gateway from booting.

To make that safe, a snapshot of `openclaw.json` is taken **before the first write of each start**, so any unwanted change can be undone.

- **Location**: `/config/.openclaw/backups/openclaw.<UTC timestamp>.<label>.json`
- **Retention**: the newest `config_backup_keep` snapshots (default 10, `0` disables)
- **Deduplicated**: if the config has not changed since the last snapshot, no new file is written — restarting the add-on repeatedly will not fill the folder

**Commands** (run in the add-on terminal):

```sh
oc-config list             # show snapshots, newest first
oc-config diff             # diff the newest snapshot against the current config
oc-config diff 3           # diff snapshot #3
oc-config restore 3        # restore snapshot #3, then restart the add-on
oc-config snapshot before-experiment   # take a labelled snapshot right now
```

`oc-config restore` always snapshots the config it is about to replace (label `pre-restore`), so a restore is itself reversible.

> **Important**: Settings that the add-on manages from its own options — `gateway.bind`, `gateway.port`, `gateway.auth.mode`, `gateway.trustedProxies`, `gateway.controlUi.allowedOrigins`, `chatCompletions.enabled` — are re-applied on every start and will overwrite the restored values for those specific keys. Change those in the add-on Configuration, not by restoring a snapshot. Everything else (providers, agents, skills, channels, models) restores as-is.

### How built-in skills work

OpenClaw ships with premade skills (e.g., web search, file management). On each startup, the add-on:

1. Copies built-in skills from the image to `/config/.openclaw/skills/`
2. Creates a symlink from the image path back to persistent storage
3. On subsequent boots, only newer files are synced (existing files are preserved)

This means built-in skills survive image rebuilds, and any customizations you make to skill files are preserved.

### How user-installed skills work

By default, user-installed npm skills and global packages are **ephemeral** to keep Home Assistant backups small.

If you enable `persist_node_global`, the add-on redirects global npm installs to `/config/.node_global/` so dashboard-installed skills survive add-on rebuilds. The add-on also configures the pnpm global directory at `/config/.node_global/pnpm/` in that mode.

### Homebrew-installed tools

By default, Homebrew (Linuxbrew) and brew-installed CLI tools are **ephemeral** to keep Home Assistant backups small.

If you enable `persist_brew_tools`, the add-on:

1. Syncs the image's Homebrew install to `/config/.linuxbrew/`
2. Creates a symlink from `/home/linuxbrew/.linuxbrew/` to the persistent copy
3. On subsequent boots, only newer files are synced (user-installed packages are preserved)

This means `brew install` packages survive image rebuilds only when persistence is enabled.

---

## 8. Bundled Tools

The add-on image includes these tools, available in the terminal:

| Tool | Command | Notes |
|---|---|---|
| Git | `git` | Version control |
| Vim | `vim` | Text editor |
| Nano | `nano` | Text editor (beginner-friendly) |
| bat | `bat` (alias for `batcat`) | Syntax-highlighted `cat` |
| fd | `fd` (alias for `fdfind`) | Fast file finder |
| ripgrep | `rg` | Fast text search |
| curl | `curl` | HTTP client |
| jq | `jq` | JSON processor |
| Python 3 | `python3` | Scripting |
| Node.js 24 | `node` | JavaScript runtime |
| npm | `npm` | Node package manager |
| pnpm | `pnpm` | Fast Node package manager |
| Homebrew | `brew` | Package manager (optional — may not be available on all CPUs) |
| Chromium | `chromium` | Headless browser for automation |
| FFmpeg | `ffmpeg` / `ffprobe` | Used by OpenClaw for media: duration of Telegram voice and audio messages (OpenClaw 2026.10.10+), video dimensions, Control UI playback, video understanding, Opus voice notes from Google (Gemini) and MiniMax TTS (without FFmpeg OpenClaw falls back to the next TTS provider) |
| SSH | `ssh` | Remote access |
| oc-cleanup | `oc-cleanup` | Interactive disk space monitor & cache cleanup helper |
| oc-gateway | `oc-gateway status` / `oc-gateway restart` | Add-on-native gateway status/restart helper (`run.sh` supervised, no systemd) |
| oc-config | `oc-config list` / `oc-config restore <n>` | Inspect and roll back `openclaw.json` snapshots |
| oc-health | `oc-health check` / `oc-health show` / `oc-health once` | Diagnose, preview or publish the Home Assistant health sensors |

### 8a. Resource Profiles

Home Assistant runs on everything from a Raspberry Pi 3 to a large NUC, and Node.js sizes its heap against **total host memory**. Left alone, the gateway can grow until the OOM killer takes it — or Home Assistant itself — down.

`resource_profile` gives the gateway an explicit, logged memory budget.

| Profile | Selected when (auto) | Node heap limit |
|---|---|---|
| `low` | armv6/armv7, or under 2 GB RAM | 35% of RAM, clamped to 256-768 MB |
| `balanced` | 2-6 GB RAM | 45% of RAM, clamped to 768-2048 MB |
| `high` | over 6 GB RAM | none — Node's own default applies |

The resolved profile and heap limit are printed at startup and shown on the add-on landing page:

```
INFO: Resource profile: low (auto-detected); host: 1024 MB RAM, 4 CPU, armv7l
INFO: Node heap limit for OpenClaw: 358 MB (--max-old-space-size)
```

**`auto` never modifies `openclaw.json`.** It only sets add-on process limits, so updating the add-on can never silently change how your agents behave.

Selecting **`low` explicitly** additionally applies conservative OpenClaw defaults — currently `browser.enabled: false`, since Chromium is by far the heaviest optional component. This is only written for keys you have **not** already set yourself, and it is never re-applied: set `browser.enabled: true` in `openclaw.json` and it stays true.

**Other things that matter on small hardware**

- **Chromium** (browser automation) — the largest single consumer. Disable with `openclaw config set browser.enabled false`.
- **node-llama-cpp** (local memory/embeddings) — CPU- and RAM-heavy on ARM. Consider a remote embeddings provider instead.
- **`persist_node_global` / `persist_brew_tools`** — leave off unless needed; they add disk and backup weight.

> If the gateway starts hitting the heap ceiling (frequent restarts, `JavaScript heap out of memory` in the log), move up a profile — or reduce the workload. `sensor.openclaw_gateway_memory` (see [Health sensors](#6g-home-assistant-health-sensors)) makes this easy to watch over time.

### oc-cleanup

Run `oc-cleanup` from the add-on terminal to see an overview of disk usage and
selectively clear caches that accumulate over time:

```
$ oc-cleanup
```

The tool displays:

- **Disk usage** — total, used, available, and percentage for the overlay filesystem.
- **Cache sizes** — npm global cache, pnpm content store, OpenClaw data, Homebrew cellar, workspace, Python `__pycache__`, and `/tmp`.
- **Cleanup menu** — choose which caches to purge (npm, pnpm, pycache, tmp, all at once).

> **Note:** The add-on cannot prune Docker images directly. If disk space is
> critically low due to old Docker layers, SSH into the host and run
> `docker image prune -a` or `docker system prune`.

---

## 9. Updating & Backup

### Updating the add-on

Home Assistant checks for add-on updates automatically. When an update is available:

1. Go to **Settings → Add-ons → OpenClaw Assistant**
2. Click **Update**
3. The add-on will rebuild with the new image

**What happens during an update**:
- The container is destroyed and recreated from the new image
- Everything under `/config/` is preserved (config, skills, workspace, keys)
- Homebrew and npm global packages are preserved only if you explicitly enable `persist_brew_tools` / `persist_node_global`
- The OpenClaw binary is updated to the version in the new image

**Before an update that changes the bundled OpenClaw version** (the changelog says
so): stop the add-on and create an **encrypted** Home Assistant backup that includes
it, right before updating, in **Settings → System → Backups**, stored on this system or
on a network mount (the add-on cannot see copies that exist only in the cloud). Do not
download it or copy it elsewhere. The migration gate checks for this backup before it
changes anything, and restoring it is the only rollback; see the
[runbook](#upgrading-to-openclaw-202610-0594-full1--the-migration-gate).

### Checking your version

The add-on version is shown on the add-on page in Home Assistant. To check the OpenClaw version:

```sh
openclaw --version
```

### `openclaw update` is disabled

The add-on image pins the OpenClaw version. Moving to a newer OpenClaw release
line runs one-way database migrations, which the add-on performs itself after a
verified backup. Running `openclaw update` inside the add-on would bypass that
(and the next image update would replace it again), so every `openclaw` command
in the image goes through a small add-on wrapper that refuses `openclaw update`
(and `openclaw --update ...`), with every subcommand, also `update check-release`,
`update publish-app` and `update plugins` of OpenClaw 2026.12. Update the **add-on** in
Home Assistant instead.
OpenClaw's own automatic updates are disabled as well (`OPENCLAW_NO_AUTO_UPDATE=1`).

**OpenClaw 2026.12: "releases" and the launcher.** The updater of OpenClaw 2026.12
(openclaw/openclaw#203194) no longer replaces the installed package. It prepares each
version as a release in the state directory, `/config/.openclaw/git-install/releases/<id>/`,
with a launcher `git-install/openclaw-launcher.mjs` and a trial record, and writes the
launcher's path into a marker file `.openclaw-launcher` in the installed package (for a Git
checkout: `.git/openclaw-launcher`). The package's entry then hands every start over to
that launcher. An OpenClaw started that way would not be the one the image pins and
patches, and its state changes would bypass the migration gate. The add-on therefore:

- sets `OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1` for the gateway (`run.sh`), for every
  `openclaw` command (the wrapper) and for the gate's doctor and checks: with it the entry
  never hands over, so the image's OpenClaw runs whatever a marker says;
- keeps OpenClaw in its externally supervised mode (`OPENCLAW_SUPERVISOR_MODE=external`),
  in which OpenClaw refuses the update request of a client (the RPC `update.run`), its
  automatic update and its update command;
- ships `openclaw-install-owner.json` in the package (owner `container-image`, with the
  hint to update the add-on in Home Assistant): OpenClaw then treats the installation as
  managed by its host and answers an update request with that hint;
- treats a marker file in the package as a changed runtime and holds, like for a second
  `openclaw` (next paragraph); the image build fails if the installed package has one;
- warns at start when `/config/.openclaw/git-install` exists (it can only come from a use
  of the state outside the add-on, or from a bypassed check): the add-on does not run what
  the folder holds, it only takes disk space, and you can delete it.

One thing of the new updater stays: about a minute after every start the gateway runs
`openclaw update plugins` itself, as a child process that does not go through the wrapper
([OpenClaw 2026.12.3](#openclaw-2026123-0599-full1), "Plugin maintenance by the gateway").

The wrapper sits in every standard bin directory, so a plain
`npm install -g openclaw@...` inside the container fails (`EEXIST`) instead of
installing a second OpenClaw next to it. If one is forced in anyway (`--force`,
another prefix, an in-place replacement of the pinned package), the add-on
notices at start and before every gateway restart — another `openclaw` in a bin
directory, a second OpenClaw package, a package version that differs from the
image pin, or (OpenClaw 2026.12) a release-launcher marker in the package — and holds
instead of (re)starting OpenClaw. A CLI forced in that way
can still be run by hand or by an agent until then. Reinstall or rebuild the
add-on to recover.

### `openclaw doctor` only read-only

On OpenClaw 2026.8+ even a plain `openclaw doctor` migrates configuration and
state, without a backup. The wrapper therefore only lets read-only forms through
(`--lint`, `--json`, `--post-upgrade`, `--help`, e.g. `openclaw doctor --lint`).
A form with a writing option is refused whatever else it carries: `--fix`, `--repair`,
`--yes`, `--force`, `--generate-gateway-token`, `--allow-exec`, the `--state-sqlite` and
`--session-sqlite…` options and, from OpenClaw 2026.12, `--client-credentials` (it writes
client credentials).
To run doctor's repairs, use `oc-upgrade retry --doctor` and restart the add-on:
the migration gate checks for a recent encrypted Home Assistant backup, runs
`doctor --fix` twice and checks the result. For support-guided recovery,
`OC_ADDON_UNSAFE=1 openclaw …` bypasses the wrapper's checks (`openclaw update`
stays refused).

### `openclaw database` copy and restore commands are refused

OpenClaw 2026.11.10 and later (so the bundled 2026.12.27) have `openclaw database
migration-capture create|restore` and `openclaw database restore-session-dependencies`. The first writes a plaintext archive of
the state, its database images and `openclaw.json`; `restore` unpacks one, and
`restore-session-dependencies` rewrites the live state database. That is a copy with
secrets the add-on does not track, or a change outside its backup and migration steps, so
the wrapper refuses these three forms (exit code 2), also outside a HOLD. Back up with an
encrypted Home Assistant backup of the add-on instead. `openclaw database
migration-capture capabilities` only prints JSON and passes. `OC_ADDON_UNSAFE=1` bypasses
the refusal (support-guided recovery only). During a HOLD only the wrapper's read-only
allow-list passes, as before.

### `openclaw setup --terminal-path` is refused

OpenClaw 2026.12 adds `openclaw setup --terminal-path <launcher>`. It runs no setup: it
writes a PATH entry for a launcher that an OpenClaw app manages into the shell profile, so
that new shells find that launcher first. In the add-on the shell profile is under
`/config` and persists, and the entry would sit in front of the wrapper for the pinned
OpenClaw. The wrapper refuses this form (exit code 2: `openclaw setup --terminal-path is
disabled in this Home Assistant add-on. …`), also outside a HOLD; `openclaw setup` without
that option passes as before. `OC_ADDON_UNSAFE=1` bypasses the refusal (support-guided
recovery only).

### Upgrade checks and migration gate (`oc-upgrade`)

```sh
oc-upgrade check            # read-only inventory before an OpenClaw upgrade
oc-upgrade status           # hold reason, gate run, HA backup checked, gate options, marker, pending retry
oc-upgrade gate --dry-run   # read-only preview of what the migration gate would do
oc-upgrade retry            # continue after fixing a HOLD (then restart the add-on)
oc-upgrade log              # tail of the last gate run's doctor log (redacted)
oc-upgrade cleanup          # what the add-on deletes when: doctor captures and SQLite copies, leftovers of earlier versions (--apply: what is due now)
```

`oc-upgrade status` also shows the gate options (cleanup hours, backup age), the
backup the last gate run checked, the doctor captures, doctor's pre-migration SQLite
copies, pre-repair cron backups, pre-repair recovery directories and pre-repair SQLite
snapshots, the credential archives OpenClaw kept after importing them (`*.migrated*`, kept,
delete them by hand), the gate's Skill Workshop exports, what the own state upgrade of a
gateway start of OpenClaw 2026.11.10 to 2026.11.13 left
([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)), and copies that earlier add-on versions left: gate archives in `/share/openclaw-upgrade/` and rehearsal exports in
`/share/openclaw-rehearsal/` (`encrypted`, or `PLAINTEXT` for unencrypted ones), and the
2026.7 pre-upgrade archives in `/config/.openclaw/upgrade-backups/` (`PLAINTEXT`). Apart
from the credential archives the add-on deletes these by itself (doctor's captures and
copies: those a gate run made; see [Automatic deletion](#automatic-deletion-gate_cleanup_hours)).
`oc-upgrade gate --dry-run` (and the readiness section of `oc-upgrade check` when a
migration is pending) runs the backup check, read-only, and names the rollback point.

`oc-upgrade check` only reads. It prints versions, database schema versions,
leftovers from OpenClaw versions before June 2026, model wildcards, enabled official
plugins the bundled OpenClaw does not load (a `WARN`; with the bundled 2026.12.27 `@openclaw/codex`
below 2026.11.5-beta.1) and free space — file names, sizes and versions only, never tokens. Exit codes: `0`
nothing to note, `4` notes (items the next OpenClaw upgrade handles), `2`
possible bridge case (an old database with data that was never imported — do not
upgrade, ask first), `3` the state was written by a newer OpenClaw than this image
ships. It also lists agent databases outside the configured agents (orphan or held, see
[HOLD codes added for the OpenClaw 2026.10.10 line](#hold-codes-added-for-the-openclaw-20261010-line)).

`oc-upgrade plugins-sync` is internal: the add-on runs it at start (see
[Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).

### Upgrading to OpenClaw 2026.10 (`0.5.94-full1`) — the migration gate

OpenClaw 2026.9.7+ refuses to start on 2026.7 state (exit code 78) until
`openclaw doctor --fix` has migrated it, and doctor's model-route repair can
damage a 2026.7 configuration (for example, an `openai-codex/*` wildcard makes it
replace the primary model). OpenClaw 2026.10 doctor additionally refuses settings
and files from before July 2026 that 2026.9 still converted. The add-on therefore
runs a **migration gate** once, before the first 2026.10 gateway start. Its log
lines start with `[gate]` and are numbered `1/8` … `8/8`.

**OpenClaw 2026.12.27 (this add-on version, `0.5.99-full14`).** The image now bundles OpenClaw 2026.12.27
instead of 2026.12.25 (`0.5.99-full13`; 2026.12.26 was skipped), with the same database schemas (state 42,
agent 48): nothing changes one-way in the databases. A rollback is still only the encrypted Home Assistant
backup made right before the update. The gate runs its short form once (mode `bump`). The start script, the
gate and the wrapper are those of `0.5.99-full13`, and the four patches stay. If a client of yours calls
`sessions_create` over `/tools/invoke`, allow it before the update. Update from `0.5.99-full13` with the
runbook in [OpenClaw 2026.12.27](#openclaw-20261227-0599-full14); `0.5.99-full12` can go straight to
`0.5.99-full14` with the same runbook (rehearsed too).

`0.5.99-full13` bundled OpenClaw 2026.12.25
instead of 2026.12.24 (`0.5.99-full12`), with the same database schemas (state 42, agent 48): nothing
changes one-way in the databases. A rollback is still only the encrypted Home Assistant backup made right
before the update. The gate runs its short form once (mode `bump`). The start script, the gate and the
wrapper are those of `0.5.99-full12`, and the four patches stay. Update from `0.5.99-full12` with the
runbook in [OpenClaw 2026.12.25](#openclaw-20261225-0599-full13); `0.5.99-full11` can go straight to
`0.5.99-full13` with the same runbook (rehearsed too).

`0.5.99-full12` bundled OpenClaw 2026.12.24
instead of 2026.12.22 (`0.5.99-full11`; 2026.12.23 was skipped), with the same database schemas (state
42, agent 48): nothing changes one-way in the databases. A rollback is still only the encrypted Home
Assistant backup made right before the update. The gate runs its short form once (mode `bump`). The four
patches stay; the start script fixes the proxy shim behind `http_proxy`, and the gate's warning about
plugin install leftovers names OpenClaw's new cleanup of them. Update from `0.5.99-full11` with the
runbook in [OpenClaw 2026.12.24](#openclaw-20261224-0599-full12); from `0.5.99-full10` or `0.5.99-full9`
the same runbook applies with that version (and its OpenClaw) in steps 1, 3 and 5.

`0.5.99-full11` bundled OpenClaw 2026.12.22
instead of 2026.12.21 (`0.5.99-full10`), with the same database schemas (state 42, agent 48): nothing
changes one-way in the databases. A rollback is still only the encrypted Home Assistant backup made right
before the update. The gate runs its short form once (mode `bump`). The start script, the gate and the
wrapper are those of `0.5.99-full10`, and the four patches stay. Update from `0.5.99-full10` with the
runbook in [OpenClaw 2026.12.22](#openclaw-20261222-0599-full11); from `0.5.99-full9` the same runbook
applies with that version (and 2026.12.19) in steps 1, 3 and 5, and the changes of 2026.12.21
([OpenClaw 2026.12.21](#openclaw-20261221-0599-full10): Dreaming retired, no more memory quarantine)
come with it.

`0.5.99-full10` bundled OpenClaw 2026.12.21
instead of 2026.12.19 (`0.5.99-full9`; 2026.12.20 was skipped, its changes come with 2026.12.21), with the
same database schemas (state 42, agent 48): nothing changes one-way in the databases. A rollback is still
only the encrypted Home Assistant backup made right before the update. The gate runs its short form once
(mode `bump`). The start script, the gate and the wrapper are those of `0.5.99-full9`; the Telegram patch
for long voice replies is rewritten for OpenClaw's new media sending. OpenClaw retires Dreaming (no
more promotion of short-term memories into `MEMORY.md` or `USER.md`). Update from `0.5.99-full9` with the
runbook in [OpenClaw 2026.12.21](#openclaw-20261221-0599-full10); from `0.5.99-full8` or `0.5.99-full7`
the same runbook applies with that version (and its OpenClaw) in steps 1, 3 and 5.

`0.5.99-full9` bundled OpenClaw 2026.12.19
instead of 2026.12.18 (`0.5.99-full8`), with the same database schemas (state 42, agent 48): nothing
changes one-way in the databases. A rollback is still only the encrypted Home Assistant backup made
right before the update: after the first start OpenClaw has written `openclaw.json`, and both the
state guard of the older image and the older OpenClaw itself refuse a config last written by a newer
OpenClaw. The gate runs its short form once (mode `bump`). The start script, the gate and the wrapper
are those of `0.5.99-full8`. Update from `0.5.99-full8` with the runbook in
[OpenClaw 2026.12.19](#openclaw-20261219-0599-full9). From `0.5.99-full7` the same runbook applies
with that version (and 2026.12.17) in steps 1, 3 and 5, and the changes of 2026.12.18 described in
[OpenClaw 2026.12.18](#openclaw-20261218-0599-full8) come with it. From `0.5.99-full6` the same
runbook applies with that version (and 2026.12.16) in steps 1, 3 and 5;
from `0.5.99-full5` or `0.5.99-full4` the runbook of `0.5.99-full6` applies with `0.5.99-full9` in
step 4 and ends on 2026.12.19.

`0.5.99-full8` bundled OpenClaw 2026.12.18
instead of 2026.12.17 (`0.5.99-full7`), with the same database schemas (state 42, agent 48): nothing
changes one-way in the databases. A rollback is still only the encrypted Home Assistant backup made
right before the update: after the first start OpenClaw has written `openclaw.json`, and both the
state guard of `0.5.99-full7` and OpenClaw 2026.12.17 itself refuse a config last written by
2026.12.18 ([OpenClaw 2026.12.18](#openclaw-20261218-0599-full8)).

`0.5.99-full7` bundled OpenClaw 2026.12.17
instead of 2026.12.16 (`0.5.99-full6`), with the same database schemas (state 42, agent 48): nothing
changes one-way in the databases. A rollback is still only the encrypted Home Assistant backup made
right before the update: after the first start OpenClaw has written `openclaw.json`, and both the
state guard of `0.5.99-full6` and OpenClaw 2026.12.16 itself refuse a config last written by
2026.12.17. The gate runs its short form once (mode `bump`). New in the add-on: the landing page
and `oc-config gateway-token` resolve a gateway token stored as a `${VAR}` or env SecretRef
reference. Update from `0.5.99-full6` with the runbook in
[OpenClaw 2026.12.17](#openclaw-20261217-0599-full7); from `0.5.99-full5` or `0.5.99-full4` the
runbook of `0.5.99-full6` applies with `0.5.99-full7` in step 4 and ends on 2026.12.17.

`0.5.99-full6` bundled OpenClaw 2026.12.16
instead of 2026.12.14 (`0.5.99-full5`; 2026.12.15 was skipped). 2026.12.15 adds the agent schema
step 48 (tables for trajectory archives) and 2026.12.16 keeps it: agent 47 → 48, state stays 42.
The agent databases themselves would still be readable for 2026.12.14 (the migration keeps the
minimum reader recorded in them, at most 45), but the gate of `0.5.99-full5` stops with the HOLD
`newer-state` on them, and OpenClaw 2026.12.14 also refuses to start its gateway on a config last
written by 2026.12.16, so this update is one-way: the only way back is the encrypted Home
Assistant backup you make right before it. The gate runs its short form once (mode `bump`). New in the add-on: `oc-upgrade status` lists old
OpenClaw config backups that still hold keys in plain text (it deletes nothing). Update from
`0.5.99-full5` with the runbook in [OpenClaw 2026.12.16](#openclaw-20261216-0599-full6); from
`0.5.99-full4` (also on schemas 42/47) the same runbook applies with that version in steps 1,
3 and 5.

`0.5.99-full5` bundled OpenClaw 2026.12.14
instead of 2026.12.10 (`0.5.99-full4`; 2026.12.11, which that version was first prepared with,
and 2026.12.12 and 2026.12.13 were skipped), with the same database schemas (state 42, agent 47):
from `0.5.99-full4` nothing changed one-way. New by default since OpenClaw 2026.12.12: idle
compaction of large sessions (it cannot write `MEMORY.md` or `USER.md`). From `0.5.99-full3`,
`0.5.99-full2` or `0.5.99-full1` the runbook in [OpenClaw 2026.12.10](#openclaw-20261210-0599-full4)
applies unchanged (the databases change one-way there) and now ends on 2026.12.27 (schemas 42/48).

`0.5.99-full4` bundled OpenClaw 2026.12.10
instead of 2026.12.5 (`0.5.99-full3`; 2026.12.6 to 2026.12.9 were skipped). 2026.12.6 and 2026.12.9 changed the
database schemas again, and 2026.12.10 keeps them: state 41 → 42, agent 43 → 47, one-way. OpenClaw
2026.12.5 and older refuse the migrated databases, so the only way back is the encrypted Home
Assistant backup you make right before the update. The gate runs its short form once (mode
`bump`), as for every update on the 2026.12 line, and this time doctor saves plaintext
pre-migration copies of the databases, which the gate deletes after `gate_cleanup_hours`.
New in the add-on: the gate warns when no command owner is configured. Changed in OpenClaw
2026.12.9: automations without a recorded inference account are no longer refused; they choose
their account like a chat turn (details in the section linked below). Update from
`0.5.99-full3`, `0.5.99-full2` or `0.5.99-full1` with the runbook in
[OpenClaw 2026.12.10](#openclaw-20261210-0599-full4). From `0.5.94-full8` and earlier, the
change of release line that `0.5.99-full1` made applies unchanged, and the runbooks below now
end on 2026.12.27 (with the schemas 42/48).

`0.5.99-full3` bundled OpenClaw 2026.12.5 instead of 2026.12.4 (`0.5.99-full2`), with the same
database schemas (state 41, agent 43).

`0.5.99-full2` bundled OpenClaw 2026.12.4 instead of 2026.12.3 (`0.5.99-full1`), with the same
database schemas.

`0.5.99-full1` bundled OpenClaw 2026.12.3
instead of 2026.11.13 (`0.5.94-full8`; `0.5.94-full7` had 2026.11.11, `0.5.94-full6` 2026.11.4).
2026.12.3 is the third release of the 2026.12 line (2026.12.1 and 2026.12.2 were skipped),
which OpenClaw cut from its main line: a change of release line. From `0.5.94-full8` and `0.5.94-full7` the
databases change state 40 → 41 and agent 42 → 43 (from `0.5.94-full6`: state 22 → 41, agent
27 → 43; from 2026.10.4: state 20 → 41, agent 24 → 43), one-way: OpenClaw 2026.11.13 refuses
the newer schemas, so the only way back is the encrypted Home Assistant backup. OpenClaw
2026.12 has an updater of its own, which the add-on keeps out
([`openclaw update` is disabled](#openclaw-update-is-disabled)); its gateway start migrates
an outdated state on the live files, and the gate holds before any start that would do so
([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later));
and the running gateway maintains its plugins itself after every start. An agent without a
configured model no longer gets one picked, cron jobs get an owner, and two features are on
by default. 2026.12.3 keeps the fix for the security advisory GHSA-pw3x-g8v8-fvj2 with the
same rules (see [Delegated changes](#delegated-changes-openclaw-2026114-ghsa-pw3x-g8v8-fvj2))
and rejects ambiguous capability-scoped gateway request paths itself
(openclaw/openclaw#190863). The behaviour changes and the gate's new checks are in
[OpenClaw 2026.12.3](#openclaw-2026123-0599-full1). Update from `0.5.94-full8` or
`0.5.94-full7` with the first runbook below; `0.5.94-full6` and `0.5.94-full1` …
`0.5.94-full4` update straight to the current version (`0.5.99-full14`) with theirs; never install `0.5.94-full5`
(OpenClaw 2026.11.3, affected by the advisory). The version number follows the upstream
wrapper's numbering again (`0.5.99`), so it jumps from `0.5.94-full8` to `0.5.99-full1`.

`0.5.94-full8` bundled OpenClaw 2026.11.13, the fourth release of the 2026.11.10 line
(2026.11.12 was skipped; `0.5.94-full7` bundled 2026.11.11), a release
line of its own that OpenClaw branched from its main line on 2026-11-16. It is not the
successor of 2026.11.8 or 2026.11.9 (`0.5.94-full7` was first prepared with 2026.11.8,
which was never shipped). It carried the fixes of
2026.11.4 as forward-ports, not as the same commits. From `0.5.94-full6` to that line the
databases changed state 22 → 40 and agent 27 → 42, one-way. Its gateway start could
upgrade the state by itself, by copy and swap.

`0.5.94-full6` bundled OpenClaw 2026.11.4, the maintenance release of the 2026.11.3 line
with the fix for GHSA-pw3x-g8v8-fvj2 (openclaw/openclaw#196984) and the same database
schemas as 2026.11.3 (from 2026.10.4: state 20 → 22, agent 24 → 27). For the 2026.10.10 line
the gate has more checks, switched on by the bundled OpenClaw version: the pre-July-2026 runtime files that OpenClaw 2026.10.5 and later
refuse ("Pre-July-2026 leftovers" below), the agent stores the gateway of the 2026.10.10
line does not open (kept from a finished or pending deletion while the agent is not
configured; no longer part of the schema check), invalid heartbeat windows (the doctor of
2026.11.1 and later keeps them and then stops), the new codes in
[HOLD codes added for the OpenClaw 2026.10.10 line](#hold-codes-added-for-the-openclaw-20261010-line),
the export of [Skill Workshop proposals](#skill-workshop-proposals-openclaw-20261010), a
report of [cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)
(with one automatic `openclaw.json` fixup for providers whose literal key doctor stores as a login;
from 2026.11.2 OpenClaw's doctor records the account of a job whose own model is on a stored
login itself), the [memory search credentials and model output caps](#memory-search-credentials-and-output-caps-openclaw-2026113)
that change with 2026.11.3 (also in 2026.11.4 and later), the
[delegated changes](#delegated-changes-openclaw-2026114-ghsa-pw3x-g8v8-fvj2) setting of
2026.11.4, and, after the gate, the [official plugin update](#official-plugins-follow-openclaws-version).
Read the [known limits](#known-limits-with-openclaw-20261010-to-2026123) of that line
before you update. With OpenClaw 2026.10.4 (an image built with
`--build-arg OPENCLAW_VERSION=2026.10.4`) the gate works as before, except for the
foreign-key check in the precheck, the deletion of doctor's SQLite copies, pre-repair
cron backups and pre-repair recovery directories ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)), the official plugins (an
information line in the precheck, a line in `oc-upgrade status` and the
[update after the gate](#official-plugins-follow-openclaws-version)), agent databases
outside the configured agents (a store that OpenClaw keeps from a deleted agent is only
listed instead of holding with `orphan-agent-db`, a configured agent whose store is kept
that way holds with `agent-db-held`, the `orphan-agent-db` reason is reworded, and an
orphan store below the target is part of `quick_check` and the foreign-key check, so a
damaged one holds with `sqlite-corrupt` or `sqlite-fk-violation`; see
[HOLD codes added for the OpenClaw 2026.10.10 line](#hold-codes-added-for-the-openclaw-20261010-line)),
the reports added after the rehearsal (the precheck line for a store registered for an
agent that `openclaw.json` does not configure, plugin install leftovers, what doctor did
with orphan stores, databases OpenClaw set aside and plugin captures in `oc-upgrade
status`, the `no-network` reason, the stop of a stopped doctor's npm processes), the
log redaction rules and a few reworded messages (the changelog marks their entries "with
every OpenClaw version").

**Rule for backups:** no plaintext secrets in archives or backups. Home Assistant
backups stay inside the Home Assistant backup system and are encrypted. The add-on's
data holds tokens, OAuth logins and API keys, so the only backup step below is an
encrypted Home Assistant backup, and restoring it is the only rollback: the gate
writes no archive of its own, and the add-on keeps no copy of the state outside the
Home Assistant backup system.

**Runbook from `0.5.94-full8` (OpenClaw 2026.11.13) to `0.5.99-full1` or later (OpenClaw
2026.12.3 or later).** The add-on store now offers `0.5.99-full14` (OpenClaw 2026.12.27); the
steps are the same, and the gate's lines name 2026.12.27. The gate runs its shorter form (mode `bump`: precheck with the backup check,
cleanup, doctor twice, postconditions), and the databases change one-way (state 40 → 41,
agent 42 → 43; to `0.5.99-full4` or `0.5.99-full5`: state 40 → 42, agent 42 → 47; to `0.5.99-full6` to `0.5.99-full14`: state 40 → 42, agent 42 → 48). Read "From 2026.11.13 to 2026.12.3" in
[OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) first. An installation on `0.5.94-full7`
(OpenClaw 2026.11.11, the same schemas) follows the same steps with `0.5.94-full7` in
steps 1 and 3, and also reads "From 2026.11.11 to 2026.11.13" there.

1. On `0.5.94-full8`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.11.13 (…)`. Exit code `2` or `3`: do not update, ask first. This check
   does not know the checks of the 2026.12 line yet; they run in its precheck, before anything is
   written. Look whether your agents have a primary model (Control UI, Settings, Models;
   `agents.defaults.model` in `openclaw.json`): without one, OpenClaw 2026.12 picks none ("No
   model is picked for you" in that section).
2. Turn auto-update off and pause automatic backups for the window (step 2 of the runbook
   from `0.5.93-full2` below).
3. Stop the add-on and create the encrypted Home Assistant backup (step 3 below), holding
   `0.5.94-full8` and younger than `gate_backup_max_age_hours`; a partial backup with only
   this add-on is enough. Keep it: OpenClaw 2026.11.13 cannot open the migrated state, so
   restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full14` (reload the store; the number jumps
   from `0.5.94-full8`), then update with the add-on still stopped, start it and leave the
   log open (step 4 below).
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.94-full8)`. Possible new precheck lines: `WARN [gate] 1/8 model selection: N agent(s)
   have no primary model configured …` and `1/8 info: OpenClaw 2026.12.27 turns on what this
   config does not set: …`; neither stops the migration. The doctor pass lines count the
   copies doctor saved (`… full pre-migration SQLite copy by doctor …`); they are deleted
   with the run. The postconditions line names `no gateway-start upgrade pending`. The end
   of the run can repeat doctor's notes on automations (`doctor paused automation <id> …`,
   a `WARN`; `doctor saved the creator's profile as the owner of N automation(s) …`).
   Success ends with `[gate] done: MIGRATED 2026.12.27 …`; then the add-on brings the
   official plugins to 2026.12.27 (`INFO: Official plugins match OpenClaw 2026.12.27: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.27).`) and the gateway starts.
6. If the gate holds: a hard code needs its fix; an acceptable code only after you have
   read its reason (`oc-upgrade status`). `pc-startup-upgrade` and the `startup-upgrade-*`
   codes: see
   [State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later).
   A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). A few minutes after the start the gateway's own
   plugin maintenance can restart the Telegram account once ("Plugin maintenance by the
   gateway"). Then check a chat with each agent (its model answers), `openclaw automations
   list` and the Automations page for a paused job, the next scheduled run, Telegram with a
   text and a voice message, memory search, MCP, and the Control UI on every device you use
   it on.
8. Decide on the two features that are on by default now: to turn one off, `openclaw
   config set agents.defaults.promptCacheKeepWarm false` and `openclaw config set
   gateway.controlUi.experimental.templates false` ("Two features are on unless the
   configuration says `false`").
9. Keep the encrypted Home Assistant backup until you are sure (step 6 below).

**Runbook from `0.5.94-full6` (OpenClaw 2026.11.4) to `0.5.99-full1` or later (OpenClaw
2026.12.3 or later).** The gate runs its shorter update form (mode `bump`); the databases change
one-way (state 22 → 41, agent 27 → 43; to `0.5.99-full4` or `0.5.99-full5`: 22 → 42, 27 → 47; to `0.5.99-full6` to `0.5.99-full14`: 22 → 42, 27 → 48). Steps 2–4 and 9 follow steps 2–4 and 6 of the
runbook from `0.5.93-full2` below. Read all of [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) first: it lists
what changes for you across both release lines and which defaults the add-on leaves as
OpenClaw sets them. This path was rehearsed with OpenClaw 2026.11.11 and 2026.11.13 as the
target, not with 2026.12.2 to 2026.12.27: the log lines below are from those rehearsals, with
the version replaced. Steps 5, 7 and 8 of the runbook above apply as well.

1. On `0.5.94-full6`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.11.4 (…)`. Exit code `2` or `3`: do not update, ask first. This check
   does not know the checks of the 2026.12 line yet; they run in its precheck, before anything is
   written. The Control UI needs the same browsers as with 2026.11.4
   ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).
2. Turn auto-update off and pause automatic backups (step 2 below).
3. Stop the add-on and create the encrypted Home Assistant backup (step 3 below), holding
   `0.5.94-full6`; a partial backup with only this add-on is enough. Keep it: it is the
   only rollback.
4. Check that the add-on store offers `0.5.99-full14` (reload the store), then update with
   the add-on still stopped, start it and leave the log open (step 4 below).
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.94-full6)`. Possible precheck lines: `1/8 info: heartbeat (…): OpenClaw
   2026.12.27 retires the heartbeat settings; …` (doctor turns them into cron jobs), and a
   `WARN` that ends `… the gate then holds with doctor-cron-partition …` if the default cron
   store cannot be recorded automatically
   ([Default cron partition](#default-cron-partition)), and `WARN [gate] 1/8 model providers: …`
   for model rows of `openclaw.json` without an API, which stop working after the update
   until you set it ([OpenClaw 2026.12.3](#openclaw-2026123-0599-full1), "Model rows
   without an API"). The doctor pass lines can count
   pre-repair SQLite snapshots (`… pre-repair SQLite snapshot (auth profile, ACP, exec
   approvals or gateway token migration) by doctor …`); they are deleted with the run. A pass
   line can also say `… doctor finished, but a handle kept it running, so it stopped itself
   with SIGTERM 10 s later (rc -15, OpenClaw's settled-exit watchdog); its outro says exit 0`:
   information, the run goes on. The postconditions line names `no gateway-start upgrade
   pending`. Success ends with `[gate] done: MIGRATED 2026.12.27 …`, then the gateway starts;
   the plugin step brings `@openclaw/codex`, `@openclaw/acpx` and the Brave plugin to
   2026.12.27 (`INFO: Official plugins match OpenClaw 2026.12.27: @openclaw/acpx …,
   @openclaw/codex …` and `INFO: Brave web-search plugin ensured (@2026.12.27).`).
   2026.12.27 does not load the Codex plugin of 2026.11.4 (minimum 2026.11.5-beta.1). The
   gate's doctor updates it; if it cannot (npm unreachable, or `no-network` accepted), the
   gate holds before the gateway starts, with `doctor-plugin-load` or, when doctor only
   defers Codex's data upgrade, with `doctor-warnings` at the last pass: make the npm registry
   reachable, then `oc-upgrade retry`. Only after a passed gate can the plugin step's `WARN`
   say that it is unavailable until it is updated
   ([Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).
   Read the `WARN` and `info` lines of the run as in the runbook below.
6. If the gate holds: a hard code needs its fix; an acceptable code only after you have
   read its reason (`oc-upgrade status`). `doctor-cron-partition` and `pc-cron-partition`:
   see [Default cron partition](#default-cron-partition). `pc-startup-upgrade` and the
   `startup-upgrade-*` codes: see
   [State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later).
7. Check `oc-upgrade status` (also the lines `Doctor pre-repair SQLite snapshots …` and
   `Credential archives OpenClaw kept …`, see
   [Automatic deletion](#automatic-deletion-gate_cleanup_hours); there must be no
   `OpenClaw state-upgrade leftovers` line), that the gateway is up (add-on log, add-on
   page) and that OpenClaw's own log (`openclaw logs`) shows no `Migrated … in place from
   schema …` line, the Control UI on every device you use it on (for example a tablet;
   pair a browser again if it asks), Telegram with a text and a voice message, memory search, MCP, and the next
   cron run, including the jobs doctor made from the heartbeat (one per agent;
   `openclaw automations list`). They have no fallbacks of their own, so they run on the
   agent's model chain as a cron chain: a fallback on a stored login stops them, and
   OpenClaw sends a failure notice from the first such run. The add-on does not change these
   jobs. Give each of them fallbacks that need no stored login, like your other cron jobs:
   `openclaw automations edit <id> --fallbacks <list>`, for example `google/<model>` when
   that provider's key is in `models.providers.google.apiKey`, or `--fallbacks ""` for none
   (see [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).
8. Decide on the three defaults the 2026.11.10 line changed
   ([OpenClaw 2026.12.3](#openclaw-2026123-0599-full1)): `tools.exec.applyPatch.workspaceOnly`
   (set it to `true` to keep `apply_patch` inside the workspace, as with 2026.11.4),
   `gateway.controlUi.experimental.customPlugins` (set it to `false` to keep plugins' own
   Control UI code off) and `session.maintenance.coldStorage.enabled` (on: chats inactive
   for 30 days move into cold archives, which are required history and part of your
   encrypted backup; the add-on keeps it on), and on the two features 2026.12 turns on
   (step 8 of the runbook above).
9. Keep the encrypted Home Assistant backup until you are sure (step 6 below): restoring it
   is the rollback to `0.5.94-full6`
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).

**Runbook from `0.5.94-full1` … `0.5.94-full4` (OpenClaw 2026.10.4) to `0.5.99-full1`
or later (OpenClaw 2026.12.3 or later).** Skip `0.5.94-full5`; no version is needed in between. The
gate runs its shorter update form (mode `bump`); the databases change one-way (state 20 →
41, agent 24 → 43; to `0.5.99-full4` or `0.5.99-full5`: 20 → 42, 24 → 47; to `0.5.99-full6` to `0.5.99-full14`: 20 → 42, 24 → 48). Steps 2–4 and 6 are those of the runbook from `0.5.93-full2` below.
Read [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) too. This path was rehearsed with
OpenClaw 2026.11.4 as the target (`0.5.94-full6`), not with the 2026.12 line; the steps of the two
runbooks above for the later lines apply as well. An installation that runs
`0.5.94-full5` (OpenClaw 2026.11.3) updates with the same steps. The gate's backup check
refuses only a backup that already holds `0.5.99-full14` and accepts any other version
inside `gate_backup_max_age_hours`, so create the backup on the version you run right
before the update and check that the precheck line names it.

1. On the version you run now: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.10.4 (…)`. Exit code `2` or `3`: do not update, ask first. This
   check does not know the checks of the new version yet; they run in its precheck,
   before anything is written ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).
   Check the browsers and devices you open the Control UI with: OpenClaw 2026.12.3 needs
   Safari 26.2+, Chrome 147+ or Firefox 150+, and in apps Android System WebView 147+ or
   iOS/iPadOS 26.2+ (same section).
2. Turn auto-update off and pause automatic backups (step 2 below).
3. Stop the add-on and create the encrypted Home Assistant backup (step 3 below). It must
   hold the add-on version you update from, for example `0.5.94-full4`. If your automatic
   backups leave this add-on out (for its size), create it by hand: a partial backup with
   only this add-on is enough for the gate's check and for the rollback.
4. Update with the add-on still stopped, start it and leave the log open (step 4 below).
5. The precheck line names
   `HA backup ok ('<name>', … old, encrypted, add-on 0.5.94-full4)` (the version you
   update from). If an enabled cron job uses a provider whose literal key doctor would
   store as a login, the precheck also says `1/8 config fixup: will set
   models.providers.<p>.auth = "api-key" …`, and the gate writes it before doctor pass 1
   (`[gate] 4/8 config fixup: …`; see
   [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).
   Success ends with `[gate] done: MIGRATED 2026.12.27 …`, then the gateway starts. Read
   the `WARN` lines of the run (for example cron jobs that stop at a fallback, Skill
   Workshop proposals, agents whose memory search loses the shared credentials, a
   standing approval of delegated changes) and its
   `info` lines (cron jobs doctor binds to their stored login, model rows without
   `maxTokens`); `oc-upgrade status` repeats the cron lines. From the first gateway
   start OpenClaw's own log (`openclaw logs` in the terminal, or the Control UI's Logs
   page; not the add-on log) can show `cron: automation has no recorded inference account;
   run openclaw doctor --fix …`, with 2026.12.3 only for cron jobs whose own model is on a
   stored login or on a key variable that is missing for the gateway, see
   [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010).
   Then test the Control UI
   (if a browser asks for pairing: `openclaw devices list`, `openclaw devices approve
   <id>`), Telegram, your models, memory search, MCP and cron jobs, and give the jobs
   doctor made from the heartbeat fallbacks without a stored login (step 7 of the runbook
   above).
6. Keep the encrypted Home Assistant backup until you are sure (step 6 below): restoring
   it is the rollback ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).

**Coming from `0.5.94-full1`, `0.5.94-full2` or `0.5.94-full3`.** Follow the runbook
above: the update to `0.5.99-full14` changes the OpenClaw version (2026.10.4 → 2026.12.27), so the gate
runs, with the backup check (step 3). There is nothing to set: the archive options of
0.5.94-full2 no longer exist (the Supervisor ignores a stored value with a warning).
The add-on deletes what these versions left, each `gate_cleanup_hours` after its own
time, so at once if that was longer ago: the gate archive in
`/share/openclaw-upgrade/<run>/` (plaintext with full1, encrypted with full2) and that
run's doctor captures after the run ended (or after a hold that followed it was
cleared), rehearsal exports in `/share/openclaw-rehearsal/` after they were written,
and the plaintext 2026.7 archives in `/config/.openclaw/upgrade-backups/` after the
2026.10 migration completed. A return to OpenClaw 2026.7.35 is only possible with the
Home Assistant backup of `0.5.93-full2`. If a full2 gate wrote an encrypted archive and
you have no encrypted Home Assistant backup from before that migration, keep the full2
private key until that archive is deleted (`oc-upgrade cleanup` shows when; never with
`gate_cleanup_hours: 0`); otherwise the key pair is no longer needed. If you downloaded
a backup for the full1 update, delete that copy, and delete unencrypted backups of this
add-on in **Settings → System → Backups** (the gate names up to three in a `WARN` at
its next run and counts the rest).

**Runbook from `0.5.93-full2` (OpenClaw 2026.7.35)** to `0.5.94-full3` or later (the full
migration gate; to `0.5.99-full14` it ends with `MIGRATED 2026.12.27`; not rehearsed with
the 2026.12 line)

1. On `0.5.93-full2`: `oc-upgrade check` → exit code `0` or `4`, and
   `startup-migrations checkpoint: 2026.7.35`. Exit code `2` or `3`: do not update, ask first.
   Optionally list pre-July-2026 leftovers that 2026.10 refuses (read-only):
   `ls -la /config/.openclaw/cron /config/.openclaw/cron/runs /config/.openclaw/delivery-queue /config/.openclaw/session-delivery-queue /config/.openclaw/credentials/auth-profiles /config/.openclaw/plugins/installs.json /config/.openclaw/device-pair-notify.json 2>/dev/null`
   (missing paths are fine; the gate handles what it finds, see "What the gate does").
2. Turn **auto-update off** for the add-on and pause automatic Home Assistant
   backups for the window (a backup taken mid-migration is not a rollback point).
3. **Stop the add-on** and create an **encrypted** Home Assistant backup that
   includes it, right before the update: **Settings → System → Backups**, a full
   backup or a partial one with this add-on, stored on this system or on a network
   mount, with encryption on (the backup encryption key; you need it for a
   restore). This is the only backup step: **do not download the backup, do not copy
   it to other machines, do not create unencrypted backups** (`ha backups new` without
   `--password` creates one). The gate checks this backup through the Supervisor API
   before it changes anything: it must contain this add-on, be encrypted in every
   location, be at most `gate_backup_max_age_hours` (default 24) old, and hold the
   add-on version you update from. Copies that exist only in the cloud (Home Assistant
   Cloud, Google Drive and similar) are not visible to the add-on. Without such a
   backup the gate holds with `ha-backup-missing` (see
   [Backup HOLD codes](#backup-hold-codes)). Plan 1–3 hours.
4. Update to the current version with the add-on still stopped. `glm_thinking_levels` is
   on by default: a GLM model with the `qwen-chat-template` thinking format then gets
   thinking levels (see [GLM thinking levels](#glm-thinking-levels-option-glm_thinking_levels);
   check your GLM server first). To keep on/off only, turn it off now in the add-on's
   **Configuration** tab. Start the add-on. Leave the log open. While the gate runs
   the add-on page is not available yet; **do not stop the add-on while
   `[gate] … doctor pass … running` is shown** (it would resume once on the next
   start, but it costs time). A doctor pass that was stopped keeps OpenClaw's plugin
   lifecycle lease until it expires, 5 minutes after its last heartbeat: the resumed
   doctor (or `oc-upgrade retry --doctor`) first prints `Waiting for plugin lifecycle
   lease … held by …` and waits for it (up to 10 minutes); that is no hang. The gate also
   stops the npm processes the stopped doctor had started.
5. The precheck line names
   `HA backup ok ('<name>', … old, encrypted, add-on 0.5.93-full2)`. Success ends with
   `[gate] done: MIGRATED <bundled OpenClaw version> …` (2026.10.4 up to `0.5.94-full4`,
   2026.11.3 in `0.5.94-full5`, 2026.11.4 in `0.5.94-full6`, 2026.11.11 in `0.5.94-full7`,
   2026.11.13 in `0.5.94-full8`, 2026.12.3 in `0.5.99-full1`, 2026.12.4 in `0.5.99-full2`, 2026.12.5 in `0.5.99-full3`, 2026.12.10 in `0.5.99-full4`, 2026.12.14 in `0.5.99-full5`, 2026.12.16 in `0.5.99-full6`, 2026.12.17 in `0.5.99-full7`, 2026.12.18 in `0.5.99-full8`, 2026.12.19 in `0.5.99-full9`, 2026.12.21 in `0.5.99-full10`, 2026.12.22 in `0.5.99-full11`, 2026.12.24 in `0.5.99-full12`, 2026.12.25 in `0.5.99-full13`, 2026.12.27 from `0.5.99-full14`),
   then the gateway starts.
   Pair each browser once (`openclaw devices list`, `openclaw devices approve <id>`),
   then test Telegram, your models, MCP and cron jobs.
6. Keep the encrypted Home Assistant backup until you are sure: restoring it is the
   rollback (see [Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
   The add-on deletes this run's doctor captures, doctor's SQLite copies and the gate's
   plaintext copies of `openclaw.json` by itself `gate_cleanup_hours` after the run
   (`[gate] info: the doctor captures of this run and the gate's plaintext copies of
   openclaw.json in its run directory … are deleted after …`; after a
   hold that followed the run, gateway exit 78 or a crash loop, counted from when you
   clear it with `oc-upgrade retry`), and the plaintext 2026.7 archives in
   `/config/.openclaw/upgrade-backups/` the same time after the migration completed
   (see [Automatic deletion](#automatic-deletion-gate_cleanup_hours); `oc-upgrade cleanup`
   shows the times). The rollback needs neither.

**What the gate does**

| Phase | What happens |
|---|---|
| 1 precheck | Read-only checks: runtime package, Node/SQLite, no other OpenClaw process, readable config, state not newer than the image, clean 2026.7 state, no symlinked state or workspace directory (a backup would hold only the link), model preflight, legacy files, sessions, pre-July-2026 leftovers (below), with OpenClaw 2026.11.1+ invalid `heartbeat.activeHours` windows (`config-heartbeat-hours`, hard), agent databases outside the configured agents (orphan, held, or registered for an agent that is no longer configured: information), free space in `/config` (including the Skill Workshop export and, with OpenClaw 2026.10.10+, twice the installed size of the enabled official npm plugins: doctor installs their new version beside the old one and fills the npm cache) and in the temporary directories (SQLite's, and with OpenClaw 2026.10.10+ the size of those plugins once more: doctor copies their files into `/tmp`, `openclaw-plugin-captures-*`, for the length of a pass; all on one disk count together), SQLite `quick_check`, SQLite foreign-key check (`PRAGMA foreign_key_check`, read-only: OpenClaw stops an agent database migration on any violation), npm reachable, an encrypted Home Assistant backup with this add-on (Supervisor API; see step 3 above). Information lines: the installed official plugins; with OpenClaw 2026.10.10+ also the Skill Workshop proposals, cron jobs without a recorded inference account (`WARN`; with OpenClaw 2026.11.2+ one `info` line instead for the jobs doctor binds to their stored login), the config fixup the gate makes before doctor pass 1 for them (`1/8 config fixup: will set …`) and the largest agent database and session; with OpenClaw 2026.11.3+ agents whose memory search loses the shared remote credentials (`WARN`) and model rows without `maxTokens` (`info`, [below](#memory-search-credentials-and-output-caps-openclaw-2026113)); with OpenClaw 2026.11.4+ a `tools.openclaw.autoApproveChanges` that is `true` (`WARN`, [below](#delegated-changes-openclaw-2026114-ghsa-pw3x-g8v8-fvj2)); with OpenClaw 2026.11.5+ (the bundled 2026.12.5) a forecast of the default cron partition (`WARN` when cron would stay paused, [below](#default-cron-partition)) and an `info` line when doctor will turn heartbeat settings into a cron job. With OpenClaw 2026.11.10+ the `.upgrade-*` folders of its own state upgrade at a gateway start: one without a swap plan is deleted, one with `plan.json` holds (`startup-upgrade-unfinished`, [below](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)). With OpenClaw 2026.12+ agents without a primary model (`WARN`) and the features that are on unless the configuration says `false` (`info`; [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1)). All findings are collected, then one HOLD if needed. |
| 2 cleanup | Transient SQLite sidecars, legacy Telegram caches and pre-July-2026 files whose content is already in SQLite are moved to `/config/.openclaw-upgrade/gate/quarantine/<run>/` (kept, listed in the log; with OpenClaw 2026.10.5+ also the retired runtime files OpenClaw already imported, with the proof in the log and in the quarantine's `MANIFEST.json`; with OpenClaw 2026.11.5+ also those doctor would only archive). |
| 3 pre-migrate | `plugins.installs` is removed from `openclaw.json` when its records are in the SQLite plugin index. For legacy `openai-codex/…` refs: wildcards → explicit models; these refs keep the OpenClaw runtime they used on 2026.7. With OpenClaw 2026.10.5+ an `openai-codex-responses` API id becomes `openai-chatgpt-responses` and the `cdpUrl` of an extension browser profile is removed, as 2026.10.4 doctor did. |
| 4–6 doctor | With OpenClaw 2026.10.10+ the gate first exports every Skill Workshop proposal ([below](#skill-workshop-proposals-openclaw-20261010)) and makes its one cron config fixup: `models.providers.<p>.auth = "api-key"` in `openclaw.json` for a provider whose literal key doctor would store as a login and that an enabled cron job uses (`4/8 config fixup: …`, [below](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)). Then `openclaw doctor --fix --non-interactive` twice (a third time only if the second still changed the config; doctor's own time stamp `wizard.lastRunAt`, which it writes on every config change, does not count), each with a time limit and a progress line every minute; scoped fixups in between. An add-on stop during a pass sends SIGTERM to doctor and at once also to the processes it started in a session of their own (its npm installs), so doctor ends its repairs and exits; one that has not stopped after 4 minutes is killed (`4/8 doctor pass 1: stop requested; doctor did not stop within 4m00s and was killed (rc -9)`); the next start resumes the run (after a second interruption it holds: `interrupted-twice`). Canonical `openai/*` refs keep their runtime (Codex app-server by default, as on 2026.7; an `agentRuntime` pin on an `openai/…` entry is kept). A model used both as `openai-codex/<model>` and as `openai/<model>` gets one route in 2026.9+: the precheck holds with the acceptable code `models-route-collision`. Agent databases doctor "held back" (acceptable `doctor-held-back`), plugin data upgrades still "unfinished", login renames still deferred and a dreaming cron inspection still pending after the last pass hold. With `glm_thinking_levels` on, GLM models are switched to thinking levels after the fixups (below). With OpenClaw 2026.11.2+ doctor also records the inference account of cron jobs whose own model is on a stored login (openclaw/openclaw#172792, [below](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)). Each pass line counts the SQLite copies doctor saved in that pass (full `.bak`, or table-scoped `.scoped.bak` from 2026.10.10, its pre-repair cron backups of the state database, `openclaw.sqlite.doctor-cron-*.bak`, from 2026.11.11 a pre-migration copy instead, its pre-repair recovery directories, `openclaw-<repair>-recovery-*/`, and its pre-repair SQLite snapshots of the auth profile, ACP, exec approvals and gateway token migrations, `*.auth-profile-migration-*.bak` and the like); they are not the rollback point and are deleted with the doctor captures ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)). With OpenClaw 2026.10.5+ a doctor warning about retired files it left unchanged holds (acceptable `doctor-retired-warning`). With OpenClaw 2026.11.1+ a pass that ends with "Doctor blocked; required repairs remain incomplete." (exit 1) holds with `doctor-blocked`, whose reason lists doctor's findings (from 2026.11.5 those of its "Fix now:" block). The doctor of OpenClaw 2026.11.10 and later stops itself with SIGTERM when something keeps it running 10 s after it finished (its settled-exit watchdog); the gate then takes the exit code from doctor's closing line, and a pass without one holds with `doctor-crashed`. With OpenClaw 2026.12+ doctor saves the creator's profile as the owner of each cron job and pauses a job whose recorded human creator has no profile id; the end of the run repeats both. |
| 7 postconditions | Schema versions (with OpenClaw 2026.10.10+ the stores OpenClaw keeps from deleted agents that are not configured are listed, not required: the gateway does not open them), `config validate`, `doctor --lint`, no legacy refs, runtime of migrated refs, `models status`, sessions. With 2026.10.10+ also: the migrated cron jobs are read again for the cron report, and a `WARN` if doctor kept the Skill Workshop proposal storage. With 2026.11.5+ the default cron partition: cron paused holds with the acceptable code `pc-cron-partition` ([below](#default-cron-partition)). With 2026.11.10+ nothing may be left that the first gateway start would upgrade itself (by copy and swap up to 2026.11.13, on the live files from 2026.12; hard `pc-startup-upgrade`, [below](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)). |
| 8 pins | Keeps 2026.7 defaults where you have not set the key (see the 0.5.94-full1 changelog), recorded in `/config/.openclaw-upgrade/gate/pins-ledger.json` and never re-applied (`skills.workshop.approvalPolicy` only with OpenClaw versions that still have Skill Workshop proposals, before 2026.10.10; `agents.defaults.heartbeat.agentId` and `.target` only before 2026.11.5, which retires the heartbeat settings; from 2026.11.10, whose schema refuses `skills.workshop`, the Skill Workshop mode pin is written as `plugins.entries.skill-workshop.config.autonomous.mode` with `meta.migrations.skillWorkshopPlugin`, and skipped while doctor still has an older Workshop setting to move). |

Later OpenClaw updates (for example 2026.12.25 → 2026.12.27, the update to `0.5.99-full14`)
run the same gate in a shorter form: precheck with the backup check, cleanup, doctor twice,
postconditions; no pre-migration and no pins. Create the encrypted Home Assistant
backup right before each of these updates (runbook step 3). Doctor updates the enabled
official plugins to the bundled OpenClaw version; after the gate, before the gateway
starts, the add-on brings those doctor left behind
([Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).

**Pre-July-2026 leftovers.** 2026.7.35 writes none of these, but an install that
started on 2026.2–2026.6 can still carry some. 2026.10 doctor refuses them ("Upgrade
through OpenClaw 2026.9.7") after the migration has started, so the gate checks
them before anything is changed (exception: since 2026.10.4 doctor no longer refuses
unreferenced OAuth sidecars, openclaw/openclaw#165420; the gate still moves them to
quarantine because they are outdated). OpenClaw 2026.10.5 to 2026.11.4 (also the
2026.10.10 line) also refuse pre-July runtime files that 2026.10.4 still
imported itself: `acp/event-ledger.json`, `settings/voicewake.json`,
`settings/voicewake-routing.json`, `bindings/current-conversations.json`,
`plugin-binding-approvals.json`, `restart-sentinel.json` and the sandbox registries
`sandbox/containers.json`, `sandbox/browsers.json`, `sandbox/containers/` and
`sandbox/browsers/` (the "retired runtime files" below). The gate checks these only when
the bundled OpenClaw is 2026.10.5 or later. OpenClaw 2026.11.5 and later (the bundled
2026.12.10, openclaw/openclaw#174489) no longer refuse most of these leftovers: doctor
imports cron JSON jobs with their run state, referenced OAuth sidecars (and
`credentials/oauth.json`), Voice Wake settings, current-conversation bindings and
plugin-binding approvals into SQLite (current SQLite values win; it keeps the original
bytes in `.migrated` archives), and archives the rest (delivery queues, ACP replay ledgers,
restart notifications, the JSON plugin install index, sandbox registries,
`cron/runs/*.jsonl`). With these versions the gate leaves what doctor imports in place
(no HOLD, no quarantine; an `info` line in the precheck and `2/8 leave …` in the cleanup)
and moves the ACP replay ledger, the restart sentinel and the sandbox registries to its
quarantine without a HOLD, since doctor would only archive them
(`1/8 info: OpenClaw 2026.12.27 would only archive it, goes to quarantine: …`). The other
rows of the table stay as they are. Pre-June iMessage, Active Memory, Nostr and Teams JSON
files are not imported (doctor keeps them and points to an intermediate OpenClaw,
2026.9.5), and session records that need the retired `room` conversion are refused.
2026.12.3 still carries this import; its compatibility record has the earliest
removal date 2026-11-29 (OpenClaw's changelog, "Upcoming deprecations"), so a later
OpenClaw may refuse such files again:

| Found | Gate |
|---|---|
| `cron/jobs.json` (jobs already in SQLite), `cron/jobs-state.json`, `cron/runs/*.jsonl`, `delivery-queue/` / `session-delivery-queue/` JSON entries, unreferenced `credentials/auth-profiles/<32 hex>.json`, `plugins/installs.json` (records in SQLite), `device-pair-notify.json` without subscribers; with OpenClaw 2026.10.5+ the retired runtime files when the gate can prove OpenClaw already imported them (matching rows in the SQLite state database, an OpenClaw migration receipt for exactly these bytes for the restart sentinel, or an identical `.migrated` copy OpenClaw wrote after importing; the proof is in the gate log and in the quarantine's `MANIFEST.json`) or when there is nothing to import (for example an empty sandbox registry) | moved to quarantine |
| `cron/jobs.json` with jobs not in SQLite, an OAuth sidecar still referenced by a login (that login no longer works on 2026.7.35 either), `plugins/installs.json` or `plugins.installs` with records missing from SQLite, Device Pair subscribers, `voice-calls/calls.jsonl`, a malformed Telegram spool file, `memory/<agent>.sqlite`, dreaming files in `<workspace>/memory/.dreams/` whose state is not in SQLite; with OpenClaw 2026.10.5+ the retired runtime files without such proof (`acp-ledger-unimported`, `voicewake-unimported`, `conversation-bindings-unimported`, `plugin-approvals-unimported`, `restart-sentinel-unimported`, `sandbox-registry-unimported`) | HOLD with an acceptable code; `oc-upgrade retry --accept <code>` moves the file to quarantine (the message says what is lost) |
| Retired settings in `openclaw.json` (`config-retired-keys`), the old memory index tables in an agent database (`retired-memory-index`), pre-July database shapes (`pre-july-schema`), an unsupported `telegram/ingress-spool-*` entry, leftovers outside `/config/.openclaw`; with OpenClaw 2026.10.5+ also an `openai-codex-responses` API id under `models.providers` and a `cdpUrl` on a `driver: "extension"` browser profile (`config-retired-keys`, except coming from 0.5.93, where the gate rewrites them in phase 3) | hard HOLD; the message says what to do (for `retired-memory-index`: run `openclaw memory index --agent <id>` on 0.5.93, which converts the index; for `config-retired-keys` it names the exact fix). From OpenClaw 2026.10.6 an empty `plugins.installs: {}` is no HOLD: doctor removes it |

`oc-upgrade check` of this version (`0.5.94-full1`; not 0.5.93) lists them in section "C2" (the retired runtime files with their proof); database findings and everything that would HOLD appear in its readiness section ("a gate would HOLD with: …"). The gate runs these checks in every mode, also for later OpenClaw updates.

OpenClaw 2026.10.5 and later report leftover sandbox registries (and retired state they
cannot inspect) only as a doctor warning after the database migration ("… predates July 1,
2026", "Cannot inspect potentially retired state"). The gate therefore checks them before
the migration, and if doctor still ends normally with such a warning, it holds with the
acceptable code `doctor-retired-warning` instead of passing silently (not with 2026.10.4).

The gate, the gateway and every `openclaw` command run on the image's Node.js (the
one the image build checked), even if Homebrew installed another `node` that comes
first on `PATH`.

**HOLD and retry.** If anything fails, OpenClaw is not started and the add-on page
and terminal come up. The log shows two lines:
`[gate] HOLD <code> in <phase>: <message>` and `[gate] next: <advice>`;
`oc-upgrade status` shows the same. Fix the cause, run `oc-upgrade retry` and
restart the add-on (a HOLD stays until `oc-upgrade retry`; a plain restart repeats
it). Some codes can be accepted when you understand the
consequence: `oc-upgrade retry --accept <code>`. `newer-state` and
`runtime-integrity` cannot be retried — restore the matching backup instead.
After the migration, a gateway exit 78 or 10 failed starts in a row also lead to
a HOLD (instead of a restart loop); `oc-upgrade retry` then starts the gateway
again, or runs a maintenance gate (backup check, doctor) if the state needs it.

#### Backup HOLD codes

These come from the precheck, before anything is changed (`State: unchanged`).
When a run that was interrupted after its first write resumes, the precheck checks
again that the backup it recorded still exists and is encrypted; if not, the same
codes appear with `State: partially migrated`. Like every HOLD they stay until
`oc-upgrade retry` and a restart.

| Code | Class | Cause | What to do |
|---|---|---|---|
| `ha-backup-missing` | acceptable | No encrypted full or partial backup with this add-on from the last `gate_backup_max_age_hours`, or, for an OpenClaw update, the recent ones hold the new add-on version (taken after the update: restoring them would not bring back the previous OpenClaw). The message lists what the gate found. | See below. |
| `data-outside-config` | acceptable | An agent database or a workspace lies outside `/config` (an absolute path, for example under `/share` or `/media`). The migration changes it (doctor migrates agent databases one-way and imports workspace attestations), but a backup of the add-on alone does not contain it. | Move the agent or workspace below `/config`, or make sure the encrypted backup holds that folder (a full backup includes `/share` and `/media`), then `oc-upgrade retry --accept data-outside-config` and restart. |
| `ha-backup-unverified` | acceptable | The backup list could not be read: no usable Supervisor token, an HTTP error (401/403: the add-on lacks Supervisor API access), no answer (or no complete answer in time) from the Supervisor, an answer that is not the expected JSON, or the add-on version inside a backup could not be read. | If the cause was temporary, `oc-upgrade retry` and restart check again. Otherwise check in **Settings → System → Backups** that an encrypted backup with this add-on (for an update: with the previous add-on version) exists, then `oc-upgrade retry --accept ha-backup-unverified` and restart. |

**`ha-backup-missing`: what to do.** For an OpenClaw update the backup must hold
the add-on version you update from, so a backup made now, after the update, does not
count. If you skipped runbook step 3:

- If an older encrypted backup of the previous version exists, raise
  `gate_backup_max_age_hours` (up to 168) so that it counts, then `oc-upgrade retry`
  and restart. A rollback from that backup loses what changed since.
- Or go ahead knowingly without it: `oc-upgrade retry --accept ha-backup-missing` and
  restart. There is then no rollback point at all.

For a maintenance run (`oc-upgrade retry --doctor`) any recent encrypted backup with
this add-on counts: create one now (OpenClaw is not running during a HOLD), then
`oc-upgrade retry` and restart.

Unencrypted backups that contain this add-on are named in a `WARN` during the
precheck (up to three, the rest counted; they hold its secrets in plaintext): delete
them.

#### HOLD codes added for the OpenClaw 2026.10.10 line

These codes came with the move to the OpenClaw 2026.10.10 line (`0.5.99-full14` bundles
2026.12.27; `orphan-agent-db` existed before, its text is new; the codes of 2026.11.5 to
2026.12.3 are in [HOLD codes added for OpenClaw 2026.11.5 to 2026.12.3](#hold-codes-added-for-openclaw-2026115-to-2026123)). They hold before doctor changes
anything: `skill-workshop-export-failed` right before doctor pass 1, the others in the
precheck. Only `doctor-retired-warning` and `doctor-blocked` come after a doctor pass
(state already migrated).
`sqlite-fk-violation`, `orphan-agent-db` and `agent-db-held` apply with every OpenClaw
version (with 2026.10.4, `agent-db-held` needs a configured agent whose store a finished
deletion keeps below its target, agent schema 24), the others only from the version
named. Cron jobs never hold: the gate reports them and makes only its one config fixup
(see [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).

**Agent databases outside the configured agents.** OpenClaw's doctor migrates the
database of every agent folder it finds under `/config/.openclaw/agents/`, also of agents
that are neither configured nor registered, one-way, unless its deletion history holds
the store back; the gateway opens only the configured agents' databases (OpenClaw
2026.11.10 to 2026.11.13 also open the others read-only at each start, to see whether their
own state upgrade has work; the bundled 2026.12.27 migrates the ones below its schema
itself at a start). A store that
records another agent as its owner (for example a copied agent folder) is not migrated:
if it is a byte-identical copy of that agent's database (with its `-wal`/`-shm` files
and transcript archives), doctor renames it to `<file>.corrupt-<time>` ("Preserved the
copy at …"); otherwise it refuses it, which stops doctor after the other databases are
migrated (hard HOLD `doctor-migration-refused`, with doctor's repair hint in
`oc-upgrade log`). The gate holds once with the acceptable code `orphan-agent-db`, so you
can move unused folders away first; its reason names the owner such a store records
(`(schema 24; records agent main as its owner)`, read-only): move that folder out of
`agents/` instead of accepting. The gate checks such a store with `quick_check` and the
foreign-key check, but not its schema afterwards. After doctor it looks at each such
store again and reports what happened (`doctor migrated it to schema 27`, `set it aside
as …corrupt-…`, `still at schema …`, `gone after doctor`) at the end of the run and in
`oc-upgrade status`. A `<file>.corrupt-<time>` is the renamed original, a complete
plaintext database: OpenClaw and the add-on keep it (`gate_cleanup_hours` does not apply).
`oc-upgrade status` lists every such file below `/config/.openclaw/state/` and the agent
folders ("Databases OpenClaw set aside"); delete them by hand once you are satisfied.
A store that OpenClaw registered for an agent that `openclaw.json` no longer configures
is checked and migrated like the configured ones; the precheck names it (`1/8 info: … is
registered in OpenClaw's state, but the agent is not configured …`). OpenClaw does not
run such an agent and cancels the runs of its cron jobs ("cron job agent is
unavailable"). Stores that OpenClaw keeps from deleted agents (its deletion journal;
with 2026.10.10 also those of a pending deletion) and stores doctor reports as held back
are only listed (`1/8 info: …`, `7/8 info: held agent database(s) …`, `oc-upgrade check`,
`oc-upgrade status`) while their agent is not configured: from 2026.10.10 the gateway does
not open them, so they do not fail the schema postcondition, and the migration marker
records them. A configured agent whose store is kept that way holds with `agent-db-held`.
With OpenClaw 2026.11.10 and later two kinds of such stores hold after doctor (hard
`pc-startup-upgrade`): an orphan store doctor left below the target, and a store whose
deletion history doctor could not read ("deletion journal unavailable", "deletion history
needs repair"). The gateway start would upgrade them itself, outside the gate
([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)).
Stores that the deletion journal or its reconstruction holds stay an `info` line.

| Code | Class | Cause | What to do |
|---|---|---|---|
| `orphan-agent-db` | acceptable | Agent databases of agents that are neither configured nor registered (above). | Move agent folders you no longer need out of `/config/.openclaw/agents` (they are in your encrypted backup), then `oc-upgrade retry` and restart; to let doctor migrate them: `oc-upgrade retry --accept orphan-agent-db`. |
| `agent-db-held` | hard | A configured agent whose database OpenClaw keeps from a deletion (or doctor held back) is below the target schema: doctor does not migrate it, and OpenClaw refuses the agent (the default agent: the gateway does not start or stays not ready). | Remove the agent from `openclaw.json` (`agents.list`) if you no longer use it, then `oc-upgrade retry`. To keep it, restore the encrypted Home Assistant backup of the previous add-on version, run `openclaw agents add <id> --workspace <ws> --agent-dir <dir> --non-interactive` there, then update again. |
| `sqlite-fk-violation` | hard | A database has rows that break its own foreign keys (read-only `PRAGMA foreign_key_check` after `quick_check`). OpenClaw checks foreign keys at the end of every one-way agent database migration and stops on a violation while other databases are already migrated, and it refuses a state database with violations. Orphaned `task_delivery_state` rows, which doctor repairs itself, are only reported (doctor keeps a full copy of the state database in `state/openclaw-task-delivery-recovery-*/`, which the add-on deletes with the run's doctor captures); a database already at its target schema only warns. | Restore that database from an encrypted Home Assistant backup taken before the damage, or move an agent folder you no longer use out of `/config/.openclaw/agents`; the gate never deletes rows. Then `oc-upgrade retry` and restart. |
| `acp-ledger-unimported`, `voicewake-unimported`, `conversation-bindings-unimported`, `plugin-approvals-unimported`, `restart-sentinel-unimported`, `sandbox-registry-unimported` | acceptable | OpenClaw 2026.10.5 to 2026.11.4: a retired runtime file (see "Pre-July-2026 leftovers" above) that the gate cannot prove OpenClaw imported. With 2026.11.5+ these codes no longer occur: doctor imports or archives such files itself (same section). | `oc-upgrade retry --accept <code>` moves it to the gate's quarantine (`/config/.openclaw-upgrade/gate/quarantine/<run>/`, kept; it is also in your encrypted backup); OpenClaw does not import its data. OpenClaw 2026.10.4 (`0.5.94-full4`) imports these files only in a doctor run: if its gate ran on this state (the 2026.10 migration), that doctor could not import the file either (see its warning in the log of that gate run), so going back to `0.5.94-full4` keeps nothing. Only if that doctor run failed for a transient reason: restore the encrypted backup of `0.5.94-full4`, run `oc-upgrade retry --doctor` there, then update again. |
| `doctor-retired-warning` | acceptable | OpenClaw 2026.10.5+: doctor ended normally but warned about retired files it left unchanged or could not inspect. | Move the listed pre-July-2026 files out of `/config/.openclaw` (they are in your encrypted backup) or fix the path doctor could not inspect, then `oc-upgrade retry` and restart. |
| `skill-workshop-export-failed` | acceptable | OpenClaw 2026.10.10+: the export of the Skill Workshop proposals before doctor pass 1 failed. | See [Skill Workshop proposals](#skill-workshop-proposals-openclaw-20261010). |
| `config-heartbeat-hours` | hard | OpenClaw 2026.11.1+: a `heartbeat.activeHours` window in `agents.defaults` or in an agent entry of `openclaw.json` is invalid: `start` and `end` must be `HH:MM` (24-hour; `24:00` only as `end`), and only `start`, `end` and `timezone` are allowed. A `${VAR}` / `${VAR:-default}` value is checked as OpenClaw reads it, after substitution (with the add-on's environment and the config's `env`): one that yields a valid time passes, an unset variable without a default does not. The doctor of 2026.10.4 and 2026.10.10 removed such a window (heartbeats then ran at any hour); the doctor of 2026.11.1 and later (also 2026.11.3 and 2026.11.4) keeps it (openclaw/openclaw#186305), the configuration stays invalid and doctor stops with "Doctor blocked" after the migration has started. The reason names each field and value. | Edit `/config/.openclaw/openclaw.json` by hand (add-on terminal, for example with `nano`, or a file editor add-on): while the add-on holds, the wrapper refuses `openclaw config set`, and `openclaw config get` stops with "config is invalid" and asks for `openclaw doctor --fix`, which the add-on refuses. Correct each listed value, or remove that `activeHours` (an agent then uses the window in `agents.defaults.heartbeat`; without one, heartbeats run at any hour), then `oc-upgrade retry` and restart. |
| `doctor-blocked` | hard | OpenClaw 2026.11.1+: a doctor pass ended with "Doctor blocked; required repairs remain incomplete." (exit 1, openclaw/openclaw#187192): the configuration is still invalid after its repairs, or a required migration step was deferred. The reason lists doctor's `[error]` findings, from 2026.11.5 the findings of its "Fix now:" block (location and message, each redacted on its own, so a path ending in a key name such as `apiKey` keeps doctor's message); `oc-upgrade log` shows each with its `fix:` hint (from 2026.11.5: `Next step:`). | Edit the `openclaw.json` values it names (`openclaw config validate` lists them and is allowed during a HOLD; `openclaw config set` and `unset` are not), or remove the blocker of a deferred migration, then `oc-upgrade retry` and restart; doctor resumes from its last committed step. |

`config-retired-keys` (hard) also covers two settings that OpenClaw 2026.10.5 and later
refuse, an `openai-codex-responses` API id and an extension profile's `cdpUrl` (see
"Pre-July-2026 leftovers"); its reason names the exact fix.

#### Skill Workshop proposals (OpenClaw 2026.10.10+)

OpenClaw 2026.10.10 and later no longer have Skill Workshop proposals. Its doctor keeps
only the current draft of each pending or quarantined proposal, as files in the owner
agent's Workshop archive
(`/config/.openclaw/agents/<agent>/agent/workshop-skills/.archive/.retired-proposals/<id>/`;
from OpenClaw 2026.11.5, so with the bundled 2026.12.27, in `workshop-skills/.drafts/`, where
doctor also moves the drafts an earlier doctor exported; `/learn drafts` lists them),
and drops everything else: applied, rejected and stale proposals, older draft versions,
the proposal history, undo records and collection reviews. It also removes
`skills.workshop.approvalPolicy` and `maxPending` from `openclaw.json` (the add-on's
behaviour pin for `approvalPolicy` is not written on these versions). With OpenClaw
2026.10.4 nothing of this happens and the gate prints none of the lines below.

- **Precheck.** `[gate] 1/8 info: Skill Workshop proposals: N (pending …, quarantined …,
  applied …, rejected …, stale …; …)` counts them (read-only). `WARN [gate] skill workshop: …`
  names proposals doctor will keep back (owner agent not configured, unreadable record,
  missing draft, a draft folder without a record) and unfinished applies whose files
  doctor puts back. `oc-upgrade gate --dry-run` (and the readiness section of
  `oc-upgrade check` while a migration is pending) shows `skill workshop: N proposals …`.
- **Export before doctor pass 1.** The gate writes every proposal of every state to
  `/config/.openclaw-upgrade/gate/runs/<run>/skill-workshop/`: `proposals.json` (all
  rows with history, undo records and collection reviews), `PROPOSALS.md` (a readable
  index) and `files/` (the files of `/config/.openclaw/skill-workshop/`, every draft
  version). Secrets are replaced by `***` with the add-on's log redaction rules (SECURITY.md,
  section 10, lists what they hide and what they miss); the exact originals exist only in
  the encrypted Home Assistant backup. A value after a key that names a secret
  (`token`, `password`, `apiKey`, `Passwort`, `Kennwort`, `pwd`, `SMTP_PASS`, a `PIN` of
  digits, …) is hidden whole: in quotes up to the closing quote, else to the end of the
  line or a delimiter such as `, `, a closing bracket or a sentence-final `.`
  (`Passwort: correct horse battery` → `Passwort: ***`). In `proposals.json` a value under
  such a key (also any `…Key`, and a key of several words that ends in one, such as
  `WLAN Passwort` or `SIM PIN`) is hidden whatever it holds; ids and OpenClaw's session and
  skill keys stay readable. A
  hash that could confirm a guess of a redacted value is not exported either: a redacted
  file has no source sha256; once a draft or an undo record of a skill was redacted,
  every proposal for that skill shows its draft, support-file, revision and target
  hashes (the skill file and tree it was made against) as `***`; a hash beside a
  redacted text and every other copy of the sha256 of a redacted text read `***` too.
  The rules can miss formats they do not recognise. Links, binary files
  and files over 16 MiB are listed with size and sha256, not copied. The directory is
  `0700` (files `0600`), stays inside `/config` (so it is in your encrypted backups; do
  not copy it out of Home Assistant), is written once per run, and is kept until you
  delete it (`gate_cleanup_hours` does not apply). `oc-upgrade status` lists the
  exports. To use a draft again, ask the agent to save it with `/learn`.
- **Export failed.** HOLD `skill-workshop-export-failed` (acceptable) before doctor
  has run: free space or fix permissions under `/config/.openclaw-upgrade/gate/runs/`,
  then `oc-upgrade retry` and restart. `oc-upgrade retry --accept
  skill-workshop-export-failed` migrates without the export: then only the pending and
  quarantined drafts survive (in the agents' Workshop archive).
- **Doctor kept the storage.** `WARN [gate] 7/8 doctor kept the Skill Workshop proposal
  storage …`: the migration still finishes (OpenClaw ignores the old storage) and the
  export holds every proposal. Follow doctor's warning (`oc-upgrade log`), then
  `oc-upgrade retry --doctor` and restart to retire it.

#### Cron jobs without a recorded inference account (OpenClaw 2026.10.10+)

**From OpenClaw 2026.12.9, so with the bundled 2026.12.27, this section no longer applies.**
2026.12.9 removed the recorded inference accounts: a job without one is not refused, it
chooses its account like a chat turn, and the gate's fixup, warnings and doctor lines below do
not appear (the gate prints one `info` line instead; see
[OpenClaw 2026.12.10](#openclaw-20261210-0599-full4)). What follows describes OpenClaw
2026.10.10 to 2026.12.8, for an image built with an older version.

Since OpenClaw 2026.10.10 a cron job records the account (auth profile) it runs on. Jobs
from before have none. OpenClaw 2026.10.10 and later (up to 2026.12.8) refuse such a job's run as soon as the model it is about to use would run on a
stored login (a subscription login, a token or an API key in OpenClaw's auth store) or
on AWS SDK credentials (`auth: "aws-sdk"`), with "Automation has no recorded inference
account" in the run history (openclaw/openclaw#192195). The refusal also ends the
fallback chain: no further model is tried.

A model needs no account only when its provider has no stored login **and** no literal
key: a local model without a key (such as vLLM), a key only in the environment, or a key
given as a SecretRef. During the migration OpenClaw's doctor (`doctor --fix`, in the
gate's doctor passes) copies a literal `models.providers.<provider>.apiKey` of
`openclaw.json` into its auth store as an API-key login (`<provider>:default`), and so
it does with a literal key in an agent's model catalog (its `models.json` or a generated
plugin catalog; another agent's than `main` only into that agent's store). That copy is
a stored login, and from then on every cron run on that provider is refused. This
applies to placeholders too: `EMPTY`, `NONE`, `none`, `MY_LOCAL_KEY` or `${lower_case}`
are literal keys. Doctor does not copy a SecretRef (`{"source": "env", "provider":
"default", "id": "GLM_API_KEY"}`, also `file`, `exec`, `store`), an upper-case
`${VAR}` or `$VAR` reference, OpenClaw's own markers (such as `custom-local`,
`ollama-local`, `oauth:…`) or the name of a known provider variable (such as
`OPENAI_API_KEY`, `VLLM_API_KEY`). `auth: "api-key"` does not stop the copy, but it
makes OpenClaw run the provider on the configured key instead of the copy (below).
Doctor has copied such keys since 2026.8.1, so an earlier migration may already have
left the copy.
If the provider has a stored login, OpenClaw tries that login first, unless the key in
`models.providers.<provider>.apiKey` is a SecretRef, a `${VAR}` reference or the name of
a known provider variable that is set, or a literal key with
`models.providers.<provider>.auth: "api-key"`.

**OpenClaw's own migration (2026.11.2 and later).** From 2026.11.2 OpenClaw's doctor
records the accounts itself (openclaw/openclaw#172792, backported into 2026.11.2; on
OpenClaw's main line it came with 2026.11.5-beta.1; 2026.10.10 and 2026.11.1 do not have
it). With 2026.12.8 this happens in the gate's doctor passes. It records an
account only for a stored login, and only when it can tell which account fits (with
several eligible ones, the one a run would take now): AWS SDK
credentials are no stored account, so no account can be recorded for them, by doctor or
by you. It also records only the account of the job's own model: a job whose own model
needs no account (a local model, a configured key) stays unbound, and its fallback on a
stored login stays refused. A job it binds runs its own model on that account. Before
2026.11.10 its fallbacks to other providers were then refused (openclaw/openclaw#192463).
From 2026.11.10 they run on live credentials, as in an interactive run
(openclaw/openclaw#196539): only the job's candidates on the recorded provider use the
recorded account, and there is no account per fallback (item 5 below). From 2026.11.10
doctor also binds a job whose own model runs on the Codex runtime, when that model's first
credential is a stored login (openclaw/openclaw#189979). From 2026.11.13 it also records
an account for a saved system-event job (a reminder that posts into a session, also the
main session), which until then had none and was refused like any other job at a stored
login: the account of the model that session runs on (openclaw/openclaw#207275). A
system-event job created with 2026.11.13 or later follows its session's current account
and is neither bound nor refused. The gate lists the saved ones in one info line, before
doctor and, for those doctor left, after it; which model a session runs on is session
state the gate does not read, so it does not forecast them one by one. It
binds disabled jobs too (the gate's report covers enabled jobs only), and before it
writes the bindings it saves a plaintext copy of the state database, which the add-on
deletes with the run's doctor captures ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)).
The gate's `auth: "api-key"` fixup (below) keeps such a provider on its configured key.
For a job that reaches the provider as a fallback, that is what keeps the fallback
working. For a job whose own model is on it, doctor would otherwise bind the job to its
copy of the literal key: before 2026.11.10 that also cost the job's fallbacks to other
providers; from 2026.11.10 those then run on live credentials, but the provider stays on
doctor's copy, which does not follow later changes of the configured key. With the fixup
such a job stays unbound, so a fallback of its on a stored login stays refused (its `WARN`
line says so). The add-on binds no job itself.

**The gate fixes the literal-key case itself.** Before doctor pass 1 it sets
`models.providers.<p>.auth` to `"api-key"` in `openclaw.json` for each provider `<p>`
that meets all of these:

- its `models.providers.<p>.apiKey` in `openclaw.json` is a literal key that doctor
  stores as a login (placeholders such as `EMPTY` count, see above);
- an enabled cron job without a recorded account uses `<p>`, as its model or as a fallback;
- `models.providers.<p>.auth` is not set;
- `<p>` has no stored login of its own: a subscription login, a token or another API
  key. `"api-key"` would set such a login aside for every run of `<p>`, not only for
  cron jobs. Doctor's copy of the same key does not count, also not a copy of its value
  after OpenClaw's `${NAME}` / `${NAME:-default}` substitution from the environment.

OpenClaw then runs `<p>` on the configured key instead of doctor's copy: a job that
reaches `<p>` as a fallback is no longer refused there, and a job whose own model is on
`<p>` stays unbound and runs on that key. The rehearsal on 2026.10.10 verified this. A
fallback on a stored login still ends an unbound job's chain (the `WARN` lines below
stay). `auth` is part of the provider schema in 2026.10.4, 2026.10.10, 2026.11.1,
2026.11.3, 2026.11.4, 2026.11.13 and 2026.12.3.

What you see:

- In the log, one line per provider: `[gate] 4/8 config fixup:
  models.providers.glm.auth = "api-key" (doctor stores its literal key as a login;
  without this OpenClaw 2026.12.8 refuses every unbound cron run on glm:
  openclaw/openclaw#192195)`.
- The precheck says `will set` and lists the jobs the fix keeps working (`kept working by
  the automatic fix`). A job that reaches the provider only after a fallback that stays
  refused is not counted: an info line names it (`… only after a fallback that stays
  refused …`). With OpenClaw 2026.11.2 and later, a job whose own model is on another
  provider's stored login is not counted either: doctor records that login as its account.
  Before 2026.11.10 its fallback on `<p>` is then refused either way; from 2026.11.10 it runs
  on live credentials, on the configured key with the fixup and on doctor's copy without
  it. If only such jobs reach `<p>`, the line says `… for no enabled cron job: …` (the
  setting is harmless: `<p>` runs on the same key). From 2026.12.3 the precheck splits the
  jobs the fix keeps: those that reach `<p>` as a fallback (`kept working by the automatic
  fix …`), and those whose own model is on `<p>` (`… whose own model the automatic fix
  keeps on the configured key …`: without the fix doctor would bind them to its copy). The
  readiness line says `keeps N … as a fallback working, and makes M … use its configured
  key, not doctor's copy`. `oc-upgrade gate --dry-run`, `oc-upgrade gate --plan` and
  `oc-upgrade check` say `would set` and write nothing.
- The end of the run and `oc-upgrade status` repeat the line. Both also read
  `openclaw.json` again: if the setting is gone or changed later (by hand, for example
  during a HOLD, or a restored file), they warn `WARN: openclaw.json no longer holds this
  run's config fixup …` (the end of the run instead of the line) with the command that
  restores it (`openclaw config set models.providers.<p>.auth api-key`; during a HOLD the
  wrapper refuses it, so the line says to set it in `openclaw.json` by hand or to run it
  after the HOLD is cleared); without it OpenClaw refuses the unbound cron runs on `<p>`
  again.

How the gate writes it:

- It writes `openclaw.json` the way its other fixups do: an atomic replace that keeps the
  file mode and owner, and no new copy of the file. `config.pre-pass1.json` of the run
  shows what doctor pass 1 started from.
- The run journal (`cron_autofix`) and `transform-ledger.json` (step `C1`) record the change.
- A resumed run never repeats it: if you remove the setting during a HOLD, it stays removed.
- This is the only setting the gate changes for cron jobs. It never writes into OpenClaw's
  databases or auth stores, and it never holds for this.
- OpenClaw 2026.10.4 runs such a provider on the same key with or without the setting.
  It differs only when a provider environment variable is set as well; the configured key
  then wins. The encrypted backup that a rollback restores holds `openclaw.json` as it was.

The gate leaves these cases to you (the `WARN` lines below stay):

- `auth` is already set (`"oauth"`, `"token"`): only the SecretRef helps;
- the key is only in an agent's model catalog: the gate creates no provider entry;
- the provider has a stored login of its own, or a stored API key that differs from the
  configured one (also doctor's copy of an earlier value): an info line says so and gives
  the command with its cost (it sets that login aside for every run of `<p>`);
- `openclaw.json` uses `$include`: the gate writes nothing, and its cron report covers
  only the providers and agents in `openclaw.json` itself, not those in the included
  files. A `WARN` (precheck, end of the run, `oc-upgrade status`) says so and gives the
  command for a provider with a literal key in an included file:
  `openclaw config set models.providers.<p>.auth api-key`.

Apart from this fixup the gate only reports: it changes no cron job and no auth store, and
never holds. With OpenClaw 2026.10.4 it prints and changes nothing.

- **Precheck** (also `oc-upgrade gate --dry-run`, and `oc-upgrade check` while a
  migration is pending): one `WARN [gate] cron job '<name>' (<id>): …` per enabled
  agent-turn job without a recorded account whose model or a fallback would use a stored
  login or AWS SDK credentials, counting the logins doctor creates from literal keys
  during this migration, after the gate's own config fixup (above). The models are
  chosen as OpenClaw does: the job's own model, else a `subagents.model` (the agent's,
  then `agents.defaults.subagents.model`), else the agent's model, else the default; the job's own fallbacks, else those of that
  `subagents.model`, of the agent or of the defaults (an agent whose model is the same
  `provider/model` string as the default keeps the default fallbacks). It names the
  affected models, each with what it would run on (a stored login, the literal key doctor
  copies, or AWS SDK credentials), and says either that every run is refused (the job's
  own model is one of them) or that the job keeps working on its own model and stops at
  the first such fallback when that model fails (with `$include`: as far as `openclaw.json`
  itself shows). An `openai/…` model on the **Codex runtime** is marked: OpenClaw runs an
  `openai/…` model there when the Codex plugin (`@openclaw/codex`) is installed and not
  disabled and `openclaw.json` sets no other runtime for it (`agentRuntime`), no route
  (`api` or `baseUrl` on `models.providers.openai` or its model row; also
  `OPENAI_BASE_URL` for the gateway), no request `params` for it and no
  `cloudWorkers.requiredProfile`. With a route of your own OpenClaw decides by the
  endpoint; the gate leaves such a model unmarked. Before OpenClaw refuses a model on the
  Codex runtime, Codex signs in with the stored login and looks up the account and its
  models (for a ChatGPT login at chatgpt.com), unless an earlier lookup of the gateway
  already loaded them. If that lookup fails, OpenClaw counts the model as failed, not as
  refused, and goes on to the next fallback, so the job can then stop at a later fallback
  instead. Without network the lookup does not fail fast: in the 11.4 host rehearsal the run
  waited on it for over 10 minutes (with an expired login) before the gateway was stopped (`… openai/gpt-5.5 runs on the Codex runtime, so before
  that refusal Codex signs in with the stored login …`; in the list of the other models
  `openai/gpt-5.5 (Codex runtime)`; in `oc-upgrade status` `stops at the fallback
  openai/gpt-5.5 (Codex runtime: …)`). With
  `plugins.entries.codex.config.discovery.enabled: false` Codex looks nothing up, and the
  line stays as for any other model. With `appServer.homeScope: "user"` Codex uses the
  login of its own Codex home instead of the stored login. OpenClaw's own migration
  (2026.11.2 and later) records no account for a job whose own model is set to another
  runtime than `openclaw` (with 2026.11.4 also `agentRuntime: {"id": "codex"}`); its `WARN`
  line says so (`… so OpenClaw 2026.12.8 doctor records no inference account for it …`).
  From 2026.11.10 it binds a job on the Codex runtime (`agentRuntime: {"id": "codex"}`) when that
  model's first credential is a stored login (openclaw/openclaw#189979); such a job is in
  the info line below, and one it left anyway gets `… its model is set to the codex runtime
  (…): OpenClaw 2026.12.8 doctor records the account of such a job …, but it left this job
  unbound …`.
  Then one `WARN [gate] provider <p>: …`
  line per provider whose literal key is the reason, with the fix (below). Only the job
  id, its name (redacted like the log), model names, provider ids and config paths are
  shown, no prompt, no account and no key.
- **With OpenClaw 2026.11.2 and later** (2026.12.8), whose doctor records the
  account of a job's own model itself, the precheck splits the jobs:
  - the jobs whose own model is on a stored login get one info line instead of their
    `WARN` lines: `1/8 info: N enabled cron job(s) without a recorded inference account
    run their own model on a stored login: …; OpenClaw 2026.12.8 doctor records that
    account during the migration (openclaw/openclaw#172792) when an eligible account fits
    (with several, the one a run would take now), and their fallbacks on other providers
    then run on live credentials, as in an interactive run (openclaw/openclaw#196539); the
    gate reports the jobs doctor leaves after the migration` (with 2026.11.4 the same
    account, but `… but then refuses their fallbacks to other providers …`). If that
    login would be doctor's copy of a literal key, the line says so and points at the
    `provider <p>: …` line, which says how to keep the key configured instead;
  - the jobs that only stop at a fallback on a stored login, and the jobs on AWS SDK
    credentials, keep their `WARN` lines, and the closing note says `… the add-on changes
    nothing for these jobs …; OpenClaw 2026.12.8 doctor records only the account of a
    job's own model: …`: doctor binds none of them.

  The readiness section of `oc-upgrade gate --dry-run` and `oc-upgrade check` shows the
  same split in two `cron inference accounts:` lines. An info line names the jobs that
  reach a key-fixed model only after a fallback that stays refused (their `WARN` lines
  follow); a job doctor binds is not among them: its own model runs, and once it is bound
  a fallback to another provider, also the key-fixed one, runs on live credentials with
  2026.12.3 (with 2026.11.4 it is refused). After the migration the end of the run and
  `oc-upgrade status` name every job that has a recorded account, disabled ones too (no
  account id). From 2026.12.3 the line says that OpenClaw uses that one account only for
  the job's candidates on its provider (`info: N cron job(s) … have a recorded inference
  account …: OpenClaw 2026.12.8 uses that one account only for their candidates on its
  provider; their fallbacks on other providers run on live credentials, as in an
  interactive run (openclaw/openclaw#196539; there is no account per fallback): '<name>'
  (<id>) on <provider>; …`); with 2026.11.4 it lists the fallbacks OpenClaw refuses
  (`… on <provider>, refused: <provider/model>, …`). OpenClaw keeps a recorded account
  when the job's model changes later without `@<profileId>` (an edit with `--model
  <provider/model>`, or a new default model that the job inherits). If the job's own
  model is then on another provider than the account's, 2026.12.3 runs that model on
  live credentials too, and the same info line names it (`… its own model … is on another
  provider, so it runs on live credentials too`). With 2026.11.4 OpenClaw refuses that
  model and tries only the fallbacks on the account's provider; such a job gets a `WARN`
  instead (`cron job '<name>' (<id>): its own model … is on …, not on its recorded
  inference account's provider …`), and the fix is `openclaw automations edit <id>
  --model <provider/model>@<profileId>`; dropping fallbacks does not help. A record that
  names no provider gets a `WARN` with every version.
- **Skill Workshop's retired weekly curator** (its jobs, for example
  `skill-collection-review-main`, with a `skill-collection-review:` declaration or the old
  `skillCollectionReview` payload) is left out too: OpenClaw 2026.10.10+ doctor deletes
  these jobs during the migration and creates no replacement. One `1/8 info: N enabled cron
  job(s) of Skill Workshop's retired weekly curator …` line names them; the config fixup
  does not count them.
- **Jobs of an agent that `openclaw.json` does not configure** are left out: OpenClaw
  cancels their runs anyway ("cron job agent is unavailable"). Agent ids are compared as
  OpenClaw compares them (`Haus Agent` in `agents.list` owns the jobs of `haus-agent`). One `1/8 info: N enabled
  cron job(s) belong to agent(s) not configured in openclaw.json …` line names them (again
  at the end of the run and in `oc-upgrade status`). With `$include` the line says that an
  included file may configure them (it is not checked).
- **After the migration** the gate reads the migrated jobs again: the `7/8
  postconditions` line counts them, the end of the run repeats the warnings (with the
  provider lines), and `oc-upgrade status` lists them. With OpenClaw 2026.11.2 and later
  these are the jobs doctor left unbound: the closing note says `… still have no recorded
  inference account after the migration: OpenClaw 2026.12.8 doctor left the jobs whose own
  model is refused (its warnings are in oc-upgrade log); OpenClaw 2026.12.8 doctor records
  only the account of a job's own model: …`, and `oc-upgrade status` describes what the
  bundled version's doctor does.
- **The gateway's warning at start (OpenClaw 2026.11.2 and later).** At every start, and
  again after each change of a `cron.*` setting, the gateway writes to OpenClaw's own
  log (`openclaw logs`, the Control UI's Logs page; not the add-on log) for unbound
  agent-turn cron jobs, enabled or not, whose model is not on a CLI runtime or a keyless
  local provider: `cron: automation has no recorded inference account; run openclaw
  doctor --fix before its next scheduled run …`.
  - **With 2026.12.8** (openclaw/openclaw#195905) it writes this only for a
    job whose own model's first credential is not a configured key: a stored login, AWS
    SDK credentials, or none at all (a key variable that is missing for the gateway). A
    job on a key in `models.providers.<p>.apiKey` (a literal key with `auth: "api-key"`,
    as the gate's fixup sets it, a `${VAR}` reference or a SecretRef) or in a variable
    that is set gets no warning. The check stops after 5 s in all (`cron: startup
    inference diagnostics reached their time budget; N jobs were not checked. Run openclaw
    doctor --lint for a complete check.`), and a job it cannot judge gets `cron: legacy
    inference account readiness could not be determined; inspect it with openclaw doctor
    --lint …`. `openclaw doctor --lint` is allowed in the add-on and checks every job. The
    end of the run and `oc-upgrade status` name only the jobs whose own model is on a key
    from the environment (`N cron job(s) … run their own model on a key from the
    environment (<p>: a gateway_env_vars entry such as OPENAI_API_KEY or GEMINI_API_KEY)
    and have no recorded inference account …`): the gate cannot see whether the variable
    is set for the gateway; while it is missing the job has no credential, fails when it
    runs, and gets the warning.
  - **With 2026.11.4** the warning also covers jobs whose own model runs on a configured
    key or a key from the environment. For those it is expected and harmless: doctor
    leaves such jobs unbound on purpose, and their own model runs on that key. The end of
    the run and `oc-upgrade status` name them in one info line (`N cron job(s) … run their
    own model on a configured key … Expected and harmless …`).

  The wrapper refuses `openclaw doctor --fix`, and its add-on equivalent, `oc-upgrade
  retry --doctor`, would not record an account for these jobs either, so the warning
  stays; nothing to do. A fallback of such a job on a stored login still stops its chain
  (the `WARN` lines above).
- **What to do**, in this order:
  1. **A literal key** (`provider <p>: …` line, where the gate could not set it itself,
     see above): after the start, run
     `openclaw config set models.providers.<p>.auth api-key` (no restart needed;
     for a provider key that is no identifier, the path is quoted, for example
     `'models.providers["my.glm"].auth'`, as the line prints it). OpenClaw then runs
     `<p>` on the configured key, not on the stored copy, and the job keeps its
     fallbacks; the add-on's rehearsal on 2026.10.10 confirmed it. OpenClaw 2026.10.4
     accepts the setting too, so you can set it before the update: there it changes
     nothing unless the provider also has a stored login or a key in the environment,
     which the configured key then outranks. Without it, OpenClaw's own migration
     (2026.11.2 and later, so in the gate's doctor passes with 2026.12.8)
     ties the jobs whose own model is on `<p>` to doctor's copy (item 5): where the gate
     cannot set it, set it on the version you update from, before the update.
  2. **Or an env SecretRef**: add the key as a `gateway_env_vars` entry (for example
     name `GLM_API_KEY`) and restart the add-on, then run `openclaw config set
     models.providers.<p>.apiKey '{"source":"env","provider":"default","id":"GLM_API_KEY"}'
     --strict-json`. Doctor then copies nothing, and OpenClaw runs `<p>` on the key from
     the environment. The rehearsal verified this object form; OpenClaw reads an
     upper-case `"${GLM_API_KEY}"` string the same way. With `auth: "oauth"` or `"token"`
     the line offers only this way (`"api-key"` would change how OpenClaw sends the key).

     If the provider has a stored login of its own (a subscription login, a token or another
     API key; the line then says `runs <p> on a stored login of its own`), that login is
     the reason, not doctor's copy. Items 1 and 2 then set it aside for every run of `<p>`,
     not only for cron jobs (for a subscription: the metered API key instead). To keep the
     login, drop that fallback (item 4) or bind the job's own model (item 5).
  3. **A key only in an agent's model catalog** (`models.json`): declare it in
     `openclaw.json` instead, as `models.providers.<p>.apiKey` with `auth: "api-key"`, or
     as an env SecretRef (`auth: "api-key"` alone does not help there: it needs the key in
     `openclaw.json`).
  4. **A fallback on a stored login** (the job's own model needs no account: `… keeps
     working, but when it fails … stops at the fallback …`). OpenClaw's own migration
     (2026.11.2 and later, also 2026.12.8) does not change this: it records
     only the account of the job's own model, so the job stays unbound and that fallback
     stays refused. Either do without the fallback:
     after the start, `openclaw automations edit <id> --fallbacks <list>` without it (the
     job's own list replaces the agent's and the default fallbacks). Or run that provider
     on a configured key (an env SecretRef, or a literal key with `auth: "api-key"`):
     every run of that provider, not only cron, then uses that key instead of its stored
     login (for a subscription login: the metered API key). Do not bind the fallback with
     `@<profileId>`: that makes it the job's own model. On AWS SDK credentials, see below.
  5. **Bind the job's own model**, for the job's own model on a stored login (a
     subscription login, a token or a stored API key without one in `openclaw.json`):
     after the start, `openclaw automations edit <id> --model
     <provider/model>@<profileId>` records the account (and makes that model the job's
     model). With 2026.12.8 only the job's candidates on that provider use
     the recorded account; its fallbacks on other providers run on live credentials, as
     in an interactive run (openclaw/openclaw#196539; there is no account per fallback).
     The binding still ties the job to that one account: once it is signed in again,
     replaced or removed, OpenClaw refuses the job's candidates on that provider until you
     bind it again. With 2026.11.4 this was the last resort: the job then ran only on that
     account's provider, and its fallbacks to other providers were refused
     (openclaw/openclaw#192463). 2026.12.8 doctor records the account of such
     a job itself during the migration, when it can tell which account fits; bind by hand
     only a job doctor left (its warnings are in `oc-upgrade log`).

  `openclaw config set` is refused while a HOLD is active (the wrapper allows only
  `config validate|get|file|schema`): then edit `openclaw.json` by hand, or set it after
  the migration. Deleting doctor's copy (`<p>:default`) does not help: the next `doctor
  --fix` copies the key again; neither do `auth.order` or `auth.profiles` entries.

  A model on AWS SDK credentials (`models.providers.<provider>.auth: "aws-sdk"`) cannot
  be recorded as a job's account: `@<profileId>` needs a stored login, and OpenClaw's own
  migration (2026.11.2 and later) leaves such a job as it is. Give the job a model whose provider
  runs on a configured key (see above), or a local model, after the start: `openclaw
  automations edit <id> --model <provider/model>`; when the AWS SDK model is only a
  fallback, `--fallbacks <list>` without it (the job's own list replaces the agent's and
  the default fallbacks).

#### Official plugins follow OpenClaw's version

OpenClaw publishes its official npm plugins (`@openclaw/codex`, `@openclaw/acpx`,
`@openclaw/brave-plugin`, …) with every release, in the same version, and each requires
that OpenClaw version or later. OpenClaw's doctor (`doctor --fix`, in the gate's doctor
passes) itself brings the enabled official plugins of its catalog (codex, acpx, Brave, …)
to the bundled release, from npm (a recorded pin newer than the release is kept); it
skips disabled ones, and a fetch that fails is only a warning in the doctor log. 2026.11.13
recorded codex at the exact version (`@openclaw/codex@2026.11.13`) and the acpx and Brave
installs it updated without a version (`@openclaw/acpx`); the plugin step below compares
the installed versions, so both count. From 2026.12 the running gateway also brings the
installed official plugins to its own version, about a minute after every start, and
rewrites their install records
([OpenClaw 2026.12.3](#openclaw-2026123-0599-full1), "Plugin maintenance by the gateway");
that is OpenClaw's own step, and the add-on's step below still runs before it. The
add-on catches what doctor left behind (failed or consent-deferred fetches, install
records doctor does not treat as official npm installs, package-id migrations) at start,
after the migration gate (if one runs) and before the gateway starts, never during a HOLD:

- **Brave** (`@openclaw/brave-plugin`, web search) is installed in the bundled OpenClaw's
  version, once per version (marker `/config/.openclaw/.brave_plugin_<version>`), as before.
- **The other enabled official plugins** (`oc-upgrade plugins-sync`): it reads
  `openclaw plugins list --json` (which names no package) together with OpenClaw's install
  records in `state/openclaw.sqlite`: a plugin installed from npm whose package is
  `@openclaw/…` (from its install record, the recorded install spec or its install path
  `…/node_modules/@openclaw/<name>`) counts, a bundled plugin, a plugin on a load path and
  other npm scopes do not. Before the first update it asks the npm registry, with OpenClaw's
  npm settings, whether it serves the first of them in the bundled version (`npm view`, at
  most 30 seconds). Without an answer (offline, a blocked registry) it updates nothing and
  prints one line (`WARN: Official plugins not updated: the npm registry did not confirm
  …`, with the plugins and their versions); the gateway starts at
  once and the next start tries again. Otherwise each enabled one older than the bundled
  OpenClaw is updated with `openclaw plugins update <package>@<version>`, and the plugin
  list is read again to confirm the version. It never downgrades (a newer plugin is left as is, with a `WARN`)
  and leaves disabled plugins alone. Only when the list confirms every enabled one at the
  bundled version, and shows every npm install OpenClaw recorded, does it record
  `/config/.openclaw/.plugin_cohort_<version>` and not run again for that version
  (`INFO: Official plugins match OpenClaw <version>: @openclaw/codex 2026.10.4 -> <version>,
  @openclaw/acpx <version>.`, each plugin with its version, `->` for the ones it updated). Otherwise the next start reads the
  list again: after a failed update, with a newer plugin (the `WARN` repeats), or when the
  list does not show a recorded install (`WARN: OpenClaw recorded the npm install of …`;
  `openclaw plugins doctor` reports why OpenClaw does not load it).
  If an update fails or times out, the plugin keeps its version, the start goes on with a
  `WARN`, and the next start tries again: restart the add-on (`openclaw plugins update
  <package>@<version>` by hand is refused while the gateway runs, with OpenClaw 2026.11.4 as
  with 2026.12.3: the command needs the state to itself). OpenClaw 2026.10.10 to 2026.11.4 still load `@openclaw/codex` from
  2026.9.7 on. The bundled 2026.12.27 loads it only from 2026.11.5-beta.1 on, or at exactly
  its own version (openclaw/openclaw#192760), so the Codex plugin of `0.5.94-full6`
  (2026.11.4) is unavailable until it is updated. The `WARN` then says so (`… OpenClaw
  2026.12.27 does not load it below 2026.11.5-beta.1, so it is unavailable until it is
  updated …`), and so does an extra `WARN` when the registry did not answer.
  `@openclaw/acpx` and the Brave plugin have no such minimum.
  Each update may take 5 minutes, and none starts more than 10 minutes into the step
  (the others wait for the next start). An add-on stop during the step ends the running
  update with its npm processes; the next start tries again.

The precheck of a gate run lists the installed official plugins (`1/8 info: official
plugins: …`). `oc-upgrade check` warns about an enabled official plugin below the minimum
the bundled OpenClaw loads (`WARN: @openclaw/codex 2026.11.4 is below the minimum version
OpenClaw 2026.12.27 loads (2026.11.5-beta.1), so the plugin is unavailable until it is
updated; …`, exit code 4): before the migration the gate's doctor and the plugin step
after it update it; after the migration the line says to restart the add-on, whose plugin update step runs before the gateway. Enabled and disabled follow OpenClaw's own rules: a plugin is disabled by
`plugins.entries.<id>.enabled: false`, and also by `plugins.enabled: false`, by
`plugins.deny`, by a non-empty `plugins.allow` that does not list it, or when its channels
are all disabled (`openclaw plugins list` shows it as disabled; the add-on leaves it
alone). `oc-upgrade status` compares the versions of the enabled ones with the
bundled OpenClaw (not only the marker): `enabled ones synced to OpenClaw <version>` (or
`at`, before the step ran), `not yet at OpenClaw <version>: …` (the next start updates
them; during a HOLD the line says that they are updated at the first start after the HOLD
is cleared, after the gate, whose doctor passes update them too), `newer than OpenClaw <version>, left as is: …`, or `not at OpenClaw <version>: …`
for a plugin you enabled after the step ran for that version: delete the marker file the
line names and restart the add-on, or update it by hand (during a HOLD the line says to do
that once the HOLD is cleared). When the postconditions of a
gate run find an enabled official plugin older than the bundled OpenClaw (`WARN: plugin
<id> is …`), the gate deletes that marker, so the step after the gate updates it. The image build checks that `@openclaw/brave-plugin`, `@openclaw/codex` and
`@openclaw/acpx` exist on npm in the pinned OpenClaw version. These updates, doctor's and
the add-on's, download from npm while the add-on runs (see SECURITY.md, "Third-Party
Skills & Supply Chain").

What OpenClaw leaves beside the plugins, the add-on reports and never deletes:

- **Install leftovers.** OpenClaw installs a plugin through a work directory in
  `/config/.openclaw/npm/projects/` (also `extensions/`, `git/`):
  `.openclaw-install-stage-XXXXXX` and `.openclaw-install-rollback-XXXXXX` remain only when
  an install or update was interrupted (for example a doctor pass that was stopped), and
  OpenClaw does not remove them later; `.openclaw-install-backups/` keeps the previous
  version of a plugin whose update failed or was interrupted. They are no plugins: after
  doctor pass 2 the gate warns `plugin install leftovers: …`, and `oc-upgrade status`
  lists them. Delete them by hand while OpenClaw is not installing plugins (no doctor or
  `plugins` command running), the backups once the plugins work.
- **Plugin captures** (`/config/.openclaw/tmp/plugin-captures/<id>/`). When OpenClaw
  admits a plugin with native files (codex, acpx, …, for example after doctor updated it),
  it keeps a checked copy of those files there, which its install records refer to. Most
  of it consists of hard links to the installed plugin files, so `du` shows the plugin's
  size (over a gigabyte with codex and acpx) while the extra disk space is small; `oc-upgrade status`
  shows both (`… of their own, … in hard links …`). It is live data: OpenClaw removes a
  capture itself once no plugin install refers to it (at gateway start and in `doctor
  --fix`). The add-on does not delete it and does not leave it out of backups: OpenClaw
  does not rebuild a capture its install records still refer to, so a restore needs it.

#### OpenClaw 2026.12.27 (`0.5.99-full14`)

`0.5.99-full14` bundles OpenClaw 2026.12.27 (published 2027-01-01) instead of 2026.12.25
(`0.5.99-full13`, released 2027-01-01); 2026.12.26 was skipped, and its changes come along. The database
schemas stay (state 42, agent 48), and so do the Node requirement and security floor (Node 24.24.0 or
26.15.1), acpx 0.27.2 and the Codex app-server 0.180.0. Among the exact dependencies only `@openclaw/ai`
changes. No configuration key is renamed. The changelog has no section for breaking changes, but 2026.12.26
asks direct gateway clients to check one setting before the upgrade (first point of the list below). The
start script, the gate, the wrapper and the options are those of `0.5.99-full13`. The version number stays
`0.5.99`; `-full14` counts this fork's fourteenth release on it.

**What the update does.** From `0.5.99-full13` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full13` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again). Then the add-on brings the official plugins to 2026.12.27 and
the gateway starts. **Rollback:** as before, the first start writes `openclaw.json`, and afterwards
both the image of `0.5.99-full13` (state guard) and OpenClaw 2026.12.25 itself refuse a config last
written by 2026.12.27. Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).

**From `0.5.99-full12` you can skip `0.5.99-full13`:** the runbook below applies with `0.5.99-full12` and
2026.12.24 in steps 1, 3 and 5 (rehearsed), and the changes described in
[OpenClaw 2026.12.25](#openclaw-20261225-0599-full13) come with it. From `0.5.99-full9` to
`0.5.99-full11` the same applies with that version (and its OpenClaw) and the sections in between. From
older versions first follow the section of `0.5.99-full9`, with `0.5.99-full14` in place of
`0.5.99-full9`.

Where this documentation describes the behaviour of 2026.12.25 or earlier (read in source or seen in a
rehearsal), it was not checked again with 2026.12.27 unless the list below says so. The modules the gate
and the wrapper rely on were compared with 2026.12.25: the state upgrade's recovery naming, the
command-owner check and the launcher's Node checks are unchanged, and the wrapper refuses `openclaw update`
and `openclaw --update` as before.

**Changes to watch in 2026.12.26 and 2026.12.27.**

- **Direct gateway clients that create sessions** (2026.12.26, #236499): `sessions_create` is now blocked by
  default for HTTP `/tools/invoke` and WebSocket `tools.invoke`. If a client of yours (a Home Assistant
  automation, a script) calls it there, add `sessions_create` to `gateway.tools.allow` before the update
  and keep the existing entries; otherwise the call ends with `404` (seen in the rehearsal). Agents that
  use the tool in a chat and the add-on itself are not affected.
- **Telegram:** the final answer arrives when Telegram rejects a live preview, and approval buttons show
  with a localhost dashboard (#236309, #210920); polling resumes after a TLS record error (#222233); first
  messages, commands and buttons stay in the right topic of a direct chat (#229747, #236251, #237452).
- **Automations:** overdue jobs no longer wait behind a long agent turn or a channel plugin reload (#211450,
  #236593, #237329), and a job whose tool request is empty reports a failure (#219917).
- **Chats:** a chat reset keeps tools disabled and sending restricted where they were (#177553), and `/model`
  no longer picks a near match for a model that is not allowed (#204108).
- **Command line:** a pairing channel or MCP tool filter given as an empty value is rejected (#232871).
- **Gateway:** it stays responsive through repeated config reloads (#238141, #236919) and starts after an
  interrupted agent deletion (#236159).
- **Unchanged:** the four problems the add-on patches (below), and the behaviour changes of 2026.12.21 to
  2026.12.25.

**Patch set.** `oc-patches/2026.12.27/` keeps the four patches of the set for 2026.12.25; none is fixed
upstream. The edits are the same. `memory-search-DLEjTOap.mjs` and the code of `send-Dajg1GdX.mjs` are
unchanged; `fetch-transport-6k5SSLaF.mjs` gained the retry after a TLS record error and exports its names
under new letters, so the added import in `send-Dajg1GdX.mjs` was derived again; `bot-message-BKz4olhF.mjs`
changed only outside the patched region. The Telegram setup probe copy and the module with
openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) are byte-identical to 2026.12.25.
`oc-patches/2026.12.25/` stays for rollback and emergency builds.

**Rehearsal.**

Two sandbox runs with synthetic data, side by side, with network access only to the npm registry: the
state the `0.5.99-full13` rehearsal left (`0.5.99-full13` → `0.5.99-full14`), and a `0.5.99-full12` state
updated directly (`0.5.99-full12` → `0.5.99-full14`). Both gates ended with `[gate] done: MIGRATED
2026.12.27` after 4m13s (mode `bump` with the encrypted-backup check; state 42 and both agents 48; doctor
passes of 2m20s and 58s, and 2m19s and 58s, all exit 0; no pre-migration copy by doctor, no config change
in the second pass; free space needed 6.6 GiB), with the same info and `WARN` lines as for 2026.12.25.
Right after the gate `@openclaw/acpx`, `@openclaw/codex` and the Brave plugin were at 2026.12.27; the
second start needed no gate, and the gateway was ready 19 seconds after it began to load its
configuration. All twelve automations were kept. Gateway token as an env SecretRef: the rendered page
carried the resolved token and the gateway accepted it (401 for a wrong or missing token); no new file
held it. `/tools/invoke` answered `session_status` and refused `sessions_create` with 404. An invalid
value planted in `openclaw.json` ended the gateway with exit code 78, and the add-on held with the key
named in the log. The npm install matched the published package file by file, and no package of the
image's tree is newer than the cutoff. On a copy of the migrated state the image of `0.5.99-full13`
stopped in its state guard (`openclaw.json was last written by OpenClaw 2026.12.27, but this image ships
2026.12.25`) and OpenClaw 2026.12.25 started directly refused its gateway (`… this OpenClaw binary
(2026.12.25) is older than the config last written by OpenClaw 2026.12.27.`). Harnesses on the patched
dist 49/49; the unpatched dist fails 12 of the 37 Telegram hotfix cases and 4 of the 7 reply cases.

**Runbook from `0.5.99-full13` (OpenClaw 2026.12.25) to `0.5.99-full14` (OpenClaw 2026.12.27).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full13`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.25 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full13`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full13` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full14` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full13)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.27 …`; then the add-on brings the
   official plugins to 2026.12.27 (`INFO: Official plugins match OpenClaw 2026.12.27: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.27).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a long voice reply (text first, then the voice message), memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.25 (`0.5.99-full13`)

`0.5.99-full13` bundles OpenClaw 2026.12.25 (published 2026-12-31) instead of 2026.12.24
(`0.5.99-full12`, released 2026-12-31). The database schemas stay (state 42, agent 48), and so do the
Node requirement and security floor (Node 24.24.0 or 26.15.1), acpx 0.27.2 and the Codex app-server
0.180.0. Among the exact dependencies only `@openclaw/ai` changes. The changelog has no section for
breaking changes and no configuration key is renamed; its upcoming deprecations concern plugin interfaces
the add-on does not use. The start script, the gate, the wrapper and the options are those of
`0.5.99-full12`. The version number stays `0.5.99`; `-full13` counts this fork's thirteenth release on it.

**What the update does.** From `0.5.99-full12` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full12` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again). Then the add-on brings the official plugins to 2026.12.25 and
the gateway starts. **Rollback:** as before, the first start writes `openclaw.json`, and afterwards
both the image of `0.5.99-full12` (state guard) and OpenClaw 2026.12.24 itself refuse a config last
written by 2026.12.25. Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).

**From `0.5.99-full11` you can skip `0.5.99-full12`:** the runbook below applies with `0.5.99-full11` and
2026.12.22 in steps 1, 3 and 5 (rehearsed), and the changes described in
[OpenClaw 2026.12.24](#openclaw-20261224-0599-full12) come with it. From `0.5.99-full10` or
`0.5.99-full9` the same applies with that version (and its OpenClaw) and the sections in between. From
older versions first follow the section of `0.5.99-full9`, with `0.5.99-full13` in place of
`0.5.99-full9`.

Where this documentation describes the behaviour of 2026.12.24 or earlier (read in source or seen in a
rehearsal), it was not checked again with 2026.12.25 unless the list below says so. The modules the gate
and the wrapper rely on were compared with 2026.12.24: the state upgrade's recovery naming, the
command-owner check, the launcher's Node checks and the cron model fallback rules the migration follows
are unchanged. New in the state upgrade: a gateway start stops when the selected config changes while it
runs (`The selected config changed during startup …`); the next start reads the new one.

**Changes to watch in 2026.12.25.**

- **Only the owner and administrators can change an automation** (#232117, #235573), and scheduled runs
  keep to their owner's current tool and app limits (#234966). An agent that edits an automation another
  person or agent created can now be refused.
- **Exit code 78 for an invalid configuration after an update** (#235391): the add-on holds on 78 as
  before (HOLD `exit78`): OpenClaw stays stopped, the log names the key, the add-on page and the
  terminal stay available. Fix the key, then `oc-upgrade retry` and restart the add-on.
- **Automations:** jobs can retry after the host wakes, recurring jobs no longer repeat a webhook after a
  restart (#234725, #235441), and a timed-out automation stops its background commands (#235789).
- **Chats:** completed answers survive a gateway restart during delivery (#235422); long turns save
  memory notes before each summary (#235491); subagent results stay in the chat when you switch models
  (#235394). Telegram keeps progress and partial replies in one preview and splits long messages without
  breaking emoji or accented letters (#235957, #235743).
- **Startup:** the first message after a start no longer waits while unrelated plugins are copied
  (#230968).
- **Unchanged:** the four problems the add-on patches (below), and the behaviour changes of 2026.12.21 to
  2026.12.24.

**Patch set.** `oc-patches/2026.12.25/` keeps the four patches of the set for 2026.12.24; none is fixed
upstream. All patched modules are unchanged apart from chunk names (`memory-search-BEpvPQ4s.mjs`,
`send-BrnIQWDj.mjs`, `fetch-transport-Bq4q4KRK.mjs`, `bot-message-BZ4PqJBc.mjs`), with the same edits; the
Telegram setup probe copy and the module with openclaw/openclaw#190863
(`dist/plugin-node-capability-BFk_C7G2.mjs`) are byte-identical to 2026.12.24. `oc-patches/2026.12.24/`
stays for rollback and emergency builds.

**Rehearsal.**

Two sandbox runs with synthetic data, side by side, with network access only to the npm registry: the
state the `0.5.99-full12` rehearsal left (`0.5.99-full12` → `0.5.99-full13`), and a `0.5.99-full11` state
updated directly (`0.5.99-full11` → `0.5.99-full13`). The gates ended with `[gate] done: MIGRATED
2026.12.25` after 4m08s and 4m06s (mode `bump` with the encrypted-backup check; state 42 and both agents
48; doctor passes of 2m15s and 59s, and 2m15s and 57s, all exit 0; no pre-migration copy by doctor, no
config change in the second pass; free space needed 6.6 GiB), with the same kinds of info and `WARN`
lines as for 2026.12.24. Right after the gate `@openclaw/acpx`, `@openclaw/codex` and the Brave plugin were at
2026.12.25; the second start needed no gate, and the gateway was ready 15 seconds after it began to load
its configuration. All twelve automations were kept. Gateway token as an env SecretRef: the rendered page
carried the resolved token and the gateway accepted it (401 for a wrong or missing token); no new file
held it. An invalid value planted in `openclaw.json` ended the gateway with exit code 78, and the add-on
held with the key named in the log. The npm install matched the published package file by file, and no
package of the image's tree is newer than the cutoff. On a copy of the migrated state the image of
`0.5.99-full12` stopped in its state guard (`openclaw.json was last written by OpenClaw 2026.12.25, but
this image ships 2026.12.24`) and OpenClaw 2026.12.24 started directly refused its gateway (`… this
OpenClaw binary (2026.12.24) is older than the config last written by OpenClaw 2026.12.25.`). Harnesses on
the patched dist 49/49; the unpatched dist fails 12 of the 37 Telegram hotfix cases and 4 of the 7 reply
cases.

**Runbook from `0.5.99-full12` (OpenClaw 2026.12.24) to `0.5.99-full13` (OpenClaw 2026.12.25).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full12`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.24 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full12`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full12` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full13` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full12)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.25 …`; then the add-on brings the
   official plugins to 2026.12.25 (`INFO: Official plugins match OpenClaw 2026.12.25: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.25).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a long voice reply (text first, then the voice message), memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.24 (`0.5.99-full12`)

`0.5.99-full12` bundles OpenClaw 2026.12.24 (published 2026-12-30) instead of 2026.12.22
(`0.5.99-full11`, released 2026-12-28); 2026.12.23 was skipped, its changes come with 2026.12.24. The
database schemas stay (state 42, agent 48), and so do the Node requirement and security floor (Node
24.24.0 or 26.15.1) and the Codex app-server 0.180.0. Among the exact dependencies only `@openclaw/ai`
changes; `@openclaw/acpx` now pins acpx 0.27.2, and the image's global acpx CLI follows it (0.26.0
before). The changelogs have no section for breaking changes and no configuration key is renamed; their
upcoming deprecations concern plugin interfaces the add-on does not use. The start script, the gate and
the wrapper are those of `0.5.99-full11` with two changes described below. The version number stays
`0.5.99`; `-full12` counts this fork's twelfth release on it.

**What the update does.** From `0.5.99-full11` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full11` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again). Then the add-on brings the official plugins to 2026.12.24 and
the gateway starts. **Rollback:** as before, the first start writes `openclaw.json`, and afterwards
both the image of `0.5.99-full11` (state guard) and OpenClaw 2026.12.22 itself refuse a config last
written by 2026.12.24. Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full10` the runbook
below applies with `0.5.99-full10` and 2026.12.21 in steps 1, 3 and 5, and the changes described in
[OpenClaw 2026.12.22](#openclaw-20261222-0599-full11) come with it; from `0.5.99-full9` likewise, with
the changes of [OpenClaw 2026.12.21](#openclaw-20261221-0599-full10) too. From older versions first
follow the section of `0.5.99-full9`, with `0.5.99-full12` in place of `0.5.99-full9`.

Where this documentation describes the behaviour of 2026.12.22 or earlier (read in source or seen in a
rehearsal), it was not checked again with 2026.12.24 unless the list below says so. The modules the
gate and the wrapper rely on were compared with 2026.12.22: the state upgrade and its recovery naming,
the automatic config repair, the command-owner check, the settled-exit watchdog and the maintenance
commands, the launcher's Node checks, the update store and the cron model fallback rules the migration
follows behave as before for the add-on.

**Changes to watch in 2026.12.23 and 2026.12.24.**

- **Plugin install leftovers are cleaned up by OpenClaw** (2026.12.24): a ready gateway deletes
  `.openclaw-install-stage-*` and `.openclaw-install-rollback-*` directories older than 24 hours in its
  plugin, npm-project, hook and git-checkout folders, about half a minute after it is ready and then
  hourly (`[gateway] cleaned N unfinished plugin install(s)`). The gate's warning about such
  directories says so from this version (runtime capability `abandoned_installs_cleaned`); directories
  directly under `git/` are still for you to delete.
- **Rollback of a failed upgrade keeps chats and restores `HEARTBEAT.md`** (#230670): this applies to
  OpenClaw's own release trials, which the add-on does not run (its image is fixed and `openclaw
  update` is blocked); a rollback of the add-on is still the encrypted Home Assistant backup.
- **Tool Search per agent** (2026.12.24): `agents.entries.<id>.tools.toolSearch` can turn Tool Search on
  for one agent although the add-on keeps `tools.toolSearch` off; the add-on does not set or check it.
- **Plugin and skill installs show an install card** to review before they start (#231503); Telegram
  can be linked to a new bot with a one-time link and told whether it may see ordinary group messages
  (#231839).
- **Fixes you may notice:** a message sent while a reply finishes no longer loses its turn (#231138);
  messages written offline wait for a busy chat (#231118); summaries of long chats can use your
  fallback models on a rate limit (#233035); after an update OpenClaw tells you if an enabled plugin
  failed to load (#232163); Control UI tabs left open during an update load the new version (#233782);
  memory search finds Chinese, Japanese and Korean terms inside longer strings and keeps short words
  such as EU or UK; doctor keeps people listed by name or number when it repairs direct-message
  settings (#233317).
- **Unchanged:** the four problems the add-on patches (below), and the behaviour changes of 2026.12.21
  and 2026.12.22.

**Add-on changes.** The proxy shim behind the `http_proxy` option did nothing since the start script
began exporting its npm prefix: the shim looked for undici under `/usr/local/lib/node_modules`, where it
is not installed, and left Node's default dispatcher in place. The start script now asks npm for the
image's own global root (`/usr/lib/node_modules`). OpenClaw 2026.12 follows `HTTPS_PROXY` for most of its
own requests anyway, which hid the fault; without `http_proxy` nothing changes. The gate's leftover
warning names the new cleanup (above).

**Patch set.** `oc-patches/2026.12.24/` keeps the four patches of the set for 2026.12.22; none is
fixed upstream. `memory-search.ts` was reorganised (the embedding selection has its own function) but
still hard-codes the 30-day half-life once, so `memory-search-half-life` is derived again with the same
edit (`memory-search-DB9WoqF7.mjs`). The modules of `send-message.ts` and `send-prepared.ts`
(`send-CbbqQB8s.mjs`), `fetch-transport.ts` (`fetch-transport-BDejHy5v.mjs`) and
`bot-message-context.session.ts` (`bot-message-C2EwngnO.mjs`) are unchanged apart from chunk names; the
Telegram setup probe copy moved to `dist/extensions/telegram/.setup/probe-DBiXqXnz.mjs` with an
unchanged `fetch-transport.ts` part and stays listed under `unpatched_copies`. The module with
openclaw/openclaw#190863 is byte-identical to 2026.12.22. `oc-patches/2026.12.22/` stays for rollback and
emergency builds.

**Rehearsal.**

Sandbox run with synthetic data in a rebuilt rehearsal environment (the earlier one was not available):
a state created by `0.5.99-full10` (OpenClaw 2026.12.21) and updated to `0.5.99-full11` by its own gate,
with two agents, twelve automations, memory files, chat sessions, a Telegram account with a fake token and
an MCP server, and the gateway token as an env SecretRef. Network access only to the npm registry. The
gate ended with `[gate] done: MIGRATED 2026.12.24` after 3m28s (mode `bump` with the encrypted-backup
check; state 42 and both agents 48 before and after; doctor passes of 1m51s and 50s, both exit 0, no
pre-migration copy by doctor, no config change in the second pass; free space needed 6.6 GiB). The
precheck printed the same info and `WARN` lines as for 2026.12.22. Right after the gate the add-on brought
`@openclaw/acpx`, `@openclaw/codex` and the Brave plugin to 2026.12.24; the second start needed no gate.
The gateway was ready after 15, 16 and 16 seconds. A stale plugin install directory with an install-style
name, planted two days old, was named by the gate's warning and removed by the gateway about 30 seconds after it was ready. Gateway
token as an env SecretRef and as `${VAR}`: the rendered page carried the resolved token and the gateway
accepted it (401 for a wrong or missing token); no new file held the token. A fresh `0.5.99-full11`
installation (marker `adopted`) updated the same way (3m43s). The npm install matched the published
package file by file, and no package of the resolved tree is newer than the cutoff. On a copy of the
migrated state the image of `0.5.99-full11` stopped in its state guard (`openclaw.json was last written by
OpenClaw 2026.12.24, but this image ships 2026.12.22`) and OpenClaw 2026.12.22 started directly refused
its gateway (`… this OpenClaw binary (2026.12.22) is older than the config last written by OpenClaw
2026.12.24.`). Harnesses on the patched dist 49/49; the unpatched dist fails 12 of the 37 Telegram hotfix
cases and 4 of the 7 reply cases.

**Runbook from `0.5.99-full11` (OpenClaw 2026.12.22) to `0.5.99-full12` (OpenClaw 2026.12.24).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full11`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.22 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full11`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full11` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full12` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full11)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.24 …`; then the add-on brings the
   official plugins to 2026.12.24 (`INFO: Official plugins match OpenClaw 2026.12.24: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.24).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a long voice reply (text first, then the voice message), memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.22 (`0.5.99-full11`)

`0.5.99-full11` bundles OpenClaw 2026.12.22 (published 2026-12-27) instead of 2026.12.21
(`0.5.99-full10`, released 2026-12-26). The database schemas stay (state 42, agent 48), and so do the
Node requirement and security floor (Node 24.24.0 or 26.15.1), acpx 0.26.0 and the Codex app-server
0.180.0. Among the exact dependencies only `@openclaw/ai` changes (2026.12.21 → 2026.12.22). The
changelog has no section for breaking changes, no configuration key is renamed, and its upcoming
deprecations concern plugin interfaces the add-on does not use. The start script, the gate, the wrapper
and the options are those of `0.5.99-full10`. The version number stays `0.5.99`; `-full11` counts this
fork's eleventh release on it.

**What the update does.** From `0.5.99-full10` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full10` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again). Then the add-on brings the official plugins to 2026.12.22 and
the gateway starts. **Rollback:** as before, the first start writes `openclaw.json`, and afterwards
both the image of `0.5.99-full10` (state guard) and OpenClaw 2026.12.21 itself refuse a config last
written by 2026.12.22. Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full9` the runbook
below applies with `0.5.99-full9` and 2026.12.19 in steps 1, 3 and 5, and the changes described in
[OpenClaw 2026.12.21](#openclaw-20261221-0599-full10) come with it. From older versions first follow
the section of `0.5.99-full9`, with `0.5.99-full11` in place of `0.5.99-full9`.

Where this documentation describes the behaviour of 2026.12.21 or earlier (read in source or seen in a
rehearsal), it was not checked again with 2026.12.22 unless the list below says so. The commands and
options the add-on uses, the update cleanup's recovery naming, the command-owner check, the
config-copy warning of `openclaw secrets apply`, the env lookup and SecretRef rules behind
`oc-config gateway-token`, the launcher's Node checks and the cron model fallback rules the migration
follows are unchanged.

**Changes to watch in 2026.12.22.**

- **Telegram voice messages refused by the recipient** (openclaw/openclaw#232343): when Telegram
  refuses a voice message (the recipient's voice-message privacy setting), OpenClaw now sends it as an
  audio file instead, except for spoken (text-to-speech) replies, which keep the earlier behaviour.
- **Automations:** recurring automations no longer skip runs that fall due while the gateway starts
  (#231244); one-time reminders fire in the time zone you give instead of UTC (#196165); automation
  owners can stop leftover commands and delete an automation with its chat without admin access
  (#232013).
- **Chats:** long chats keep their first message when they are summarized (#232860); running
  subagents can resume after a gateway restart (#231990); other chats stay responsive during `/reset`
  of a long conversation (#232589).
- **Telegram groups:** `openclaw security audit` and doctor now show who can send messages in Telegram
  groups, topics and direct chats (#220035); a Stop button tap no longer leaves a chat stuck (#232836).
- **Unchanged:** the four problems the add-on patches (below), the behaviour changes of 2026.12.21
  (Dreaming retired, no memory quarantine, stricter shell approvals, `config set --replace`).

**Patch set.** `oc-patches/2026.12.22/` keeps the four patches of the set for 2026.12.21; none is
fixed upstream. The modules of `memory-search.ts`, `fetch-transport.ts` (with the setup probe copy) and
`bot-message-context.session.ts` are unchanged apart from chunk names (`memory-search-DwkJjQh3.mjs`,
`fetch-transport-Um9p5BoY.mjs`, `bot-message-CqYbDQEx.mjs`). In `send-message.ts`
(`send-2oXzz8QT.mjs`) only one statement changed (#232343: no document fallback for a spoken reply), and
`telegram-voice-text-first` makes the same edits as for 2026.12.21. With the new fallback in
`send-prepared.ts` a refused voice message that is not a spoken reply is sent again as a file inside
OpenClaw's own send step, after the text; the patch's branch that keeps the text and does not retry the
audio now applies to spoken replies and to network failures. The module with openclaw/openclaw#190863
(`dist/plugin-node-capability-BFk_C7G2.mjs`) is byte-identical to 2026.12.21. `oc-patches/2026.12.21/`
stays for rollback and emergency builds.

**Verification.**

The sandbox environment of the earlier rehearsals (synthetic state, images) was not available for this
release, so `0.5.99-full11` was checked without a gate run on a synthetic state; the start script, the
gate and the wrapper are unchanged, the schemas are the same and the patched modules changed in one
statement. Checked: the npm install of `openclaw@2026.12.22` with the image's cutoff matched the published
package file by file; the image's patch step (`oc_dist_patch.py`) applied all four patches to it, refuses
a second run and an altered or unlisted copy (`tests/test_dist_patch.py` against the real package); and
the harnesses, run with the installed dependencies in a sandbox without network access, passed on the
patched dist (`telegram_hotfix_2026.12.22.test.mjs` 37/37, `telegram_reply_self_audio.test.mjs` 7/7,
`gateway_capability_path_2026.12.22.test.mjs` 5/5) while the unpatched dist fails 12 of the 37 Telegram
hotfix cases and 4 of the 7 reply cases. Not checked for this release: the gate run, the gateway start,
the landing token and the rollback refusal; they behaved as described in
[OpenClaw 2026.12.21](#openclaw-20261221-0599-full10) on 2026.12.21.

**Runbook from `0.5.99-full10` (OpenClaw 2026.12.21) to `0.5.99-full11` (OpenClaw 2026.12.22).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full10`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.21 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full10`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full10` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full11` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full10)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.22 …`; then the add-on brings the
   official plugins to 2026.12.22 (`INFO: Official plugins match OpenClaw 2026.12.22: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.22).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a long voice reply (text first, then the voice message), memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.21 (`0.5.99-full10`)

`0.5.99-full10` bundles OpenClaw 2026.12.21 (published 2026-12-25) instead of 2026.12.19
(`0.5.99-full9`, released 2026-12-24); 2026.12.20 was skipped, its changes come with 2026.12.21.
The database schemas stay (state 42, agent 48), and so do the Node requirement and security floor
(Node 24.24.0 or 26.15.1), acpx 0.26.0 and the Codex app-server 0.180.0. Among the exact
dependencies `@openclaw/ai`, `@google/genai` (2.32.0 → 3.9.0) and `playwright-core` (1.64.1 →
1.66.0) change, and `markdown-it-emoji`, `music-metadata` and the optional `@openclaw/beam-clean-*`
packages are added. The changelogs have no section for breaking changes and no configuration key is
renamed; the CLI drops `promote-explain`, which the add-on does not use. The start script, the gate,
the wrapper and the options are those of `0.5.99-full9`. The version number stays `0.5.99`;
`-full10` counts this fork's tenth release on it.

**What the update does.** From `0.5.99-full9` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full9` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again). Then the add-on brings the official plugins to 2026.12.21 and
the gateway starts. **Rollback:** as for 2026.12.19, the first start writes `openclaw.json`, and
afterwards both the image of `0.5.99-full9` (state guard) and OpenClaw 2026.12.19 itself refuse a
config last written by 2026.12.21. Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full8` or
`0.5.99-full7` the runbook below applies with that version (and its OpenClaw) in steps 1, 3 and 5,
and the changes described in [OpenClaw 2026.12.19](#openclaw-20261219-0599-full9) (and from
`0.5.99-full7` also [OpenClaw 2026.12.18](#openclaw-20261218-0599-full8)) come with it. From older
versions first follow the section of `0.5.99-full9`, with `0.5.99-full10` in place of
`0.5.99-full9`.

Where this documentation describes the behaviour of 2026.12.19 or earlier (read in source or seen in
a rehearsal), it was not checked again with 2026.12.21 unless the list below says so. The commands
and options the add-on uses, the update cleanup's recovery naming, the command-owner check, the
config-copy warning of `openclaw secrets apply`, the env lookup and SecretRef rules behind
`oc-config gateway-token` and the launcher's Node checks are unchanged.

**Changes to watch in 2026.12.20 and 2026.12.21.**

- **Shell approvals are stricter** (#230900, #230699, #230695): an approval applies to the script
  that actually runs, and standalone assignments and arithmetic loops need approval. An agent may
  ask for approval where it did not before. Details in SECURITY.md.
- **Access and binding checks** (#226294, #227937, #231143): the gateway refuses to save a LAN
  binding with authentication off, pairing codes no longer replace a browser sign-in tied to a
  trusted proxy, and work running on someone's behalf stops when they lose access. The add-on's
  `gateway_auth_mode` is `token` or `trusted-proxy`, never off, so a `lan` binding stays allowed;
  with `trusted-proxy`, sign in through the proxy instead of with a pairing code.
- **`openclaw config set` needs `--replace`** to drop sibling entries when it replaces a whole agent,
  model, channel-account or MCP-server map (#221793). Without it, the other entries stay.
- **Invalid agent IDs are refused** by automation commands, hook changes and cron history filters
  instead of selecting another agent (#230824, #230830, #227644).
- **Cost change for direct Anthropic API-key chats** with `contextPruning.mode: "cache-ttl"`: old
  tool results stay until compaction instead of being cleared at Anthropic (#232350);
  `agents.defaults.contextPruning.anthropicToolClearing: true` restores the old behaviour.
- **Dreaming is retired** (memory-core and memory-lancedb; openclaw/openclaw#222218, whose
  stated reasons are that Dreaming promoted almost nothing in practice and that turning it off would
  still leave its scheduler in every installation): OpenClaw no longer promotes short-term
  memories into `MEMORY.md` or `USER.md`. A manual replacement is **Import memory → From past
  sessions** in the Control UI or `openclaw memory session-backfill` (preview, apply, rollback). Doctor removes `plugins.entries.<plugin>.config.dreaming`
  (config validation reports it as a retired key until then), the Dreaming state rows and machine
  files and the managed `Memory Dreaming Promotion` automation. Memory search, the daily notes and
  the memory files themselves stay. The add-on's migration from 2026.7.x pins Dreaming off; from
  2026.12.20 it no longer writes that pin (runtime capability `dreaming_retired`). If you had turned
  Dreaming on, keep `MEMORY.md` and `USER.md` up to date yourself or with an automation of your own.
- **No more memory quarantine** (openclaw/openclaw#225963): files written after an agent read
  online content are no longer marked `untrusted` or left out of new sessions, and notes kept out
  before are loaded again in private chats the reader may use. This includes a `MEMORY.md` or
  `USER.md` that the log line `excluding USER.md from automatic memory context` named. Review these
  files before the update
  ([Memory provenance](#log-excluding-usermd-from-automatic-memory-context-memory-provenance-is-untrusted)).
- **Telegram media sending rewritten** (openclaw/openclaw#230835): albums, rejected media and long
  captions are handled by new code. The add-on's text-first patch is rewritten on it (below).

**Patch set.** `oc-patches/2026.12.21/` keeps the four patches of the set for 2026.12.19. Each was
checked for whether OpenClaw now does the same itself; none does, so none can be dropped yet:

- `memory-search-half-life` (`memory-search-FIUQTOk_.mjs`): the half-life is still hard-coded at
  30 days, with no config key. Same edit.
- `telegram-fetch-fresh-audio` (`fetch-transport-DrZ9BIK-.mjs`): the fresh-connection send still
  covers only `sendmessage` and `sendrichmessage`. Same edit; the setup probe copy is byte-identical
  to 2026.12.19 and stays listed under `unpatched_copies`.
- `telegram-reply-self-audio` (`bot-message-Buk3OAif.mjs`): not fixed; only the minified locals were
  renamed. Same edit.
- `telegram-voice-text-first` (`send-Bkdgt0Kz.mjs`): upstream still sends a long voice reply audio
  first, loses the text when the voice upload fails on the network, and its voice-privacy fallback
  would send the text a second time after text-first. Rewritten on the new media code with the same
  four edits; it applies only to a single voice item with follow-up text, and multi-attachment,
  split and rejection handling stay OpenClaw's.

The module with openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) is
byte-identical to 2026.12.19, so there is still no gateway path patch. `oc-patches/2026.12.19/`
stays for rollback and emergency builds.

**Rehearsal.**

Sandbox run of the update from the state the `0.5.99-full9` rehearsal left, with synthetic data:
the gate ended with `[gate] done: MIGRATED 2026.12.21` after 4m23s (mode `bump` with the
encrypted-backup check; state 42 and both agents 48 before and after; doctor passes of 2m16s and
57s, both exit 0, no config change in the second pass; free space needed 6.7 GiB, as for
2026.12.19). Doctor retired the Dreaming state of the rehearsal state (`Removed 353 retired
Dreaming state rows and 20 machine files`, `Retired 1 managed dreaming cron row(s)`) and, for the
cron repair, saved one pre-migration copy of the state database
(`openclaw.sqlite.pre-startup-migration-<uuid>.bak`, 8.1 MiB); the gate lists it and deletes it
48 hours after the run. Like every copy of the state database it holds the same secrets as the
state: it is inside `/config/.openclaw`, so only an encrypted Home Assistant backup may carry it.
The precheck printed the same info and `WARN` lines as for 2026.12.19. Right after the gate the
add-on brought `@openclaw/acpx`, `@openclaw/codex` and the Brave plugin to 2026.12.21; the second
start needed no gate. The gateway was ready after 23, 20 and 19 seconds, and its first start ran
each overdue enabled automation once. Gateway token as an env SecretRef and as `${VAR}`: the
rendered page carried the resolved token and the gateway accepted it (401 for a wrong or missing
token). The npm install matched the published package file by file (20293 files), and no package
of the resolved tree is newer than the cutoff. The patcher applied the four patches, accepted the
listed probe copy and refused an altered or an unlisted one. On a copy of the migrated state the
image of `0.5.99-full9` stopped in its state guard (`openclaw.json was last written by OpenClaw
2026.12.21, but this image ships 2026.12.19`) and OpenClaw 2026.12.19 started directly refused its
gateway (`… this OpenClaw binary (2026.12.19) is older than the config last written by OpenClaw
2026.12.21.`). Harnesses on the patched dist 46/46; the unpatched dist fails 12 of the 34 Telegram
hotfix cases and 4 of the 7 reply cases.

**Runbook from `0.5.99-full9` (OpenClaw 2026.12.19) to `0.5.99-full10` (OpenClaw 2026.12.21).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full9`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.19 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full9`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full9` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full10` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full9)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.21 …`; then the add-on brings the
   official plugins to 2026.12.21 (`INFO: Official plugins match OpenClaw 2026.12.21: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.21).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a long voice reply (text first, then the voice message), memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.19 (`0.5.99-full9`)

`0.5.99-full9` bundles OpenClaw 2026.12.19 (published 2026-12-23) instead of 2026.12.18
(`0.5.99-full8`, released 2026-12-23). The database schemas stay (state 42, agent 48), the Node
requirement and security floor stay (Node 24.24.0 or 26.15.1), and so do the exact dependencies
apart from `@openclaw/ai` and `@openclaw/fs-safe` (0.28.2 → 0.29.1); `@openclaw/acpx` still pins
acpx 0.26.0, and `@openclaw/codex` 2026.12.19 brings the Codex app-server 0.180.0. The changelog
has no section for breaking changes, no configuration key is renamed, and the CLI has the same
commands. The start script, the gate, the wrapper and the options are those of `0.5.99-full8`; the
image build's patch step gains one rule (below). The version number stays `0.5.99`; `-full9` counts
this fork's ninth release on it.

**What the update does.** From `0.5.99-full8` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full8` and
is younger than `gate_backup_max_age_hours` (24 hours by default), and without enough free space
(about the size of the state again; 6.7 GiB for a state of 6.4 GB in the rehearsal). Then the
add-on brings the official plugins to 2026.12.19 and the gateway starts. **Rollback:** the schemas
would let 2026.12.18 read the databases, but the first start of 2026.12.19 writes `openclaw.json`,
and afterwards the image of `0.5.99-full8` stops in its state guard (`openclaw.json was last written
by OpenClaw 2026.12.19, but this image ships 2026.12.18`), and OpenClaw 2026.12.18 started directly
refuses its gateway (`Refusing to run gateway state preparation because this OpenClaw binary
(2026.12.18) is older than the config last written by OpenClaw 2026.12.19.`; both seen in the
rehearsal below). Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full7` the
runbook below applies with `0.5.99-full7` and 2026.12.17 in steps 1, 3 and 5, and the changes of
2026.12.18 ([OpenClaw 2026.12.18](#openclaw-20261218-0599-full8)) come with it; from `0.5.99-full6`
likewise with `0.5.99-full6` and 2026.12.16. From `0.5.99-full5` or `0.5.99-full4` the runbook in
[OpenClaw 2026.12.16](#openclaw-20261216-0599-full6) applies with `0.5.99-full9` in step 4 and ends
on 2026.12.19 (agent 47 → 48 there).

Where this documentation describes the behaviour of 2026.12.18 (read in source or seen in a
rehearsal), it was not checked again with 2026.12.19 unless the list below says so. The commands
and options the add-on uses, the update cleanup's recovery naming, the command-owner check, the
config-copy warning of `openclaw secrets apply`, the env lookup and SecretRef rules behind
`oc-config gateway-token`, the launcher's Node checks and the four patched modules are unchanged.

**Changes to watch in 2026.12.19.**

- **Browser Relay authentication v3** (#216543, #229601): each relay connection is tied to its
  paired listener; update both the host and the clients. `openclaw doctor --lint` already warns
  about the legacy Browser Relay authentication. The add-on configures no Browser Relay.
- **Old worker instructions are no longer scanned at updates and starts** (#229571); to repair
  sessions affected by them, run `openclaw doctor --fix` yourself (with the gateway stopped, or in a
  maintenance window).
- **Codex app-server 0.180.0** with `@openclaw/codex` 2026.12.19.
- **Fixes you may notice:** valid edits that shrink `openclaw.json` are kept (#230723); queued
  messages survive a restart and arrive in order (#217049, #230668); after a gateway restart new
  chat messages are saved promptly (#230452); if a model goes silent mid-reply a fallback model can
  finish the answer (#230394); very long chats can finish compaction (#229800); memory search finds
  short words and ranks matches for both search terms higher (#229699, #230094); Telegram still
  delivers the final answer when it rejects the preview (#230673); daily automations honour a new
  time after a failure (#230419); `models status --check` exits with an error if no default model
  is set (#230256).
- **Unchanged:** the four problems the add-on patches (below), the OAuth refresh rules, the
  behaviour changes of 2026.12.18 (aliases `opus` and `sonnet`, automation reviews, run traces,
  `cron.labelResults`), and the known limits of 2026.12.18.

**Patch set.** `oc-patches/2026.12.19/` has the same four patches as the set for 2026.12.18, with
the same edits: none is fixed upstream, and all four modules are unchanged apart from chunk names
(`memory-search-BW9TJ_iy.mjs`, `send-Cz2zaLJd.mjs`, `fetch-transport-DD8i3J7K.mjs`,
`bot-message-CiGYWLES.mjs`). New in 2026.12.19: the Telegram setup probe
(`dist/extensions/telegram/.setup/probe-CH0itvLz.mjs`) carries its own copy of `fetch-transport.ts`.
It only checks a bot token with `getMe` during setup and sends no messages, so it stays unpatched.
`oc_dist_patch.py` refused the set at first (a patched module in a second file fails the build);
it now accepts a second copy only when the manifest lists it with its stock sha256 under
`unpatched_copies`, and fails the build when such a copy changes. The module with
openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) is byte-identical to
2026.12.18, so there is still no gateway path patch. `oc-patches/2026.12.18/` stays for rollback
and emergency builds.

**Rehearsal.**

Sandbox run of the update from the state the `0.5.99-full8` rehearsal left, with synthetic data:
the gate ended with `[gate] done: MIGRATED 2026.12.19` after 3m37s (mode `bump` with the
encrypted-backup check; state 42 and both agents 48 before and after; doctor passes of 1m58s and
44s, both exit 0, no pre-migration copy by doctor, no config change in the second pass). The first
attempt held in precheck with `low-disk-config` (`need 6.7 GiB, have 5.2 GiB`) and changed nothing;
after space was freed, `oc-upgrade retry` and a restart, the gate ran through. The precheck printed
the same info and `WARN` lines as for 2026.12.18. Right after the gate the add-on brought
`@openclaw/acpx`, `@openclaw/codex` and the Brave plugin to 2026.12.19; OpenClaw then removed old
plugin generations (`.openclaw/npm/projects` 4.3 GB → 1.7 GB). The second start needed no gate. The
gateway was ready after 21, 15 and 18 seconds. Its first start ran each enabled automation once (the
rehearsal state had been idle for several days, so all of them were overdue; an installation that
runs continuously has only the runs missed during the update window). Gateway token as an env
SecretRef and as `${VAR}`: the rendered page carried the resolved token and the gateway accepted it
(401 for a wrong or missing token). The npm install matched the published package file by file
(22009 files), and no package of the resolved tree is newer than the cutoff. On a copy of the
migrated state the image of `0.5.99-full8` stopped in its state guard and OpenClaw 2026.12.18
started directly refused its gateway (messages above). Harnesses on the patched dist 31/31; the
unpatched dist fails 4 of the 7 reply cases.

**Runbook from `0.5.99-full8` (OpenClaw 2026.12.18) to `0.5.99-full9` (OpenClaw 2026.12.19).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full8`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.18 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. Check the free space: the
   gate needs about the size of the state again (`du -sh /config/.openclaw`, `df -h /config`).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full8`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full8` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full9` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full8)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. A HOLD `low-disk-config` names the space needed: free it,
   run `oc-upgrade retry` and restart the add-on. The postconditions line names `schema 42/48`
   and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.19 …`; then the add-on brings the
   official plugins to 2026.12.19 (`INFO: Official plugins match OpenClaw 2026.12.19: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.19).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with
   a text and a voice message, memory search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.18 (`0.5.99-full8`)

`0.5.99-full8` bundles OpenClaw 2026.12.18 (published 2026-12-22) instead of 2026.12.17
(`0.5.99-full7`, released 2026-12-21). The database schemas stay (state 42, agent 48), the Node
requirement and security floor stay (Node 24.24.0 or 26.15.1), and so do the exact dependencies
apart from `@openclaw/ai` and the Telegram library `grammy` (1.46.0 → 1.48.0); `@openclaw/acpx`
still pins acpx 0.26.0 and `@openclaw/codex` the Codex app-server 0.179.0. The changelog has no
section for breaking changes, no configuration key is renamed, and the CLI has the same commands.
The start script, the gate, the wrapper and the options are those of `0.5.99-full7`. The version
number stays `0.5.99`; `-full8` counts this fork's eighth release on it.

**What the update does.** From `0.5.99-full7` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full7` and
is younger than `gate_backup_max_age_hours` (24 hours by default). Then the add-on brings the
official plugins to 2026.12.18 and the gateway starts. **Rollback:** the schemas would let
2026.12.17 read the databases, but the first start of 2026.12.18 writes `openclaw.json`, and
afterwards the image of `0.5.99-full7` stops in its state guard (`openclaw.json was last written by
OpenClaw 2026.12.18, but this image ships 2026.12.17`), and OpenClaw 2026.12.17 started directly
refuses its gateway (`Refusing to run gateway state preparation because this OpenClaw binary
(2026.12.17) is older than the config last written by OpenClaw 2026.12.18.`; both seen in the
rehearsal below). Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full6` the
runbook below applies with `0.5.99-full6` and 2026.12.16 in steps 1, 3 and 5. From `0.5.99-full5`
or `0.5.99-full4` the runbook in [OpenClaw 2026.12.16](#openclaw-20261216-0599-full6) applies with
`0.5.99-full8` in step 4 and ends on 2026.12.18 (agent 47 → 48 there); from `0.5.99-full3` and
earlier, the runbooks linked there apply unchanged and end on 2026.12.18.

Where this documentation describes the behaviour of 2026.12.17 (read in source or seen in a
rehearsal), it was not checked again with 2026.12.18 unless the list below says so. The commands
and options the add-on uses, the doctor lines and config migrations the gate reads, the strings
behind the gate's version table, the update cleanup's recovery naming, the command-owner check,
the env lookup and SecretRef rules behind `oc-config gateway-token`, and three of the four patched
modules are unchanged; in the fourth only the minified names moved.

**Changes to watch in 2026.12.18.**

- **`opus` and `sonnet` now mean Claude 5.6** (#229816, #230241): new Anthropic and Claude CLI
  setups use Opus 5.6, and the aliases `opus` and `sonnet` select 5.6 with thinking always on.
  Explicit model versions and your own aliases stay as they are. Per OpenClaw's changelog Opus 5.6
  requires 30-day retention at Anthropic unless your organization qualifies for zero retention.
  If your config or an automation uses the bare alias and you want the earlier model, pin the
  explicit version before the update; to keep automatic Anthropic image and PDF requests on 5.5,
  set `agents.defaults.imageModel` and `agents.defaults.pdfModel`. The add-on sets no model.
- **Automation announcements without the job name** (#223470): scheduled announcements no longer
  start with the automation's name. `cron.labelResults: true` brings the label back.
- **Automation reviews** (#224876): once a day per agent, after a successful run of a recurring
  agent automation with at least five runs since its last review, OpenClaw runs one hidden review
  of it with the agent's default model (read-only tools, plus `exec` only where the automation may
  use it; it cannot send messages or change the automation). It may offer a script or better
  instructions on the automation's page and in the Control UI Inbox; nothing changes until you
  apply an offer. Cost: at most one extra model run per agent per day. OpenClaw documents no
  switch to turn it off.
- **Knowledge** (#224448): when an administrator connects Knowledge, it schedules a weekly review
  for the default agent, as a new automation; existing schedules stay as they are. Without
  Knowledge connected nothing is added.
- **Run traces next to the agent database:** 2026.12.18 keeps agent run traces (trajectories) in
  `agents/<agent>/agent/openclaw-agent.sqlite.trajectories/`, a directory of `.log` files, removed
  after 14 days or above `session.maintenance.trajectoryMaxBytes` (512 MiB per agent by default).
  They record chat and automation runs (in the rehearsal: the start and end of each run, partly in
  binary form) and belong with the agent database: they are in `/config` and so in the encrypted
  Home Assistant backup; treat a copy of them like a copy of the database.
- **A corrupt agent database no longer stops the gateway start:** a start or restart now skips an
  agent database OpenClaw has already refused as corrupt. The add-on's gate still runs
  `quick_check` on every database before a start and holds the update on a corrupt one
  (`sqlite-corrupt`).
- **Telegram:** forwarded text is no longer treated as a command from the person who forwarded it
  (#224659); `/reset` in inline code keeps queued questions; corrections to direct messages are
  used for queued replies.
- **Fixes you may notice:** task and dashboard chats resume after a gateway crash (#225040);
  one-time reminders survive a restart during delivery retries (#225183); interrupted scheduled
  work resumes after a restart (#226006); after subagents finish the chat no longer ends without
  an answer (#225522); memory search finds exact short words (#229286); a standalone `MEDIA:` line
  in bold or backticks still attaches the file (#227762).
- **Unchanged:** the four problems the add-on patches (below), the OAuth refresh rules, and the
  known limits of 2026.12.17.

**Patch set.** `oc-patches/2026.12.18/` has the same four patches as the set for 2026.12.17:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. None is fixed upstream. `memory-search.ts`, `send-message.ts` and
`fetch-transport.ts` are unchanged apart from chunk names (`memory-search-DUoGh7sz.mjs`,
`send-bVkrfci9.mjs`, `fetch-transport-B25c3E9s.mjs`), so those edits are the same. In
`bot-message-context.session.ts` (`bot-message-C3vA_6vw.mjs`, helper `send-outbound-wUfybR2R.mjs`)
the reply-chain code is unchanged, but a new command-interpretation field renamed its minified
locals, so `telegram-reply-self-audio` makes the same three edits with the new names. The module
with openclaw/openclaw#190863 is unchanged under a new chunk name
(`dist/plugin-node-capability-BFk_C7G2.mjs`), so there is still no gateway path patch.
`oc-patches/2026.12.17/` stays for rollback and emergency builds.

**Rehearsal.**

Sandbox run of the update from the state the `0.5.99-full7` rehearsal left, with synthetic data:
the gate ended with `[gate] done: MIGRATED 2026.12.18` after 3m24s (mode `bump` with the
encrypted-backup check; state 42 and both agents 48 before and after; doctor passes of 1m45s and
44s, both exit 0, no pre-migration copy by doctor, no config change in the second pass). The
precheck printed the same info and `WARN` lines as for 2026.12.17; no refusal or fixup line. Right
after the gate the add-on brought `@openclaw/acpx`, `@openclaw/codex` and the Brave plugin to
2026.12.18. The second start needed no gate (`no gate (migrated …)`). The gateway was ready after
19 and 17 seconds, without a `Migrated … in place` line; the automations were unchanged (17 jobs,
15 enabled). On the first start the gateway wrote the new trajectory directory (35 files, 4.2 MB)
and ran one automation review. Gateway token as a `${VAR}` and as an env SecretRef (value in
`/config/.openclaw/.env`): the rendered page carried the resolved token, percent-encoded, and the
gateway accepted it (401 for a wrong or missing token). The npm install matched the published
package file by file (21896 files), and no package of the resolved tree was published after the
image's cutoff. On a copy of the migrated state the image of `0.5.99-full7` stopped in its state
guard and OpenClaw 2026.12.17 started directly refused its gateway (messages above). Harnesses on
the patched dist 31/31; the unpatched dist fails 4 of the 7 reply cases.

**Runbook from `0.5.99-full7` (OpenClaw 2026.12.17) to `0.5.99-full8` (OpenClaw 2026.12.18).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 8 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full7`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.17 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window. If your config or an
   automation uses the bare model alias `opus` or `sonnet` and you want to keep the earlier
   model, pin the explicit version now (see the first point above).
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full7`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full7` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full8` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full7)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. The postconditions line names `schema 42/48` and `no
   gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.18 …`; then the add-on brings the
   official plugins to 2026.12.18 (`INFO: Official plugins match OpenClaw 2026.12.18: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.18).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, an automation
   announcement (now without the job name), Telegram with a text and a voice message, memory
   search and MCP.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.17 (`0.5.99-full7`)

`0.5.99-full7` bundles OpenClaw 2026.12.17 (published 2026-12-21) instead of 2026.12.16
(`0.5.99-full6`, released 2026-12-19). The database schemas stay (state 42, agent 48), the Node
requirement and security floor stay (Node 24.24.0 or 26.15.1), and so do the exact dependencies
apart from `@openclaw/ai`; `@openclaw/acpx` still pins acpx 0.26.0 and `@openclaw/codex` the
Codex app-server 0.179.0. The changelog has no section for breaking changes, and no
configuration key is renamed. The start script, the gate and the wrapper are those of
`0.5.99-full6`, with one change for the gateway token (below). The version number stays `0.5.99`;
`-full7` counts this fork's seventh release on it.

**What the update does.** From `0.5.99-full6` the gate runs its short form once (mode `bump`:
precheck with the backup check, cleanup, doctor twice, postconditions); no database changes. The
precheck refuses to start without an encrypted Home Assistant backup that holds `0.5.99-full6` and
is younger than `gate_backup_max_age_hours` (24 hours by default). Then the add-on brings the
official plugins to 2026.12.17 and the gateway starts. **Rollback:** the schemas would let
2026.12.16 read the databases, but the first start of 2026.12.17 writes `openclaw.json`, and
afterwards the image of `0.5.99-full6` stops in its state guard (`openclaw.json was last written by
OpenClaw 2026.12.17, but this image ships 2026.12.16`), and OpenClaw 2026.12.16 started directly
refuses its gateway (`Refusing to run gateway state preparation because this OpenClaw binary
(2026.12.16) is older than the config last written by OpenClaw 2026.12.17.`; both seen in the
rehearsal below). Roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.99-full5` or
`0.5.99-full4` the runbook in [OpenClaw 2026.12.16](#openclaw-20261216-0599-full6) applies with
`0.5.99-full7` in step 4 and ends on 2026.12.17 (agent 47 → 48 there); from `0.5.99-full3` and
earlier, the runbooks linked there apply unchanged and end on 2026.12.17.

Where this documentation describes the behaviour of 2026.12.16 (read in source or seen in a
rehearsal), it was not checked again with 2026.12.17 unless the list below says so. The commands
and options the add-on uses, the doctor lines and config migrations the gate reads, the strings
behind the gate's version table, the configuration keys the gate checks and the four patched
modules are unchanged.

**Changes to watch in 2026.12.17.**

- **Update cleanup (openclaw/openclaw#228439):** after an update OpenClaw removes only the
  recovery copies that follow its own naming (`<file>.pre-<version or build id>`, also with
  `.convergence`, `.tmp-<n>`, `-wal`, `-shm`, `-journal` or `.seal`); copies you made yourself next
  to the state, such as `openclaw.json.pre-manual`, now stay, where 2026.12.16 removed them. The
  add-on's own cleanup is unchanged: it deletes only the gate's records and OpenClaw's startup
  generations of the versions it ships, never a file you named. A copy you keep next to the
  config holds its keys in plain text, like the config: delete it once you no longer need it.
- **Malformed agent IDs** are rejected by the CLI, the gateway and doctor instead of selecting
  another agent or skipping a check (#227870, #228102, #227894, #227980); session searches stay in
  the requested agent. A script that passes a wrong agent ID now fails instead of acting on the
  default agent.
- **OpenTelemetry:** with content capture off, ordinary OpenTelemetry logs no longer carry sender
  IDs or session keys (#228814, #228769); transcript redaction plugins can filter runtime context
  before it is saved. The add-on configures no exporter.
- **Gemini:** Gemini Helium and Gemini 4 Hydrogen now default to high thinking unless the config
  sets another level (#228682, #228465): more tokens per turn on those models. Gemini decision
  models use the saved Gemini API key (#228311).
- **Fixes you may notice:** overdue one-shot reminders no longer run twice after a gateway restart
  (#227449); queued cron results no longer hold a restart for five minutes (#228550); completed
  subagent runs no longer disappear when session reads are busy (#228289, #228539); when a model
  runs out of quota an eligible turn can continue on a fallback model without repeating completed
  work (#227712); approved commands on paired nodes no longer fail with `runtime authority closed`
  while the gateway writes its database; Mattermost messages starting with a mention and `!` no
  longer become Bash commands (#227877).
- **Unchanged:** the four problems the add-on patches (below), the OAuth refresh rules, and the
  known limits of 2026.12.16.

##### Gateway token as a reference (`0.5.99-full7`)

The add-on page's **Open Gateway Web UI** button carries the gateway token. Up to `0.5.99-full6`
the start script read `gateway.auth.token` from `openclaw.json` as plain text, so a token stored
as a reference reached the button as the reference text and the Control UI answered
**Unauthorized**. From `0.5.99-full7` the start script and `oc-config gateway-token` resolve it the
way the gateway does:

- a literal string: used as it is;
- `"${VAR}"` or `"$VAR"`, or an env SecretRef `{"source": "env", "provider": "default", "id": "VAR"}`
  (`VAR` in capitals, digits and `_`): the value of `VAR` from the process environment, then from
  `/config/.openclaw/.env` (OpenClaw's state `.env`, which it never lets override the environment),
  then from the config's `env` block (`env.<NAME>`, then `env.vars`). A provider named in `secrets.providers` with an `allowlist` is
  honoured;
- no token in the config: `OPENCLAW_GATEWAY_TOKEN` from the environment, the gateway's fallback;
- anything else (a `file`, `exec` or secret-store reference, an unset or empty variable, a
  malformed value): the button opens without a token and the add-on log shows one line,
  `NOTICE: gateway.auth.token could not be resolved for the landing page (<reason>); the Open
  Gateway Web UI button opens without a token.` The reason never contains the value. Enter the
  token in the Control UI yourself in that case.

The token is percent-encoded where the page inserts it (the button's link and a script string), so
characters such as `&`, `"` or `<` in a token taken from the environment cannot change the page.
No other part of the add-on reads a secret from `openclaw.json` as plain text: the Telegram, model
and plugin keys are only read by OpenClaw.

**Moving the token out of `openclaw.json`.** In the add-on terminal (the token stays the same, so
paired browsers and clients keep working):

```sh
umask 077
printf 'GATEWAY_AUTH_TOKEN=%s\n' "$(oc-config gateway-token)" >> /config/.openclaw/.env
chmod 600 /config/.openclaw/.env
openclaw config set gateway.auth.token --ref-provider default --ref-source env \
  --ref-id GATEWAY_AUTH_TOKEN --dry-run
openclaw config set gateway.auth.token --ref-provider default --ref-source env \
  --ref-id GATEWAY_AUTH_TOKEN
```

Then restart the add-on. Check that the log has no `NOTICE: gateway.auth.token could not be
resolved` line and that the button opens the Control UI without **Unauthorized**;
`oc-config gateway-token` still prints the token. Notes:

- Use a variable name of your own (not one starting with `OPENCLAW_`). Run the commands as they
  are: the token goes straight into the file (command substitution), never onto the screen or
  into the shell history. Check before with `grep -c '^GATEWAY_AUTH_TOKEN=' /config/.openclaw/.env`
  that the name is not used yet (`0`).
- `openclaw config set gateway.auth.token '${GATEWAY_AUTH_TOKEN}'` (single quotes) stores the
  `${VAR}` form instead; both work the same.
- The token is then in `/config/.openclaw/.env` in plain text instead of `openclaw.json`. Both are
  in `/config` and in the encrypted Home Assistant backup; the gain is that `openclaw.json`, its
  rotation copies from now on and anything you copy or paste from it no longer hold the token.
- OpenClaw's config rotation keeps the old config with the literal token: `oc-upgrade status`
  then lists `openclaw.json.bak` … `.bak.4` and `.last-good` under `OpenClaw config backups with keys
  in plain text`. Delete them once the gateway works (`rm /config/.openclaw/openclaw.json.bak*
  /config/.openclaw/openclaw.json.last-good`), and older `openclaw.json` snapshots in
  `/config/.openclaw/backups` ([Config snapshots & rollback](#7a-config-snapshots--rollback)) if you
  do not need them.
- OpenClaw's own setup in reference mode can store a newly generated token in its secret store
  (`"source": "store"`). The add-on does not read the secret store: the button then opens without a
  token (with the `NOTICE` above).

**Patch set.** `oc-patches/2026.12.17/` has the same four patches as the set for 2026.12.16:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. None is fixed upstream, and all four modules are byte-identical to
2026.12.16 apart from chunk names (`memory-search-D4JT6zRJ.mjs`, `send-COYXAv2S.mjs`,
`fetch-transport-BWP6BQY3.mjs`, `bot-message-BwG1x7x1.mjs`). The module with
openclaw/openclaw#190863 (`dist/plugin-node-capability-Bm6dJr_K.mjs`) is byte-identical to
2026.12.16, so there is still no gateway path patch. `oc-patches/2026.12.16/` stays for rollback
and emergency builds.

**Rehearsal.**

Sandbox run of the update from the state the `0.5.99-full6` rehearsal left, with synthetic data:
the gate ended with `[gate] done: MIGRATED 2026.12.17` after 3m48s (mode `bump` with the
encrypted-backup check; state 42 and both agents 48 before and after; doctor passes of 1m52s and
48s, both exit 0, no pre-migration copy by doctor, no config change in the second pass). The
precheck printed the known info lines (13 automations without a recorded inference account, the
two defaults 2026.12.17 turns on) and the command owner `WARN`; no refusal or fixup line. Right
after the gate the add-on brought `@openclaw/acpx`, `@openclaw/codex` and the Brave plugin to
2026.12.17. The second start needed no gate (`no gate (migrated …)`). The gateway was ready after
29, 26 and 23 seconds at three starts, without a `Migrated … in place` line and without a new
plaintext copy. Gateway token: with the literal token, with an env SecretRef and with the
`${VAR}` form (the variable in `/config/.openclaw/.env`, moved with the commands above) the
rendered page carried the resolved token, percent-encoded, in the button and the script string;
the gateway accepted it on `POST /tools/invoke` (404 for the unknown test tool) and answered 401
to a wrong or missing token; the gateway logged `[SECRETS_GATEWAY_AUTH_SURFACE] gateway.auth.token
is active`. A reference to an unset variable and a secret-store reference each gave an empty
token and one `NOTICE` line without the value. After the move `oc-upgrade status` listed the six
OpenClaw config backups with the old literal token. On a copy of the migrated state the image of
`0.5.99-full6` stopped in its state guard and OpenClaw 2026.12.16 started directly refused its
gateway (messages above). Harnesses on the patched dist 31/31; the unpatched dist fails 4 of the 7
reply cases.

**Runbook from `0.5.99-full6` (OpenClaw 2026.12.16) to `0.5.99-full7` (OpenClaw 2026.12.17).**
The gate runs its short form (mode `bump`); no database changes. Steps 2–4 and 9 follow steps 2–4
and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full6`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.16 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full6`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the first start the image of `0.5.99-full6` holds in its state guard,
   so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full7` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full6)`. The precheck can repeat lines you know from earlier
   updates; none stops the update. The postconditions line names `schema 42/48` and `no
   gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.17 …`; then the add-on brings the
   official plugins to 2026.12.17 (`INFO: Official plugins match OpenClaw 2026.12.17: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.17).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page, the
   health sensors if you use them). Open the Control UI with the add-on page's button: it opens
   without **Unauthorized**, and the log has no `NOTICE: gateway.auth.token could not be
   resolved` line. Then check a chat with each agent, `openclaw automations list`, Telegram with a
   text and a voice message, memory search and MCP.
8. Optional, once everything works: move the gateway token out of `openclaw.json`
   ([Gateway token as a reference](#gateway-token-as-a-reference-0599-full7)).
9. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.16 (`0.5.99-full6`)

`0.5.99-full6` bundles OpenClaw 2026.12.16 instead of 2026.12.14 (`0.5.99-full5`, released
2026-12-18). 2026.12.15 (published 2026-12-18) was skipped; 2026.12.16 (published 2026-12-19)
builds on it. Unlike the last update this one changes a database schema one-way: 2026.12.15
adds the agent schema step 48 (the tables `trajectory_archive_runs` and
`trajectory_archive_state` for the new run-history archive, an optional index and session
columns where missing), and 2026.12.16 keeps it; the state schema stays 42. The step only adds
tables and columns and keeps the minimum reader recorded in the database (45 at most), so OpenClaw 2026.12.14 could still read a
migrated agent database. The add-on's gate in `0.5.99-full5` does not let it: it compares the
schema with the one the bundled OpenClaw targets (47) and stops with the HOLD `newer-state`
(hard, no retry) before OpenClaw starts. OpenClaw 2026.12.14 itself also refuses to start its
gateway on a config that 2026.12.16 wrote (`Refusing to run gateway state preparation because
this OpenClaw binary (2026.12.14) is older than the config last written by OpenClaw
2026.12.16.`; both seen in the rehearsal below). The update is therefore one-way, and
the encrypted Home Assistant backup is the only way back, as it was for `0.5.99-full4`. The
start script, the wrapper and the options are those of `0.5.99-full5`; the gate reads its
targets from the package (`openclaw.schemaVersions`: state 42, agent 48) and needs no other
change for the step. New in the add-on: `oc-upgrade status` lists OpenClaw config backups that
still hold keys in plain text (below). Node: 2026.12.16 adds a security floor (Node 24.24.0 or
26.15.1, the Node security releases of December 2026); below it every OpenClaw command prints
`openclaw: SECURITY WARNING: …`. The image's build check now requires it. The official plugins
follow to 2026.12.16 as before; `@openclaw/acpx` pins the acpx library 0.26.0 from 2026.12.15
(0.21.1 before), so the image's global `acpx` CLI moves to 0.26.0, and `@openclaw/codex` brings
the Codex app-server 0.179.0 (0.178.0 before), which the image does not pin. The version number
stays `0.5.99`, the upstream wrapper's newest version; `-full6` counts this fork's sixth release
on it.

**What the update does.** From `0.5.99-full5` (and from `0.5.99-full4`, also on schemas 42/47)
the gate runs its short form once (mode `bump`: precheck with the backup check, cleanup, doctor
twice, postconditions), and the agent databases change one-way (47 → 48; the state stays 42).
The precheck refuses to start without an encrypted Home Assistant backup that holds the
version you update from and is younger than `gate_backup_max_age_hours` (24 hours by default).
Doctor saves plaintext pre-migration copies (a full copy of the state database and
table-scoped copies of the agent databases: `… pre-migration SQLite copies by doctor …` in the
doctor pass line); the gate records them and deletes them after
`gate_cleanup_hours` (48 hours by default; `oc-upgrade cleanup` shows when). The add-on then
brings the official plugins to 2026.12.16. After the migration the image of `0.5.99-full5` or
older stops with the HOLD `newer-state`: roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)); do not try to accept the
HOLD. From `0.5.99-full3`, `0.5.99-full2` or `0.5.99-full1` the runbook in
[OpenClaw 2026.12.10](#openclaw-20261210-0599-full4) applies unchanged and now ends on
2026.12.16 (schemas 42/48). From `0.5.94-full8` and earlier, the change of release line
described in [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) applies unchanged. Never install
`0.5.94-full5`.

Where this documentation describes the behaviour of 2026.12.14 (read in source or seen in a
rehearsal), it was not checked again with 2026.12.16 unless the list below says so. The
commands and options the add-on uses, the environment variables it sets or removes, the
doctor lines and config migrations the gate reads, the cron behaviour for automations without
a recorded inference account, the strings behind the gate's version table and the
configuration keys the gate checks are unchanged; OpenClaw's updater still answers
`host-managed` for the image's install record. Neither version has a section for breaking
changes in its changelog, and no configuration key is renamed.

**Config backups with keys in plain text (new in `oc-upgrade status`).** OpenClaw keeps
copies of `openclaw.json` next to it (`openclaw.json.bak`, `.bak.1` … `.bak.4` from its config
rotation, and `.last-good`). Up to 2026.12.14 `openclaw secrets apply`, which moves keys from
the config into SecretRefs, also left such copies with the keys it had just moved. 2026.12.16
writes no config backup during that migration and warns about older copies that still hold
those keys (openclaw/openclaw#217380), but it does not delete them. `oc-upgrade status` now
compares these six files with the live config and lists those that hold, as plain text, a
value the live config keeps as a SecretRef or `${VAR}`:
`OpenClaw config backups with keys in plain text: 1: /config/.openclaw/openclaw.json.bak.2
(2 values): …`. It never prints a value, reads nothing else and deletes nothing: the files
are OpenClaw's, and the newest can be what takes you back after a bad config change. A file it
cannot parse is listed with `not readable as JSON, check it yourself`. Once the live config
works, delete the listed files yourself (`rm /config/.openclaw/openclaw.json.bak.2` in the
terminal) and rotate a key that may have left the system in one. They are part of the
encrypted Home Assistant backup like the rest of `/config`.

**Changes to watch in 2026.12.15 and 2026.12.16.**

- **Delegation (2026.12.15, openclaw/openclaw#218777, #218452):** you can authorise a trusted
  agent to start independent worker chats on your behalf, and selected workers may use their
  own tool limits instead of the requester's allowlist. It is off until you authorise an
  agent; the add-on authorises none.
- **Scheduled agents and retries:** an automation's agent job can retry once after a gateway
  restart (2026.12.15, #217118), and from 2026.12.16 it skips automatic retries when the failed
  or interrupted run reports that it may already have made changes (#226429). A job that
  reports nothing can still run a second time after a restart. Recovered runs no longer send
  false failure alerts, and saving a schedule no longer adds triggers (2026.12.16).
- **Approvals:** saved command approvals apply only in the working directory they were
  approved in (#223960): an approval saved for one directory asks again elsewhere. Approval
  prompts show the complete operation (2026.12.15, #214798).
- **Security fixes** (no new advisory; see [SECURITY.md](SECURITY.md)): sensitive browser form
  values stay out of snapshots (#222600), host attachments stay out of shared project folders
  (#222700), `openclaw security audit --fix` repairs nested open group policies and agent
  storage permissions (#217969), deleting an agent by display name can no longer remove
  another agent (#223507), `memory forget --session` no longer deletes unrelated notes below a
  session (#226159), and chained CLI wake-ups keep the original prompt restrictions (#222842).
- **Gateway and chats:** after a gateway restart, chats pick up results of subagents that
  already finished and OpenClaw recognises finished work instead of replying twice; long chats
  keep your requests when OpenClaw shortens them; queued web chat messages no longer stick or
  send twice; large checkpoints no longer stall the gateway.
- **Run history (2026.12.15):** a storage budget for trajectories and an archive of completed
  trajectories before retention trims them (the tables of agent schema 48); administrators can
  purge a single session without an archive.
- **Unchanged:** the four problems the add-on patches (below); the OAuth refresh rules; the
  immediate fallback when a local model server refuses the connection (#212287) still covers
  only the provider `ollama`
  ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).

**Patch set.** `oc-patches/2026.12.16/` has the same four patches as the set for 2026.12.14:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. None of the four is fixed upstream, and all four modules are
byte-identical to 2026.12.14 apart from chunk names, so the edits are the same. The module with
openclaw/openclaw#190863 (`dist/plugin-node-capability-Bm6dJr_K.mjs`) is byte-identical to
2026.12.14, so there is still no gateway path patch. Details are in
[Patches to OpenClaw's files](#patches-to-openclaws-files).

**Rehearsal.**

Sandbox run of the update from a state of `0.5.99-full5` with synthetic data: the gate ended
with `[gate] done: MIGRATED 2026.12.16` after 5m01s (mode `bump` with the encrypted-backup check;
both agent databases 47 → 48, the state stays 42; doctor passes of 2m55s and 50s, both exit 0,
the second without a config change). Doctor's first pass saved one full plaintext copy of the
state database (`state/openclaw.sqlite.pre-startup-migration-<uuid>.bak`) and table-scoped
copies of the two agent databases (`….scoped.bak`, 7.7 MiB together); the gate recorded them
with its own config copies and doctor's capture, and `oc-upgrade status` lists them for deletion
48 hours after the run. The second start needed no gate (`no gate (migrated …)`, state 42, both
agents 48). The precheck printed once `1/8 info: 13 enabled automation(s) have no recorded
inference account: …`, no refusal, fixup or account-plan line; the command owner check warned,
as expected for the synthetic config. Right after the gate the add-on brought `@openclaw/acpx`,
`@openclaw/codex` and the Brave plugin to 2026.12.16. The gateway was ready after 37 seconds at
the first start (with network) and 27 at the second, without a `Migrated … in place` line and
without a new plaintext copy; of five manual cron runs four ended with `ok` and one was deferred
because its agent was still busy (`Automation deferred while its agent is busy`), as with
2026.12.14. No gateway start wrote a memory file or a memory provenance line. The config backup
check printed nothing on the synthetic state, whose live config holds its keys in plain text; on
a copy whose live config held two keys as `${VAR}` it listed all six backups with 2 values each
and printed no value. On a copy of the migrated state the image of `0.5.99-full5` stopped before
OpenClaw (`agent schema 48 > 47`, `openclaw.json was last written by OpenClaw 2026.12.16, but
this image ships 2026.12.14`, the HOLD `newer-state`), and OpenClaw 2026.12.14 started directly
refused its gateway (`Refusing to run gateway state preparation because this OpenClaw binary
(2026.12.14) is older than the config last written by OpenClaw 2026.12.16.`). Harnesses on the
patched dist 31/31; the unpatched dist fails 4 of the 7 reply cases.

**Runbook from `0.5.99-full5` (OpenClaw 2026.12.14) to `0.5.99-full6` (OpenClaw
2026.12.16).** The gate runs its short form (mode `bump`); the agent databases change one-way
(47 → 48). From `0.5.99-full4` the steps are the same with that version in steps 1, 3 and 5.
Steps 2–4 and 9 follow steps 2–4 and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full5`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.14 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full5`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: after the migration the image of `0.5.99-full5` holds with
   `newer-state`, so restoring this backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full6` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `node 24.24.0` (or newer) and `HA backup ok ('<name>', … old,
   encrypted, add-on 0.5.99-full5)`. The doctor pass lines count the copies doctor saved
   (`… pre-migration SQLite copies by doctor …`); they are deleted with the run. The precheck
   can repeat lines you know from earlier updates, for example `1/8 info: OpenClaw 2026.12.16
   turns on what this config does not set: …` and once `1/8 info: <n> enabled automation(s)
   have no recorded inference account: …`; none stops the update. The postconditions line
   names `schema 42/48` and `no gateway-start upgrade pending`.
6. Success ends with `[gate] done: MIGRATED 2026.12.16 …`; then the add-on brings the
   official plugins to 2026.12.16 (`INFO: Official plugins match OpenClaw 2026.12.16: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.16).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). Then check a chat with each agent, `openclaw
   automations list` and the Automations page, Telegram with a text and a voice message,
   memory search, MCP, and the Control UI on every device you use it on. Command approvals
   you saved may ask again in another working directory.
8. If `oc-upgrade status` lists `OpenClaw config backups with keys in plain text`, delete
   those files once the live config works (above).
9. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.14 (`0.5.99-full5`)

`0.5.99-full5` bundles OpenClaw 2026.12.14 instead of 2026.12.10 (`0.5.99-full4`, released
2026-12-13). This version was first prepared with 2026.12.11 and never shipped with it;
2026.12.12 and 2026.12.13 were skipped, and 2026.12.14 builds on all three. That is the only
change in the image: the start script, the migration gate, the wrapper and the options are
those of `0.5.99-full4`, and only OpenClaw and its patch set move. 2026.12.14 (published
2026-12-17) keeps the database schemas of 2026.12.10 (state 42, agent 47), its Node requirement
and its launcher files (`openclaw.mjs` lines 60–75, `node-sqlite.mjs` and
`node-sqlite-capabilities.mjs` are unchanged). Its dependency changes against 2026.12.10 are
`@openclaw/ai` 2026.12.10 → 2026.12.14, `@openclaw/proc-safe` 0.6.0 → 0.7.0 with its platform
packages and `openai` 7.65.0 → 7.68.0. The official plugins `@openclaw/brave-plugin`,
`@openclaw/acpx` and `@openclaw/codex` follow to 2026.12.14 as before; `@openclaw/acpx` still
pins the acpx library 0.21.1, the version of the image's global `acpx` CLI, and
`@openclaw/codex` brings the Codex app-server 0.178.0 (0.177.3 before), which the image does not
pin. The version number stays `0.5.99`, the upstream wrapper's newest version; `-full5` counts
this fork's fifth release on it.

**What the update does.** From `0.5.99-full4` no database changes one-way: the schemas stay
as they are. Because the OpenClaw version changes, the migration gate still runs its short
form once (mode `bump`: precheck with the backup check, cleanup, doctor twice,
postconditions), and the add-on brings the official plugins to 2026.12.14 after it. The
rollback point is the encrypted Home Assistant backup you make right before the update, as
always ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)); because the
schemas are the same, the image of `0.5.99-full4` can also open the state again. From
`0.5.99-full3`, `0.5.99-full2` or `0.5.99-full1` the runbook in
[OpenClaw 2026.12.10](#openclaw-20261210-0599-full4) applies unchanged (the databases change
one-way there) and now ends on 2026.12.14 (`[gate] done: MIGRATED 2026.12.14 …`). From
`0.5.94-full8` and earlier, the change of release line described in
[OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) applies unchanged; read it and use the
runbooks in [Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade).
Never install `0.5.94-full5`.

Where this documentation describes the behaviour of 2026.12.10 (read in source or seen in a
rehearsal), it was not checked again with 2026.12.14 unless the list below says so. The
commands and options the add-on uses, the environment variables it sets or removes, the
doctor lines the gate reads (the command owner note among them), the cron behaviour for
automations without a recorded inference account, the strings behind the gate's version table
and the configuration keys the gate checks are unchanged.

**Command owner and channel pairing (changed in OpenClaw 2026.12.11).** Approving a chat
sender's pairing request with `openclaw pairing approve <channel> <code>` no longer makes that
sender the first command owner (openclaw/openclaw#214849); it grants direct-message access
only. To set the first owner while none is configured, approve with
`openclaw pairing approve <channel> <code> --owner`, or set it as before with
`openclaw config set commands.ownerAllowFrom '["<channel>:<sender id>"]'`. An owner you have
already configured is kept. The gate's `WARN [gate] 7/8 no channel command owner is configured
…` (from `0.5.99-full4`) is unchanged.

**Idle compaction and memory (new default in OpenClaw 2026.12.12).**
`agents.defaults.compaction.idle` is now on unless the config sets it to false (2026.12.10:
off). It works through the prompt-cache keep-warm (`agents.defaults.promptCacheKeepWarm`, on by
default since 2026.12.1, see the gate's `1/8 info: OpenClaw 2026.12.14 turns on what this config
does not set: …`): while an idle session of at least 150,000 tokens still has a warm cache,
OpenClaw writes its compaction summary and runs the pre-compaction memory flush right after it;
the summary replaces older history only if you come back after the cache expired. The flush is a
silent turn whose only write tool appends new text to the daily note `memory/<date>.md`; any
other path is refused in that turn (`Memory flush writes are restricted to …`, read in the
2026.12.14 dist). It therefore does not write `MEMORY.md` or `USER.md` and cannot make them
`untrusted`; a daily note it writes in a session tainted by web content is recorded as
`untrusted` and stays out of dreaming's promotion into those files
([Memory provenance](#log-excluding-usermd-from-automatic-memory-context-memory-provenance-is-untrusted)).
From 2026.12.21 OpenClaw keeps no such record and has no Dreaming promotion any more.
The flush and the summary run on the session's model and count as model usage. The add-on
leaves both to you: `openclaw config set agents.defaults.compaction.idle false` turns the idle
summary off, `agents.defaults.compaction.memoryFlush.enabled false` the flush (also before
ordinary compaction). The rehearsal could not reach the 150,000-token threshold with synthetic
chats; what it showed is that no gateway start wrote a memory file.

**Security fixes in 2026.12.12 to 2026.12.14** (no new security advisory; see
[SECURITY.md](SECURITY.md)): sandboxed agents can no longer run host commands through
workspace settings, and backup directories OpenClaw adopts become owner-only; tool approvals
check the final arguments after a plugin rewrote them; message buttons and menus that would
relax your command restrictions are rejected; model API keys stay out of onboarding errors;
custom log redaction patterns add to the built-in credential masking instead of replacing it;
forwarded phone notifications count as untrusted content; configuration views hide proxy
credentials and write errors mask known secrets; ACP sessions respect the configured tool
policy. From 2026.12.14 a private Yarn registry's credentials are no longer read from a
workspace `.env` file (move them to the process environment or `$OPENCLAW_STATE_DIR/.env`;
the add-on sets none).

**Patch set.** `oc-patches/2026.12.14/` has the same four patches as the set for 2026.12.10:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. None of the four is fixed upstream. Two modules are unchanged apart
from chunk names (`dist/memory-search-Cd6dOLfl.mjs`, `dist/bot-message-Cny63MPy.mjs`); in the two
others the code around the edits changed and the patches are derived anew with the same logic:
`dist/send-B5U4VNYF.mjs` (renamed minified locals from 2026.12.12) and
`dist/fetch-transport-BXxvNhOu.mjs` (a new retry for a `getFile` download whose connection was
reset, which replays no message; the send list still names only text messages). The module with
openclaw/openclaw#190863 (`dist/plugin-node-capability-Bm6dJr_K.mjs`) is unchanged, so there is
still no gateway path patch. Details are in
[Patches to OpenClaw's files](#patches-to-openclaws-files).

**What 2026.12.11 to 2026.12.14 change.**

Apart from idle compaction nothing new is on by default, and the new configuration keys are
optional. OpenClaw's updater still answers `host-managed` for the image's install record. Read
in OpenClaw's changelogs (2026.12.12 alone has about 1,500 pull requests, mostly for the
Control UI, the iPhone app and plugins the add-on does not use):

- **Permissions:** group tool and media permissions follow the requester of the current turn
  (2026.12.11); MCP honors per-client tool grants; pairing needs explicit command ownership
  (above); a saved Access setting the runtime cannot honour no longer raises permissions
  silently (2026.12.12); relative attachment paths follow the sender's file permissions and
  changing delegation grants by list position needs approval (2026.12.13); the security fixes
  above.
- **Gateway and chats:** gateway restarts and interrupted deliveries keep working chats and
  recover acknowledged follow-ups (2026.12.11); completed tool results survive compaction
  retries (2026.12.12); replies keep moving while transcripts are indexed or an export fails
  (2026.12.14).
- **Automations (cron):** exit admission is retried when SQLite is busy and recurring runs
  recover after a failed result save (2026.12.11); named-session automations deliver to the chat
  that created them (2026.12.13); quiet watchers keep their schedule after a manual run and
  paused reminders are delivered when active hours are cleared (2026.12.14).
- **Telegram:** a media download whose connection dropped tries another route without
  replaying the message (2026.12.14; not the add-on's voice/audio upload fix, which stays).
- **Doctor:** moves the legacy `tools.web.x_search` options to
  `plugins.entries.xai.config.xSearch` without overwriting settings there, and warns about
  deprecated models (2026.12.14).
- **Updates:** OpenClaw's own updater honors the requested Git release tag and keeps the
  previous release while a process still uses it; the add-on keeps that updater out.
- **Unchanged:** the OAuth refresh rules, the vLLM discovery message and the "Conversation
  context lookup is ambiguous" warning; the immediate fallback when a local model server
  refuses the connection (#212287) still covers only the provider `ollama`
  ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).

**Rehearsal.**

Sandbox run of the update from a state of `0.5.99-full4` with synthetic data: the gate ended
with `[gate] done: MIGRATED 2026.12.14` after 5m02s (mode `bump` with the encrypted-backup check;
schemas 42/47 before and after; doctor passes of 2m29s and 1m12s, both exit 0, the second without
a config change, no new SQLite copy by doctor because the schemas stay), and the second start
needed no gate (`no gate (migrated …)`, state 42, both agents 47). The precheck printed once
`1/8 info: 13 enabled automation(s) have no recorded inference account: OpenClaw 2026.12.14 no
longer refuses such jobs; …`, no refusal, fixup or account-plan line; the command owner check
warned, as expected for the synthetic config. The gateway was ready after 44 seconds at the
first start (with network) and 24 at the second, without a `Migrated … in place` line; five
manual cron runs (among them the two glm jobs without a recorded account) ended with `ok`,
one of them only at a later start because the first try came while its agent was still busy
(`Automation deferred while its agent is busy`). At the first start the plugin maintenance
moved the Brave plugin to 2026.12.14 with a hot reload; the add-on had already brought
`@openclaw/acpx` and `@openclaw/codex` to 2026.12.14. `oc-health show` reported 2026.12.14 and
`0.5.99-full5`. No gateway start left a new plaintext copy or wrote a memory file; the new
files with secrets were the gate run's own config copies and doctor's capture, which the gate
deletes 48 hours after the run.

**Runbook from `0.5.99-full4` (OpenClaw 2026.12.10) to `0.5.99-full5` (OpenClaw
2026.12.14).** The gate runs its short form (mode `bump`); no database changes one-way.
Steps 2–4 and 8 follow steps 2–4 and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full4`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.10 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full4`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: restoring it is the rollback.
4. Check that the add-on store offers `0.5.99-full5` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.99-full4)`. The precheck can repeat lines you know from earlier updates, for example
   `1/8 info: OpenClaw 2026.12.14 turns on what this config does not set: …` and once
   `1/8 info: <n> enabled automation(s) have no recorded inference account: OpenClaw
   2026.12.14 no longer refuses such jobs; …`; none stops the update. The postconditions
   line names `schema 42/47` and `no gateway-start upgrade pending`. Success ends with
   `[gate] done: MIGRATED 2026.12.14 …`; then the add-on brings the official plugins to
   2026.12.14 (`INFO: Official plugins match OpenClaw 2026.12.14: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.14).`) and the gateway starts.
6. If the gate holds: a hard code needs its fix; an acceptable code only after you have
   read its reason (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). Then check a chat with each agent, `openclaw
   automations list` and the Automations page, Telegram with a text and a voice message,
   memory search, MCP, and the Control UI on every device you use it on. Decide whether you
   want idle compaction (above); the add-on does not change it.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.10 (`0.5.99-full4`)

`0.5.99-full4` bundles OpenClaw 2026.12.10 instead of 2026.12.5 (`0.5.99-full3`, released
2026-12-10). 2026.12.6 to 2026.12.9 (published 2026-12-09 to 2026-12-11) were skipped:
2026.12.10 (published 2026-12-12) builds on them. `0.5.99-full4` was first prepared with
2026.12.8 and never shipped with it. Unlike the last two updates this one changes the databases
one-way: 2026.12.6 adds the state schema step 42 (a column for worker session recovery) and
the agent schema steps 44 (a member access column) and 45 (an archive undo marker for
session nodes); 2026.12.9 adds the agent schema steps 46 and 47 (transcript timestamps on
sessions and usage summary tables); 2026.12.10 keeps them. All of them only add columns and
tables, but OpenClaw 2026.12.5 and older refuse the migrated databases, so the encrypted Home
Assistant backup is the only way back. The start script, the wrapper and the options are those
of `0.5.99-full3`; the gate gains one check (the command owner, below), and its cron checks
follow 2026.12.9's change for automations without a recorded inference account (below). Node
requirement and launcher files are unchanged (`openclaw.mjs`, `cli-invocation.mjs` and the module that writes
`openclaw-install-owner.json` are byte-identical or differ only in chunk names), and
OpenClaw's updater still answers `host-managed` for the image's install record. The version
number stays `0.5.99`, the upstream wrapper's newest version; `-full4` counts this fork's
fourth release on it.

**What the update does.** From `0.5.99-full3`, `0.5.99-full2` or `0.5.99-full1` the gate
runs its short form once (mode `bump`: precheck with the backup check, cleanup, doctor
twice, postconditions), and the databases change one-way (state 41 → 42, agent 43 → 47).
The precheck refuses to start without an encrypted Home Assistant backup that holds the
version you update from and is younger than `gate_backup_max_age_hours` (24 hours by
default). Doctor saves plaintext pre-migration copies of the databases (`*.bak` next to
them); the gate records them and deletes them after `gate_cleanup_hours` (48 hours by
default; `oc-upgrade cleanup` shows when). The add-on then brings
the official plugins to 2026.12.10. After the migration the image of `0.5.99-full3` or older
stops with the HOLD `newer-state`: roll back only by restoring the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). From `0.5.94-full8` and
earlier, the change of release line described in
[OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) applies unchanged; read it and use the
runbooks in [Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade),
which now end on 2026.12.10 (`[gate] done: MIGRATED 2026.12.10 …`, schemas 42/47). Never install
`0.5.94-full5`.

Where this documentation describes the behaviour of 2026.12.3 to 2026.12.5 (read in source
or seen in a rehearsal), it was not checked again with 2026.12.10 unless the list below says
so. The commands and options the add-on uses, the environment variables it sets or removes
and the doctor lines the gate reads were checked against 2026.12.6, 2026.12.8, 2026.12.9 and
2026.12.10 and are unchanged, except for the cron inference-account lines below (one doctor
phrase of the HOLD `doctor-maintenance-refused` is gone since 2026.12.6; the code still matches
the other four).

**Automations without a recorded inference account (changed in OpenClaw 2026.12.9).**
2026.12.9 removed OpenClaw's recorded-inference-account system for automations (not named in
its changelog; read in source). A job without a recorded account is no longer refused
("Automation has no recorded inference account", openclaw/openclaw#192195): it chooses its
account the way a chat turn does, and its fallback chain goes on. A job whose recorded account
no longer exists logs `[cron:<id>] Recorded inference account <id> no longer exists; selecting
the account like a chat turn.` in OpenClaw's log and runs. Saved automations and CLI scripts
keep the permissions and sandbox role of the person who requested them (#215308, #216080,
#216180). Doctor no longer records accounts (its check `core/doctor/cron-inference-accounts`
is gone). For you this means: automations that 2026.12.5 or 2026.12.8 refused, or whose
fallback on a stored login ended their chain, run again after this update, on the account a
chat turn on the same model would use. If that account should not pay for an automation,
change the automation's model or fallbacks (`openclaw automations edit <id>`). The gate
follows this: on 2026.12.10 it no longer sets `models.providers.<p>.auth` (the config fixup of
[Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)),
prints none of the refusal warnings, plans and postcondition lines of that section, and
instead names the jobs once in the precheck: `[gate] 1/8 info: <n> enabled automation(s) have
no recorded inference account: OpenClaw 2026.12.10 no longer refuses such jobs; they choose
their account like a chat turn …`. Nothing to do before the update.

**Command owner (new in the add-on).** A chat allowlist (`channels.<id>.allowFrom`) does not
make a sender a command owner; only `commands.ownerAllowFrom` does. Without an owner,
owner-only tools (automations, repairs, configuration changes) are refused in chats, and
what a chat turn writes to memory counts as a non-owner write. OpenClaw's doctor only notes
"No channel command owner is configured". The gate's postconditions now repeat it as `WARN
[gate] 7/8 no channel command owner is configured (commands.ownerAllowFrom): …`, and when
the enabled channels allow exactly one sender they name the command for it, for example
`openclaw config set commands.ownerAllowFrom '["telegram:<id>"]'`. The gate never sets it
itself, and the warning does not stop the update.

**Patch set.** `oc-patches/2026.12.10/` has the four patches of the 2026.12.5 set
(`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`) with the same logic, rebuilt for 2026.12.10 (the 2026.12.8 set,
never shipped, became this one: the patched lines are unchanged apart from chunk names and
import order): the memory search
patch has a new anchor, the fresh-connection patch moved with Telegram's transport code into
`extensions/telegram/src/fetch-transport.ts`, the voice patch imports
`findTelegramRequestAuthorityError` from there, and the reply patch follows 2026.12.6's
de-duplication of reply files by path. None of the four is fixed upstream. The chunk with
openclaw/openclaw#190863 (`dist/plugin-node-capability-C3FKPhfC.mjs`) is unchanged, so there
is still no gateway path patch. Details are in
[Patches to OpenClaw's files](#patches-to-openclaws-files).

**What 2026.12.6 to 2026.12.10 change.**

Nothing new is on by default: sharing a session with other people, notifications through
chat apps and Web Push, the Memory Wiki and the choice of where an automation runs all need
you to turn them on. The new configuration keys are optional. Read in source and in
OpenClaw's changelogs:

- **Automations (cron):** automations resume once a database lock clears, one-shot retries
  survive a restart, recurring watchers keep undelivered alerts, idle automations stay alive,
  and cron maintenance is safe while agent databases close (openclaw/openclaw#215949,
  #215480, #215614, #215642, #204513, #211123); saved reminders no longer run again when
  their delivery times out, and scheduled runs keep the sender's permissions (#213943,
  #213765).
- **Telegram:** scheduled sends no longer fail on an inherited reply target (#213619, as in
  2026.12.5); photos in batched replies are kept (#215108, #215338); rich-message replies
  quote only the selected text (#213884).
- **Gateway:** a plugin reload no longer interrupts turns already accepted (#213470), recovery
  survives a failed reload (#214657), HTTP is served without waiting for the session list
  (#215082), the gateway starts with SQLite 3.55 FTS5 (#216358), and interrupted chat turns
  resume after a restart.
- **Doctor and updates:** doctor avoids unnecessary database copies (#215084); update checks
  read healthy state stores in place (#214600). The fixes to OpenClaw's own updater (restore
  of overwritten files, waiting for the old gateway) do not apply: the add-on keeps it out.
- **Agent commands:** the `openclaw` script OpenClaw writes for agent commands now also
  carries the gateway's identity variables when the state directory matches (#214637). The
  add-on puts no gateway token or password into the environment, so none ends up there.
- **2026.12.8:** silent automations stay silent and stale main-session announcements are suppressed (#215776, #217047); a Claude CLI answer reaches the requester even when a note arrives mid-turn (#214571); session discovery and history reads no longer hold up other gateway requests with large or cold histories (#217205, #216668); OpenClaw refuses a database with a newer schema before reading its catalog (#216654); interrupted upgrades can resume through doctor and the gateway start (#215650, #215340, #215597, #216504); creating a device setup code needs gateway administrator access (#215520); gateway tokens are rejected in assistant media URLs (#215033). Schemas, CLI, environment variables, configuration schema and the install-owner and owner modules are unchanged from 2026.12.7.
- **2026.12.9:** besides the automation change above: interrupted chats recover after a restart even when session reads are briefly unavailable (#215782); failure alerts of automations are retried after a failed delivery (#216647); shared credentials are no longer printed during dashboard recovery and diagnostic output masks credentials (#215062, #187718, #215012); Anthropic Sonnet 5.5 and Haiku 5.5 model profiles (#211591); memory search can exclude workspace paths (`memory.search.excludePaths`, optional; #188294); idle compaction after a warm summary is opt-in (`agents.defaults.compaction.idle`, off by default; #214604); session history search (#212668). Agent schema 46/47 (above).
- **2026.12.10:** GPT-6.3 Astra on a ChatGPT subscription through the bundled Codex app-server 0.177.3 (#218618) with its context and reasoning levels (#218602, #218616, #218613); OpenAI's recommended parallel-tool and low-verbosity defaults for GPT-6 and later, only on the direct OpenAI route (#217704); JSON Schema structured output for current OpenAI models on Chat Completions (#217879). Schemas, CLI options, environment variables, the launcher files and the install-owner, gateway path and owner modules are unchanged from 2026.12.9 and 2026.12.8.
- **Unchanged:** the OAuth refresh rules, the vLLM discovery message and the "Conversation
  context lookup is ambiguous" warning; the immediate fallback when a local model server
  refuses the connection (#212287) covers only the provider `ollama`, not an
  OpenAI-compatible local provider
  ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).

**Rehearsal.**

Sandbox run of the update from a state of `0.5.99-full3` with synthetic data: the gate ended with `[gate] done: MIGRATED 2026.12.10` after 4m27s (mode `bump` with the encrypted-backup check; schemas 41/43 → 42/47; doctor passes of 2m15s and 1m09s, both exit 0, the second without a config change), and the second start needed no gate (`no gate (migrated …)`, state 42, both agents 47). The gate printed no refusal warning, no config fixup and no account plan or postcondition line for automations; instead it printed once `1/8 info: 13 enabled automation(s) have no recorded inference account: OpenClaw 2026.12.10 no longer refuses such jobs; …`. The command owner check warned, as expected for the synthetic config. The gateway was ready after 34 seconds at the first start and 21 at the second. Five manual cron runs ended with `ok`: the three of the earlier rehearsals and the two synthetic jobs without a recorded account whose stored-login fallback 2026.12.8 had refused (one ran at once; the heartbeat job first reported `skipped` because the run was outside its active hours, and after `openclaw cron edit <id> --clear-active-hours` it ran `ok` on the synthetic model). `oc-health` reported 2026.12.10, and OpenClaw's updater answered `host-managed` (`host-owned-install`). Unlike 2026.12.8, the first gateway start left no `.pre-<build id>.convergence` copies: 2026.12.9 removed that capture. The add-on's cleanup, with its clock moved past `gate_cleanup_hours`, deleted the gate run's own copies, doctor's captures and its pre-migration `.bak` copies (9 items, 30.2 MiB); those were the only new files with secrets. Dist patches: all four apply to a fresh install (`node --check` passes); harnesses 31/31 on the patched dist, the unpatched dist fails 4 of the 7 reply cases.

The earlier rehearsal with 2026.12.8 (not shipped): sandbox run of the update from a state of `0.5.99-full3` with synthetic data: the gate ended with `[gate] done: MIGRATED 2026.12.8` after 8 minutes (mode `bump` with the encrypted-backup check; schemas 41/43 → 42/45; doctor passes of 3m19s and 2m42s, both exit 0, the second without a config change), and the second start needed no gate. The command owner check warned, as expected for the synthetic config, and named the config command for its one Telegram sender. The gateway was ready after 57 seconds at the first start and 30 at the second, three manual cron runs ended with `ok`, `oc-health` reported 2026.12.8, and OpenClaw's updater answered `host-managed`. The first gateway start left OpenClaw's one-time rollback copies `state/openclaw.sqlite.pre-2026.12.8-release-…Z.convergence` and one agent database copy (full plaintext copies); `oc-upgrade status` listed them, and the add-on's cleanup deleted them (6 files with their `-wal`/`-shm`) after a healthy start (tested with the cleanup clock moved past `gate_cleanup_hours`). Otherwise the new files with secrets were the gate run's own copies, doctor's captures and its pre-migration `.bak` copies, which the gate deletes 48 hours after the run. The same rehearsal with 2026.12.7 gave the same results.

**Runbook from `0.5.99-full3` (OpenClaw 2026.12.5) to `0.5.99-full4` (OpenClaw
2026.12.10).** The gate runs its short form (mode `bump`); the databases change one-way
(state 41 → 42, agent 43 → 47). From `0.5.99-full2` or `0.5.99-full1` the steps are the
same with that version in steps 1, 3 and 5. Steps 2–4 and 9 follow steps 2–4 and 6 of the
runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full3`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.5 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full3`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: OpenClaw 2026.12.5 cannot open the migrated state, so restoring this
   backup is the only rollback
   ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
4. Check that the add-on store offers `0.5.99-full4` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.99-full3)`. The doctor pass lines count the copies doctor saved (`… full
   pre-migration SQLite copy by doctor …`); they are deleted with the run. The precheck can
   repeat lines you know from earlier updates, for example `1/8 info: OpenClaw 2026.12.10
   turns on what this config does not set: …`, and once `1/8 info: <n> enabled automation(s)
   have no recorded inference account: OpenClaw 2026.12.10 no longer refuses such jobs; …`
   (above); none stops the update. The postconditions line names `schema 42/47` and `no
   gateway-start upgrade pending`.
6. If the postconditions warn `no channel command owner is configured`, set the owner as
   the line shows after the gateway has started (`openclaw config set
   commands.ownerAllowFrom '["<channel>:<sender id>"]'`; the gateway applies it without a
   restart), then check with `openclaw doctor --lint` that no owner finding is left.
7. Success ends with `[gate] done: MIGRATED 2026.12.10 …`; then the add-on brings the
   official plugins to 2026.12.10 (`INFO: Official plugins match OpenClaw 2026.12.10: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.10).`) and the gateway starts. If the gate
   holds: a hard code needs its fix; an acceptable code only after you have read its reason
   (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
8. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). Then check a chat with each agent, `openclaw
   automations list` and the Automations page (automations without a recorded account now
   run on the account a chat turn would use: check their run history), Telegram with a text and a voice message,
   memory search, MCP, and the Control UI on every device you use it on.
9. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.5 (`0.5.99-full3`)

`0.5.99-full3` bundles OpenClaw 2026.12.5 instead of 2026.12.4 (`0.5.99-full2`, released
2026-12-07). That is the only change: the start script, the migration gate, the wrapper and
the options are those of `0.5.99-full2`, and only OpenClaw and its patch set move.
2026.12.5 (published 2026-12-08) has 58 pull requests after 2026.12.4 and keeps its database
schemas (state 41, agent 43), its Node requirement and its launcher files (`openclaw.mjs`,
`cli-invocation.mjs` and the module that writes `openclaw-install-owner.json` are
byte-identical; the launcher module differs only in chunk names). Its only dependency change
is `@openclaw/ai` 2026.12.4 → 2026.12.5. The official plugins `@openclaw/brave-plugin`,
`@openclaw/acpx` and `@openclaw/codex` follow to 2026.12.5 as before; `@openclaw/acpx` still
pins the acpx library 0.21.1, the version of the image's global `acpx` CLI. The version
number stays `0.5.99`, the upstream wrapper's newest version; `-full3` counts this fork's
third release on it.

**What the update does.** From `0.5.99-full2` no database changes one-way: the schemas stay
as they are. Because the OpenClaw version changes, the migration gate still runs its short
form once (mode `bump`: precheck with the backup check, cleanup, doctor twice,
postconditions), and the add-on brings the official plugins to 2026.12.5 after it. The
rollback point is the encrypted Home Assistant backup you make right before the update, as
always ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
From `0.5.99-full1` the runbook in [OpenClaw 2026.12.4](#openclaw-2026124-0599-full2)
applies unchanged and now ends on 2026.12.5. From `0.5.94-full8` and earlier, the change of
release line described in [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) applies
unchanged; read it and use the runbooks in
[Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade), which now
end on 2026.12.5 (`[gate] done: MIGRATED 2026.12.5 …`). Never install `0.5.94-full5`.

Where this documentation describes the behaviour of 2026.12.3 or 2026.12.4 (read in source or
seen in a rehearsal), it was not checked again with 2026.12.5 unless the list below says so.
The gate's checks are the same for all three.

**Patch set.** `oc-patches/2026.12.5/` has the same four patches as the set for 2026.12.4:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. The four patched chunks are identical to those of 2026.12.4
apart from chunk names (`dist/memory-search-BTkyRwX2.mjs`, `dist/send-a_JBsUPy.mjs`,
`dist/fetch-CdHEP9ML.mjs`, `dist/bot-message-D9WiJxHM.mjs` with its helper
`dist/send-outbound-cz2TQxRn.mjs`). The chunk with openclaw/openclaw#190863
(`dist/plugin-node-capability-C3FKPhfC.mjs`) is unchanged, so there is still no gateway path
patch. Details are in [Patches to OpenClaw's files](#patches-to-openclaws-files).

**What 2026.12.5 changes.**

The commands and options the add-on uses, the environment variables it sets or removes, the
doctor lines the gate reads, the configuration keys and their defaults are unchanged, and
nothing new is on by default. OpenClaw's updater still answers `host-managed` for the image's
install record, and the add-on's marker check is unchanged. Read in source and in OpenClaw's
changelog (58 pull requests after 2026.12.4):

- **Telegram:** scheduled (cron) sends no longer fail on an inherited reply target
  (openclaw/openclaw#213619).
- **Gateway:** a plugin reload no longer interrupts a chat turn that already started; tool
  calls over HTTP or WebSocket get a retryable answer until the gateway is ready, and a
  finished child reply can reach its parent while new work is paused (#212870, #212871,
  #209831, #213470). The add-on uses neither of these HTTP or WebSocket tool calls.
- **Security fixes:** tool permissions follow the policies of the session and agent that use
  them (direct gateway requests, MCP Apps, ACP agents, phone-call tools; #213861, #214112,
  #214165 and others); resetting a session ends its public sharing; logs display safely in
  the terminal, support bundles redact credential arguments, and the Git check of a backup
  restore stays inside its target (#212590, #213063, #212797); a late message can no longer
  reopen a closed child session.
- **Agents and models:** a Claude CLI turn that timed out after it started a tool no longer
  falls back to another model and runs the tool again (#206538); context engines keep the
  active turn in view and compaction leaves room for its summary (#213850, #214560,
  #214743); Responses replay keeps tool results with their calls.
- **Other:** container workers can use the system's CA certificates (#213425); gateway
  updates clean up retired plugin files and restart checks use the installed service port
  (#213967, #212809; OpenClaw's own updater, which the add-on keeps out).
- **Unchanged:** the OAuth refresh rules, the vLLM discovery message and the "Conversation
  context lookup is ambiguous" warning
  ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).

**Rehearsal.**

Sandbox run of the update from a state of `0.5.99-full2` with synthetic data: the gate ended
with `[gate] done: MIGRATED 2026.12.5` after 12 minutes (doctor passes of 5m30s and 3m59s,
the second without a config change, no new SQLite copy by doctor because the schemas stay),
and the second start needed no gate. The gateway was ready after 42 to 52 seconds, three
manual cron runs ended with `ok`, `oc-health` found the gateway and reported `2026.12.5`,
and OpenClaw's updater answered `host-managed` (a gateway `update.run` call was refused with
the add-on's hint). At the first start (with network) the plugin maintenance moved the Brave
plugin to `2026.12.5` with a hot reload, and Telegram reconnected once; a start without
network replaced nothing. No gateway start left a new plaintext copy; the new files with
secrets were the gate run's own copies and doctor's captures, which the gate deletes 48 hours
after the run.

**Runbook from `0.5.99-full2` (OpenClaw 2026.12.4) to `0.5.99-full3` (OpenClaw
2026.12.5).** The gate runs its short form (mode `bump`); no database changes one-way.
Steps 2–4 and 8 follow steps 2–4 and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full2`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.4 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full2`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: restoring it is the rollback.
4. Check that the add-on store offers `0.5.99-full3` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.99-full2)`. The precheck can repeat lines you know from earlier updates, for example
   `1/8 info: OpenClaw 2026.12.5 turns on what this config does not set: …` while your
   configuration does not set those two keys; neither stops the update. The postconditions
   line names `no gateway-start upgrade pending`. Success ends with
   `[gate] done: MIGRATED 2026.12.5 …`; then the add-on brings the official plugins to
   2026.12.5 (`INFO: Official plugins match OpenClaw 2026.12.5: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.5).`) and the gateway starts.
6. If the gate holds: a hard code needs its fix; an acceptable code only after you have
   read its reason (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). Then check a chat with each agent, `openclaw
   automations list` and the Automations page, Telegram with a text and a voice message,
   memory search, MCP, and the Control UI on every device you use it on.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.4 (`0.5.99-full2`)

`0.5.99-full2` bundles OpenClaw 2026.12.4 instead of 2026.12.3 (`0.5.99-full1`, released
2026-12-06). That is the only change: the start script, the migration gate, the wrapper and
the options are those of `0.5.99-full1`, and only OpenClaw and its patch set move.
2026.12.4 has 204 commits after 2026.12.3 and keeps its database schemas (state 41, agent
43), its Node requirement and its launcher files (`openclaw.mjs`, `node-sqlite*.mjs` and
`release-launcher-forward.mjs` are byte-identical). Its only dependency change is
`@openclaw/ai` 2026.12.3 → 2026.12.4. The official plugins `@openclaw/brave-plugin`,
`@openclaw/acpx` and `@openclaw/codex` follow to 2026.12.4 as before; `@openclaw/acpx` still
pins the acpx library 0.21.1, the version of the image's global `acpx` CLI. The version
number stays `0.5.99`, the upstream wrapper's newest version; `-full2` counts this fork's
second release on it.

**What the update does.** From `0.5.99-full1` no database changes one-way: the schemas stay
as they are. Because the OpenClaw version changes, the migration gate still runs its short
form once (mode `bump`: precheck with the backup check, cleanup, doctor twice,
postconditions), and the add-on brings the official plugins to 2026.12.4 after it. The
rollback point is the encrypted Home Assistant backup you make right before the update, as
always ([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)).
From `0.5.94-full8` and earlier, the change of release line described in
[OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) applies unchanged; read it and use the
runbooks in [Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade),
which now end on 2026.12.4 (`[gate] done: MIGRATED 2026.12.4 …`). Never install
`0.5.94-full5`.

The text in [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1) quotes the gate's lines with
2026.12.3; with this version they name 2026.12.4. Where this documentation describes the
behaviour of 2026.12.3 (read in source or seen in a rehearsal), it was not checked again
with 2026.12.4 unless the list below says so. The gate's checks are the same for both.

**Patch set.** `oc-patches/2026.12.4/` has the same four patches as the set for 2026.12.3:
`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
`telegram-reply-self-audio`. The patched source files are unchanged; only the chunk names
differ (`dist/memory-search-Ceur4nll.mjs`, `dist/send-5wuA2GlS.mjs`, `dist/fetch-CdHEP9ML.mjs`,
`dist/bot-message--JLypLlf.mjs` with its helper `dist/send-outbound-DmzfRLjb.mjs`). The chunk
with openclaw/openclaw#190863 (`dist/plugin-node-capability-C3FKPhfC.mjs`) is unchanged, so
there is still no gateway path patch. Details are in
[Patches to OpenClaw's files](#patches-to-openclaws-files).

**What 2026.12.4 changes.**

The commands the add-on uses, the doctor lines the gate reads, the configuration keys and
their defaults are unchanged, and nothing new is on by default. Read in source and in
OpenClaw's changelog (204 commits after 2026.12.3):

- **The launcher variable reaches one process less.** From 2026.12.4 OpenClaw removes
  `OPENCLAW_RELEASE_LAUNCHER_FORWARDED` once its command line runs, so that what it starts
  follows an updater's release again (openclaw/openclaw, 20d8f381f25). The gateway and every
  command the add-on or its wrapper starts still run the image's tree; the gateway's own
  children (its plugin maintenance, cron scripts, agent commands) no longer carry the
  variable. They stay on the image's tree because the add-on holds when the package holds
  a launcher marker, at start and before every gateway restart
  ([`openclaw update` is disabled](#openclaw-update-is-disabled)).
- **Agent commands run in bash.** When `SHELL` is not set, OpenClaw now prefers bash over sh
  for an agent's shell commands (4884a289266). The add-on sets no `SHELL`, so commands an
  agent runs use bash instead of dash.
- **The gateway stops cleanly on SIGHUP** instead of ending at once (88b82176789). The
  add-on sends SIGHUP only to nginx.
- **Security fixes:** exec approvals now match bash long options before `-c` and limit
  process access to the session's sandbox; restarted work keeps the requester's access, and
  automations scheduled from a read-only conversation stay read-only; phone notifications no
  longer run with the owner's tool authority; the model policy also covers Talk,
  transcription and media generation; reply attachments stay inside their workspace;
  `npm:`, `git:` and `clawhub:` plugin sources are no longer overridden by a local path of
  the same name; tar 8.0.5 for archives.
- **Cron and automations:** fixes only (rate-limited recurring jobs return to their schedule,
  a one-shot watcher no longer runs twice after an edit, queued notices survive edits).
- **Unchanged:** the OAuth refresh rules (a refresh that cannot reach the provider still
  leaves the login signed out), the vLLM discovery message and the "Conversation context
  lookup is ambiguous" warning ([Known limits](#known-limits-with-openclaw-20261010-to-2026123)).

**Rehearsal.**

Sandbox run of the update from a state of `0.5.99-full1` with synthetic data: the gate ended
with `[gate] done: MIGRATED 2026.12.4` after 11 minutes (doctor passes of 4m55s and 3m54s,
the second without a config change, no new SQLite copy by doctor because the schemas stay),
and the second start needed no gate. The gateway was ready after 44 to 49 seconds, three
manual cron runs ended with `ok`, `oc-health` found the gateway, and OpenClaw's updater
answered `host-managed`. At the first start (with network) the plugin maintenance replaced
the Brave plugin and restarted the Telegram account once; a start without network waited
about three minutes for the registry and replaced nothing. No gateway start left a new
plaintext copy; the new files with secrets were the gate run's own copies and doctor's
captures, which the add-on deletes after `gate_cleanup_hours`.

**Runbook from `0.5.99-full1` (OpenClaw 2026.12.3) to `0.5.99-full2` or later (OpenClaw
2026.12.4 or later).** The add-on store now offers `0.5.99-full4` (OpenClaw 2026.12.10); to it
use the runbook in [OpenClaw 2026.12.10](#openclaw-20261210-0599-full4), because the databases
change one-way (state 41 → 42, agent 43 → 47). To `0.5.99-full2` or `0.5.99-full3` the gate
runs its short form (mode `bump`) and no database changes one-way.
Steps 2–4 and 8 follow steps 2–4 and 6 of the runbook from `0.5.93-full2`
([Upgrade checks and migration gate](#upgrade-checks-and-migration-gate-oc-upgrade)).

1. On `0.5.99-full1`: `oc-upgrade check` → exit code `0` or `4`, and
   `migrated: 2026.12.3 (…)`. Exit code `2` or `3`: do not update, ask first.
2. Turn auto-update off and pause automatic backups for the window.
3. Stop the add-on and create the encrypted Home Assistant backup, holding `0.5.99-full1`
   and younger than `gate_backup_max_age_hours`; a partial backup with only this add-on is
   enough. Keep it: restoring it is the rollback.
4. Check that the add-on store offers `0.5.99-full4` (reload the store), then update with
   the add-on still stopped, start it and leave the log open.
5. The precheck line names `HA backup ok ('<name>', … old, encrypted, add-on
   0.5.99-full1)`. The precheck can repeat lines you know from the update to `0.5.99-full1`,
   for example `1/8 info: OpenClaw 2026.12.10 turns on what this config does not set: …`
   while your configuration does not set those two keys; neither stops the update. The
   postconditions line names `no gateway-start upgrade pending`. Success ends with
   `[gate] done: MIGRATED 2026.12.10 …`; then the add-on brings the official plugins to
   2026.12.10 (`INFO: Official plugins match OpenClaw 2026.12.10: …`,
   `INFO: Brave web-search plugin ensured (@2026.12.10).`) and the gateway starts.
6. If the gate holds: a hard code needs its fix; an acceptable code only after you have
   read its reason (`oc-upgrade status`). A HOLD in `precheck` has changed nothing.
7. Afterwards: `oc-upgrade status`, and that the gateway is up (add-on log, add-on page,
   the health sensors if you use them). Then check a chat with each agent, `openclaw
   automations list` and the Automations page, Telegram with a text and a voice message,
   memory search, MCP, and the Control UI on every device you use it on.
8. Keep the encrypted Home Assistant backup until you are sure.

#### OpenClaw 2026.12.3 (`0.5.99-full1`)

`0.5.99-full1` bundles OpenClaw 2026.12.3, the third release of the 2026.12 line
(2026.12.1 and 2026.12.2 were skipped). OpenClaw cut this line from its main line, not from
the release branch of 2026.11.10 to 2026.11.13: its changelog index lists it after
2026.11.7, the record for 2026.12.1 counts 837 pull requests and names 571 more as already
shipped with 2026.11.13, that of 2026.12.2 counts 37, and that of 2026.12.3 counts 258.
`0.5.99-full1` was first prepared with 2026.12.2 and ships 2026.12.3 instead. 2026.12.3 has
284 commits after 2026.12.2, with the same database schemas (state 41, agent 43), the same
Node requirement and the same launcher files; its only dependency change is `@openclaw/ai`
2026.12.2 → 2026.12.3. It fixes doctor's config repair after the Codex plugin update
itself (openclaw/openclaw#211459), so the add-on drops its patch for it
([Doctor's config repair after the Codex plugin update](#doctors-config-repair-after-the-codex-plugin-update-openclaw-20261110-to-2026122)).
The update is a change of release line again:
the databases change one-way (state 40 → 41, agent 42 → 43), OpenClaw has a new updater, its
gateway start migrates the state in another way, and some defaults change. What that means
for an installation that runs `0.5.94-full8` is listed under "From 2026.11.13 to 2026.12.3"
below; read it before you update. The add-on's version follows the upstream wrapper's
numbering again from this release: `0.5.99` is the upstream wrapper's newest version (its
0.5.95 to 0.5.99 are OpenClaw version bumps, to 2026.10.4, 2026.10.6, 2026.11.2, 2026.11.4
and 2026.11.12), and `-full1` counts this fork's releases on it. The version before it is
`0.5.94-full8`.

`0.5.94-full8` bundled OpenClaw 2026.11.13, the fourth release of the 2026.11.10 line
(`0.5.94-full7` bundled its second, 2026.11.11; 2026.11.12 was skipped).
OpenClaw branched that release line from its main line on 2026-11-16. It is not the successor of 2026.11.8 or 2026.11.9 (the 2026.11.5
line, which `0.5.94-full7` was first prepared with and never shipped), and 2026.11.4
(`0.5.94-full6`) ended the separate 2026.11.3 line. 2026.11.13 carries the fixes of
2026.11.4 as forward-ports, not as the same commits, except the delegation-policy follow-up
(below). An update from `0.5.94-full6` therefore behaves like a
change of release line too: the databases change one-way (from 2026.11.4 to 2026.12.3:
state 22 → 41, agent 27 → 43). OpenClaw's own changelogs do not list every change: that of
2026.11.10 omits its last 126 commits (for example openclaw/openclaw#204916, included configs
on the first start after an upgrade, and #204908, gateway upgrades with unreadable optional
state files), and that of 2026.11.11 names 7 pull requests of the 134 commits since
2026.11.10 (not, for example, #205709, the start after an unclean stop, below). 2026.11.12
and 2026.11.13 together are 828 commits; what they change for an installation that
runs 2026.11.11 is listed under "From 2026.11.11 to 2026.11.13" below.

"Changes you may notice" lists what came with the 2026.11.10 line, for an installation that
updates from `0.5.94-full6` or earlier. It was written for 2026.11.11 and 2026.11.13; the
checks of the gate behind it were compared with 2026.12.2 and are unchanged, but the single
points were not tried again with the 2026.12 line unless "From 2026.11.13 to 2026.12.3"
says so.
The add-on leaves OpenClaw's new defaults as they are.

**Changes you may notice**

- **Telegram "couldn't confirm" notice.** OpenClaw fixed the notice for a reply that is
  still being delivered itself (openclaw/openclaw#154417): the add-on's two patches for it
  are gone ([Telegram replies with voice](#telegram-replies-with-voice-hotfix-tg-20261023)).
  When OpenClaw's delivery recovery gives up on a reply (retries used up, outcome unknown),
  the notice comes at once, without a new message from you, as with 2026.11.4
  (openclaw/openclaw#195400).
- **`apply_patch` outside the workspace.** For host execution (no sandbox) OpenClaw
  2026.11.4 kept `apply_patch` inside the agent's workspace unless
  `tools.exec.applyPatch.workspaceOnly` was `false`. 2026.11.10 and later (fef5e6bfc485) may write and
  delete outside the workspace unless that key is `true`. For an agent that reads
  untrusted input (mail, web pages), set `tools.exec.applyPatch.workspaceOnly: true`
  (global), deny the tool `apply_patch` for that agent, or use a restricted session mode.
  A `tools.deny` entry for `write` does not cover `apply_patch`.
- **Plugins' own Control UI code.** `gateway.controlUi.experimental.customPlugins` is now
  on by default (de50262a1f96): enabled plugins you installed yourself may add native pages
  to the Control UI, and that code runs with the signed-in viewer's gateway permissions.
  None of `@openclaw/codex`, `@openclaw/acpx` and the Brave plugin ships such pages. To keep
  it off, set `gateway.controlUi.experimental.customPlugins: false` (it applies without a
  restart; reload open tabs). An explicit `false` stays off across updates.
- **Chat cold storage is on by default.** `session.maintenance.coldStorage.enabled` is now
  `true` by default (2026.11.4: `false`; openclaw/openclaw#199899, `afterDays` 30). At start
  and then every minute, OpenClaw moves chats that were inactive for 30 days into compressed
  archives, `/config/.openclaw/agents/<id>/sessions/cold/<sha256>.jsonl.zst`, and keeps the
  session's metadata. Opening such a chat restores its history; chat lists show no
  last-message preview for it. The add-on keeps this default. **The archives are required
  history:** OpenClaw cannot open an archived chat without its file ("Cold transcript archive
  … is missing or unreadable. Restore it from a backup"). They are part of the add-on's
  Home Assistant backup (no `backup_exclude` pattern matches them), and the add-on never
  deletes them; keep them in every encrypted backup. `session.maintenance.coldStorage.enabled:
  false` stops further archiving; chats already archived stay archived.
- **Memory bound for shell commands.** On Linux, exec commands on the gateway host now run
  under a memory bound for their whole process tree: the smaller of a quarter of the host's
  (or the container's cgroup) memory and half of the memory left after the gateway itself
  (openclaw/openclaw#182111). There is no setting. A memory-heavy command of an agent on a
  small Home Assistant host can be stopped.
- **Cron jobs without an owner.** A chat request to change what an automation without an
  owner runs is refused (openclaw/openclaw#198621). Change such jobs on the Control UI's
  Automations page or with `openclaw automations edit`.
- **What scheduled runs may do.** Scheduled runs get an execution context of their own from
  the conversation that created the automation. Doctor prints a read-only "Scheduled-run
  access review": automations that lose access at their next run (for example owner-only
  tools when the creator is not an owner, `sessions_yield`, the unscoped automations tool on
  CLI backends), automations that pause because the conversation that created them is gone
  (restore it and `openclaw automations enable <id>`, or recreate the automation),
  automations on a CLI backend that now get the owner-only tools embedded runs already had,
  and automations without conversation memory. Doctor also notes cron jobs with tools that
  keep the restrictive legacy sender policy (`openclaw automations edit <id> --tools …` sets
  an explicit tool cap). The gate repeats the headings at the end of its run (`WARN`/`info:
  doctor: …`); the job lists are in `oc-upgrade log`. In the 2026.11.8 rehearsal the two
  migrated heartbeat jobs lost `sessions_yield` and the unscoped automations tool.
- **Repeated Telegram text, rarely.** A routed Telegram final reply whose send stayed
  ambiguous is replayed once (openclaw/openclaw#192779): in rare cases a text answer arrives
  twice. Replies with voice or other media are never replayed.
- **Telegram after an update id reset.** The bot keeps receiving messages when Telegram
  resets its update ids (openclaw/openclaw#201167). Before, it could stop receiving while
  its status still showed it running.
- **Heartbeat becomes a cron job.** OpenClaw retired the heartbeat settings
  (openclaw/openclaw#179387): doctor turns `agents.defaults.heartbeat` and the agents'
  `heartbeat` blocks (and the heartbeat jobs of earlier versions) into one ordinary cron job
  per enrolled agent (an agent turn with the heartbeat prompt, only when the agent is idle,
  skipped while its cron scratch is empty; delivery `none` when the target was `none`).
  With `agents.defaults.heartbeat` alone (no `agentId`, no heartbeat block of an agent)
  every configured agent is enrolled, so each agent gets its own job. Doctor moves `HEARTBEAT.md` into that job's cron scratch (a copy stays in
  `/config/.openclaw/backups/heartbeat-migration/`), and the schema refuses the old keys
  afterwards. The precheck says so (`1/8 info: heartbeat (…): OpenClaw 2026.12.3 retires the
  heartbeat settings; …`), and the end of the run too (`info: doctor: doctor turned the
  heartbeat settings into ordinary cron jobs …`). These jobs have no fallbacks of their own: they run
  on the agent's model chain, now as a cron chain, where a fallback on a stored login
  without a recorded account stops the run
  ([Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).
  The add-on does not change them. After the first start, give each of them fallbacks that
  need no stored login (`openclaw automations list` shows them; `openclaw automations edit
  <id> --fallbacks <list>`, or `--fallbacks ""` for none); the cron report after the
  migration includes them. Coming from 0.5.93, the gate no longer writes its two heartbeat
  pins (`agents.defaults.heartbeat.agentId`, `.target`).
- **Cron failure notices from the first failure.** A cron job that notifies about failures
  (a delivery route, `cron.failureAlert`, or the conversation that owns the job) now does
  so from its first failed run (2026.11.4: from the second), at most once an hour and the
  same failure at most once a day. A heartbeat job that stops at a refused fallback sends
  one at its first such run.
- **Cron fallbacks of account-bound jobs** (openclaw/openclaw#196539). A cron job with a
  recorded inference account now runs its fallbacks on other providers on live credentials,
  as an interactive run does. Only its candidates on the recorded provider use the recorded
  account; there is no account per fallback. A job without a recorded account is refused at
  a fallback on a stored login as before, and that stops its chain
  (openclaw/openclaw#192195). Doctor also records the account of a job on the Codex runtime
  (openclaw/openclaw#189979). The add-on binds none of your jobs; the gate's texts describe
  the new behaviour
  ([Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).
- **Fewer cron warnings at gateway start** (openclaw/openclaw#195905). `cron: automation has
  no recorded inference account …` is written only for unbound jobs whose own model is on a
  stored login, or on a key variable that is missing for the gateway; jobs on a configured
  key get none. From 2026.11.13 it also names saved system-event jobs without an account
  and unbound jobs on the Codex runtime with a stored profile ("From 2026.11.11 to
  2026.11.13" below).
- **Skill Workshop is a bundled plugin** (openclaw/openclaw#190365). Its settings live in
  `plugins.entries.skill-workshop.config` now: doctor moves `skills.workshop` there (values
  already in the plugin config win), and the schema refuses `skills.workshop` afterwards.
  Drafts are kept in the owner agent's `workshop-skills/.drafts/`; doctor moves the drafts an
  earlier doctor exported to `.archive/.retired-proposals/` there (`/learn drafts` lists
  them; [Skill Workshop proposals](#skill-workshop-proposals-openclaw-20261010)).
- **Codex plugin minimum.** OpenClaw 2026.11.10 and later no longer load an enabled `@openclaw/codex` below
  2026.11.5-beta.1 (openclaw/openclaw#192760), unless it has exactly OpenClaw's version.
  Doctor and the add-on's plugin step bring it to the bundled version
  ([Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).
- **Start after an unclean stop.** When the add-on's container was killed (out of memory, a
  forced stop after the stop timeout), the gateway's state lock of the old container stays
  behind. The new container cannot inspect that owner (another PID namespace), so OpenClaw
  waits until the lock has not been renewed for 90 seconds and then takes it over
  (openclaw/openclaw#205709): the gate's first doctor pass or the gateway start can take up
  to about 90 seconds longer than usual (rehearsed: the gateway was ready after 114 s
  instead of about 30 s, with `waiting for the previous Gateway to stop (last heartbeat …s
  ago)` and `state ownership acquired after 85.1 s` in its log; a doctor pass waited 76 s).
  During that time other `openclaw` commands in the terminal that need the state (for
  example `openclaw sessions`, `openclaw plugins list`) end at once with `cannot verify
  Gateway ownership from this process …`: wait and run them again. After a normal stop the
  lock is released, and after a reboot of the host the old owner counts as stopped, so
  neither waits. The wait can also be absent when the new container happens to get the old
  one's PID namespace number. 2026.11.10 did not take such a lock over by itself; 2026.11.4
  did, after the same 90 seconds.
- **Model rows without an API.** A model you listed yourself in
  `models.providers.<provider>.models` of `openclaw.json` now runs as an OpenAI-compatible
  model unless the row or its provider block sets `api` or `baseUrl`, also when OpenClaw's
  own catalog knows the model. For every provider but `openai` each request to it then
  fails before it reaches the network: `Provider "google" requires an explicit base URL
  before using an OpenAI-compatible API. Reload provider metadata or configure an
  endpoint.` It fails as the primary model and as a fallback. OpenClaw 2026.11.4 used the
  provider's own API for such a row. Rehearsed with a `google` row: after
  `openclaw config set models.providers.google.api google-generative-ai` the model reached
  Google's endpoint again. The precheck warns (`WARN [gate] 1/8 model providers: … Affected:
  google: <model> (set models.providers.google.api to google-generative-ai) …`; it names
  the API from OpenClaw's bundled provider manifests) and the migration continues;
  `openclaw config validate`, doctor and `openclaw models status` do not report it. Set
  the key before or after the update (it is valid in 2026.11.4 too). A provider block
  without model rows, and one with a `baseUrl` (local servers, OpenAI-compatible
  endpoints), is not affected.
- **Replies to the bot's own documents.** The exception of the hotfix TG-20261112 for a
  document the bot sent now depends on what OpenClaw cached
  ([below](#telegram-replies-to-the-assistants-own-voice-messages-hotfix-tg-20261112)).
- **New commands.** The wrapper refuses `openclaw database migration-capture create|restore`
  and `openclaw database restore-session-dependencies` outside a HOLD too, unless
  `OC_ADDON_UNSAFE=1`: they copy the state with its secrets into plaintext files the add-on
  does not track, or replace it outside the add-on's backup and migration steps. Back up
  with an encrypted Home Assistant backup instead. `openclaw database migration-capture
  capabilities` only prints JSON and passes. The other new commands pass, for example
  `openclaw pair <code>` (approves a browser that shows a pairing code and gives it
  administrator control of the gateway) and `openclaw id …` (OpenClaw ID remote access,
  off by default); see SECURITY.md. During a HOLD the wrapper refuses all of them, as before.

**From 2026.11.11 to 2026.11.13.** What changes for an installation that runs
`0.5.94-full7`. The configuration schema, the database schemas and the commands the add-on
uses are unchanged, and no setting has to be changed before the update.

- **Saved system-event cron jobs get an inference account**
  (openclaw/openclaw#207275). A cron job of the kind system event (a reminder that posts
  a text into a session, usually the main session) had no recorded account, and OpenClaw
  refused its run when the session's model was on a stored login (`Automation has no
  recorded inference account`). Doctor now records the account for these jobs too, in the
  gate's doctor passes: the account of the model their session runs on. A system-event job
  you create from now on follows its session's current account and needs none. The
  precheck lists the saved jobs (`1/8 info: N saved system-event cron job(s) … have no
  recorded inference account: OpenClaw 2026.12.3 doctor records one for such jobs too …`);
  the end of the run and `oc-upgrade status` list those that now have an account (`N saved
  system-event cron job(s) … have a recorded inference account …`, with the provider) and
  those doctor left without one, with the command that records it (`openclaw automations
  edit <id> --model '<the session's model>@<profile id>'`, which records only the account).
  A job whose session model is on a configured key needs no account and runs as before. The
  add-on still binds none of your jobs itself. In the rehearsal, doctor recorded these
  accounts only in the gate's second doctor pass: in the first, right after it had updated
  the official plugins, it left every job on a stored login with `Automation … inference
  account was not migrated: Plugin acpx Doctor source must be prepared before loading` (a
  warning in the doctor log of pass 1, no hold). The second pass recorded them and saved
  its pre-repair copy of the state database, which the add-on deletes with the run's
  captures. The gateway's start warning (`cron: automation has no recorded
  inference account …`) now also names these jobs, and an unbound job on the Codex runtime
  whose first credential is a stored profile (openclaw/openclaw#205873).
- **Scheduled runs that have to report** (openclaw/openclaw#207044). OpenClaw changed the
  instruction it gives every scheduled run: a job that asks for a status, digest or report
  on every run is told to deliver it even when nothing changed, and only a conditional
  check stays quiet while its condition is not met. A job that stayed silent on "nothing
  new" may now send its report each time. To keep a job quiet, say in its prompt that it
  reports only when something specific happens.
- **A run that only prints a tool call fails** (2026.11.12, openclaw/openclaw#206441).
  When the model writes the tool call as text instead of calling the tool, OpenClaw tries
  once more and then ends the run as incomplete. Such a run counted as `ok` before without
  having done the work; a job on a model with weak tool calling can now show as failed and
  send a failure notice.
- **Jobs recorded with their conversation by key only read its memory**
  (openclaw/openclaw#208143). A detached job that OpenClaw could not bind to the
  conversation that created it now reads that conversation's memory in its runs, including
  the owner's private memory when it was created in the owner's direct chat. Board and
  workspace stay the run's own. Doctor's "Scheduled-run access review" counts these jobs;
  the gate repeats the count (`N automation(s) are recorded with their creating
  conversation by key only …`).
- **Rate-limited jobs wait for the provider's reset time**, also across a restart
  (openclaw/openclaw#207091, #208072).
- **`openclaw agent` waits longer.** Without `--timeout`, `openclaw agent` now waits up to
  `agents.defaults.timeoutSeconds` (48 hours by default) instead of 600 seconds
  (openclaw/openclaw#208522). A script or Home Assistant automation that calls `openclaw
  agent` and relied on the 10-minute stop should pass `--timeout 600`. The add-on itself
  never calls it.
- **Less background work when memory is short** (openclaw/openclaw#205119, #208305). When
  the memory still available to the gateway is at or below 20 % (of the container's limit,
  or of the host's memory when the container has none), the gateway postpones optional
  background work and tries again later: the database page-cache warm-up, the prewarms
  after the start, the clean-up of the cron run history, maintenance after the start and
  update checks. Chats and scheduled runs are not postponed.
- **Telegram.** A send on a fresh connection that Telegram resets before OpenClaw sent the
  request is retried (text; with the add-on's hotfix also voice and audio uploads). A
  direct-message thread with a session of its own no longer gets Telegram's own chat
  window added to the prompt.
- **Now included.** Touch scrolling of dashboard panels in the Control UI
  (openclaw/openclaw#196797) and the fix for overlapping sidebar sessions (#200853), which
  2026.11.11 lacked; doctor's repair of session titles that were left as internal-wake
  markers; and the follow-up to the delegated-changes fix that 2026.11.11 had dropped
  ([Delegated changes](#delegated-changes-openclaw-2026114-ghsa-pw3x-g8v8-fvj2)).
- **Unchanged and still patched by the add-on.** The memory search half-life, the two
  Telegram hotfixes and doctor's config repair after the Codex plugin update
  (openclaw/openclaw#205695 was still open in 2026.11.13; 2026.12.3 fixes it, below).

**From 2026.11.13 to 2026.12.3.** What changes for an installation that runs
`0.5.94-full8` (for `0.5.94-full7` together with the part above). The commands the add-on
uses and the keys it sets are unchanged, and the configuration schema only gains keys. No
setting has to be changed before the update; three things are worth a decision afterwards
(the model of agents without one, and the two features that are now on by default). Where
a point says "read in source", it was not tried in a sandbox. "The rehearsals" are sandbox
runs of this update with synthetic data, each with the migration gate, a second start,
gateway starts with and without network, manual cron runs, and a search for new plaintext
copies of secrets: one with 2026.12.3 from a state of `0.5.94-full8`, and two with
2026.12.2, the first candidate of this version, from states of `0.5.94-full8` and
`0.5.94-full7`. All ended with `[gate] done: MIGRATED …` after eight and a half to nine
minutes (two doctor passes of three to four minutes each, the second without a config
change), and the second start needed no gate. Unless a point names 2026.12.2, the
observations below were made with 2026.12.3.

- **The databases change one-way again.** The gate's doctor passes migrate the state
  database from schema 40 to 41 and every agent database from 42 to 43. OpenClaw 2026.11.13
  refuses the result (`uses newer schema version 41; this build supports 40`), so the only
  way back to `0.5.94-full8` is the encrypted Home Assistant backup from before the update.
  Doctor saves a full plaintext copy of each agent database it migrates (not a table-scoped
  one); the gate deletes these copies with the run
  ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)).
- **The gateway start migrates on the live files.** OpenClaw 2026.12 no longer upgrades an
  outdated state by copy and swap when the gateway starts: it migrates the live databases,
  one-way and without a backup check, and ends with exit code 78 when a step fails. After
  a clean gate run nothing is left for it. The gate's checks and HOLD codes are the same;
  their texts say what the start would do
  ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)).
- **OpenClaw's new updater is kept out.** OpenClaw 2026.12 updates itself in a new way
  (openclaw/openclaw#203194): it prepares each version as a "release" in the state
  directory (`/config/.openclaw/git-install/releases/<id>/`, with a launcher
  `git-install/openclaw-launcher.mjs`) and writes a marker file `.openclaw-launcher` into
  the installed package. From then on the package's entry hands every start over to that
  launcher, that is to an OpenClaw in the state directory instead of the installed one. In
  the add-on this would replace the image's pinned, patched OpenClaw by one that neither the
  image build nor the migration gate has seen, so the add-on closes each step:
  - `openclaw update` stays refused by the wrapper, with its new forms `update
    check-release`, `update publish-app` and `update plugins`; OpenClaw's automatic update
    stays off, and under the add-on's supervision mode OpenClaw refuses the update request
    of a client (`update.run`) as before.
  - The gateway, every `openclaw` command and the gate's doctor run with
    `OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1`. With it the package's entry never hands over
    to a launcher: the OpenClaw of the image runs, whatever a marker says.
  - The image carries `openclaw-install-owner.json` in the package, which names the add-on
    image as the owner of the installation. OpenClaw then treats the installation as
    managed by its host: in the rehearsals its updater reported `host-managed` (`Managed
    by the OpenClaw Assistant add-on image. Update the add-on in Home Assistant …`) and the
    gateway refused a client's `update.run` with the same sentence.
  - A marker file in the package (`.openclaw-launcher`, or `.git/openclaw-launcher`) counts
    as a changed runtime: the add-on holds at start and before every gateway restart, as
    for a second `openclaw` (checked in the sandbox with a marker file and with a dangling
    link). Reinstall or rebuild the add-on to recover. The image build
    fails when the freshly installed package holds one.
  - `/config/.openclaw/git-install` can only come from a use of the state outside the
    add-on. The add-on does not run what it holds and says so at start (`WARN:
    /config/.openclaw/git-install exists: releases prepared by OpenClaw's own updater …
    The folder only takes disk space: delete it if you do not need it.`).

  See [`openclaw update` is disabled](#openclaw-update-is-disabled).
- **Plugin maintenance by the gateway.** About a minute after it is ready, every gateway
  start of 2026.12 runs `openclaw update plugins` as a child process of its own
  (openclaw/openclaw#209068). It asks the npm registry for each installed official plugin
  in the gateway's own version (`npm view @openclaw/<plugin>@2026.12.3 …`), brings the
  plugins to that version, reloads the ones it replaced and removes old plugin generations
  and captures. No setting or variable turns it off, and it starts the package directly,
  not through the add-on's wrapper, so the wrapper's refusal of `openclaw update` does not
  reach it. The add-on does not block it: its target is the same version that doctor and
  the add-on's own plugin step install before the gateway starts
  ([Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).
  What it means:
  - The running gateway contacts the npm registry after every start. Until now only the
    gate's doctor and the add-on's plugin step did, with the gateway stopped (SECURITY.md,
    section 5).
  - In the rehearsals, the first gateway start after the update (with network): about
    45 seconds after the gateway was ready it logged `Plugin replacement applied: brave,
    codex`, although both plugins already had the bundled version, rewrote their install
    records, restarted the Telegram account once (`reason: plugin-reload`) and removed
    retained plugin generations and captures. Scheduled runs worked meanwhile, and
    `openclaw.json` was not changed.
  - A later start with network (rehearsed with 2026.12.2) only asked the registry and
    removed old captures, within seconds: nothing was replaced and Telegram was not
    restarted.
  - A start without network: the child waited for one `npm view` after the other (about
    three and a half minutes in total, 270 to 450 MB of memory) and held OpenClaw's plugin
    lifecycle lease that long, so other plugin commands wait. Nothing was replaced, and the
    gateway worked meanwhile.
  - Expect one short Telegram reconnect about a minute after the first start of a new
    add-on version, and on a small host a few hundred MB of extra memory while the child
    runs.
- **The gateway process has no `openclaw-gateway` title any more.** On Linux a foreground
  `openclaw gateway run` now keeps its command line (`node …/openclaw.mjs gateway run`)
  and sets no process title. The add-on's own checks (the session-lock cleanup, the search
  for the gateway's process at start and before a restart, `oc-health` and with it the
  [health sensors](#6g-home-assistant-health-sensors), `oc-gateway`) look for both forms
  now. A script of your own that uses `pgrep -f openclaw-gateway` or `pkill -f
  openclaw-gateway` no longer finds the gateway: match `openclaw\.mjs gateway run` as well,
  or ask the port (`ss -tlnp`).
- **No model is picked for you.** Up to 2026.11.13 an agent without a configured primary
  model ran `openai/gpt-6-astra`. 2026.12 picks none (openclaw/openclaw#203271): such an
  agent's chats, and its cron jobs without a model of their own, answer `No model is
  configured. Choose one in Settings → Models, send /model <provider/model> in chat, or run
  openclaw models set <provider/model>.` What happens for you depends on the configuration,
  and the precheck says which case applies (`WARN [gate] 1/8 model selection: N agent(s)
  have no primary model configured (…) …`; no HOLD):
  - `agents.defaults.model` (or each agent's own `model`) names a primary: nothing changes,
    and no line is printed.
  - No primary, and `openclaw.json` was last written by OpenClaw 2026.11.6 or earlier:
    doctor writes the former model into the configuration during the migration; the gate
    repeats its line at the end of the run. 2026.11.7 to 2026.11.13 stamp their version on
    every configuration write, so an installation that has run `0.5.94-full7` or
    `0.5.94-full8` is normally not in this case.
  - No primary, but model rows in `models.providers`: OpenClaw takes the first model of the
    first provider in the file's order, which can be another model than before.
  - Neither: no model until you choose one. The Control UI opens its Models page in setup
    mode (openclaw/openclaw#210165).

  To choose: Control UI, Settings, Models; `/model <provider/model>` in a chat; or
  `openclaw models set <provider/model>` in the add-on terminal, before or after the update.
- **Cron jobs get an owner.** Doctor saves the profile of the person who created a job as
  its owner (openclaw/openclaw#201287; `Saved the recorded creator profile as the owner for
  N automation(s); existing tool permissions were preserved.`). A job whose recorded human
  creator has no profile id is **paused** (`Paused automation <id>: the recorded creator
  profile has no ID. …`): select its owner on the Automations page of the Control UI, review
  it and enable it again (`openclaw automations enable <id>`). The gate repeats both lines
  at the end of the run, the pause as a `WARN`. At each run OpenClaw now checks the owner:
  a job whose owner profile no longer exists is refused (`I did not run this automation.
  The automation's human owner no longer exists. …`). In the rehearsals, jobs that had
  been created with the `openclaw` command in a terminal (no human creator recorded) were
  neither paused nor refused; three manual runs ended with `ok`.
- **Failing cron jobs are no longer switched off.** OpenClaw used to disable a recurring
  job after ten failed runs in a row. 2026.12 keeps it enabled with its schedule, backoff
  and last error (openclaw/openclaw#203106): a job that is refused at every run (for
  example at a fallback on a stored login,
  [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010))
  now fails at every due time and can send a failure notice each time its notice limits
  allow. A manual run ("Run now") evaluates the job's trigger like a scheduled run. A one-shot job keeps its next retry when it is paused and resumed
  or when a manual run is interrupted (#209426, #209215, #209234). Read in source.
- **More scheduled runs at once.** Automation shared eight run slots on every host. Now the
  slots come from the agent concurrency limit, minus the conversation turns in progress and
  never fewer than eight; OpenClaw halves them for a while when a provider rate-limits or
  the gateway is critically short of memory (openclaw/openclaw#197395). With many jobs due
  at the same minute more of them can run in parallel than before. Read in source.
- **Two features are on unless the configuration says `false`.** The add-on does not
  change either; the precheck names each one your configuration does not set (`1/8 info:
  OpenClaw 2026.12.3 turns on what this config does not set: …`).
  - `agents.defaults.promptCacheKeepWarm` (a new key). For an idle chat whose last prompt
    had at least 50,000 tokens, the gateway sends a read-only "prewarm" request to the model
    provider shortly before the provider's prompt cache would expire, so that your next
    message reads the cache instead of paying for the whole prompt again. It stops when you
    write, after an error, after 12 hours, and after at most 24 requests (fewer when the
    model's prices say they would cost more than half of one cache rewrite; 3 for a model
    without prices). Scheduled runs, subagents and ACP sessions get none. Each request
    counts as model usage with the provider. To turn it off: `openclaw config set
    agents.defaults.promptCacheKeepWarm false`, after the update (2026.11.13 does not know
    the key, and an unknown key makes its configuration invalid).
  - `gateway.controlUi.experimental.templates` (opt-in up to 2026.11.13). The Control UI can
    find agent Templates on ClawHub and add them as agents; adding still asks for the usual
    approvals, and a Template brings third-party content. To turn it off: `openclaw config
    set gateway.controlUi.experimental.templates false`. Agents that exist keep running.
- **A "lean" worker layout on hosts below 8 GiB.** `gateway.resources.profile` is new and
  `auto` by default: with less than 8 GiB of memory (the container's limit, else the
  host's) the gateway runs the first worker of each core kind inside one shared worker and
  delays some work after the start; from 8 GiB it keeps the layout of earlier versions.
  This lowers memory use, and it is no memory limit. `standard` or `lean` sets it
  explicitly (restart the add-on). It is separate from the add-on's own
  [resource profiles](#8a-resource-profiles). Read in source.
- **What 2026.12.3 adds to 2026.12.2.** This version was first prepared with 2026.12.2;
  2026.12.3 keeps its schemas, defaults and the commands the add-on uses. Changes you may
  notice: leftovers of an interrupted `openclaw plugins install` (`.openclaw-install-*`
  folders) no longer load (openclaw/openclaw#211376); attachments from senders, local PDFs
  and imported history are no longer wrapped as external untrusted content, web downloads
  still are (#211624); read-only Control UI users see a reduced settings view (#211822);
  Telegram interactions run with the permissions of the sender who triggered them
  (#211783); script automations' background `exec` returns again (#210836); memory search
  returns indexed results while indexing catches up (#211775); `openclaw reset` needs
  `--allow-partial` for a partial reset (#210992). Read in source and OpenClaw's changelog.
- **Two more wrapper rules.** `openclaw setup --terminal-path <launcher>` is refused (exit
  code 2): it would add a directory with another `openclaw` launcher to the PATH of new
  shells, in front of the add-on's wrapper. `openclaw doctor --client-credentials` writes
  credentials, so it counts as a writing doctor and is refused like `--fix`. Both pass with
  `OC_ADDON_UNSAFE=1` (support-guided recovery only).
- **Security-relevant changes in OpenClaw** (read in source; SECURITY.md has the details):
  - *Claude CLI tools.* When an agent runs on the Claude CLI backend (the image ships the
    Claude Code CLI), OpenClaw no longer applies its exec policy or asks for an exec
    approval for the CLI's own tools, such as WebSearch, Agent, Workflow and Read, or for
    third-party MCP tools the CLI calls (openclaw/openclaw#202962). An OpenClaw exec
    `deny` or `ask: always` no longer refuses or prompts for them; a plugin's
    `before_tool_call` hook still can. The CLI's own Bash stays refused while OpenClaw owns
    exec, and OpenClaw's own tools (`exec`, `mcp__openclaw__*`) keep their approvals.
  - *Plugin installs from a chat.* Through the `openclaw` tool an agent can now ask for a
    plugin from npm or a remote `git:` source, not only from ClawHub; such a source always
    needs an explicit approval in the requesting chat
    ([Delegated changes](#delegated-changes-openclaw-2026114-ghsa-pw3x-g8v8-fvj2)).
  - *Read requests.* The gateway checks a requester's authority for a read request once,
    when it admits the request; a read that has started finishes with the authority it
    had, and a revoked profile is refused from its next request
    (openclaw/openclaw#209468, #206792).
  - *A new plugin hook.* `before_model_request` lets a plugin rewrite or withhold the final
    request to the model provider. It is off for every plugin unless
    `plugins.entries.<id>.hooks.allowModelRequest` is `true`.
- **Dependencies.** Against 2026.11.13 the package changes three exact dependencies
  (`@openclaw/ai`, `@openclaw/fs-safe` 0.27.1 → 0.28.2, `undici` 8.12.3 → 8.12.4) and drops
  `tar`; the Node requirement is unchanged. Against 2026.12.2 only `@openclaw/ai` changes
  (2026.12.2 → 2026.12.3). The official plugins of 2026.12.3 declare the plugin API of
  2026.12.3 (`compat.pluginApi: >=2026.12.3`), so they are not for an older OpenClaw.
- **Unchanged and still patched by the add-on.** The memory search half-life and the two
  Telegram hotfixes (none of them is fixed in 2026.12.3).
- **Doctor's config repair after the Codex plugin update is fixed in OpenClaw.** 2026.12.3
  contains openclaw/openclaw#211459, which fixes openclaw/openclaw#205695 with the same
  change as the add-on's patch, so the add-on no longer patches it
  ([Doctor's config repair after the Codex plugin update](#doctors-config-repair-after-the-codex-plugin-update-openclaw-20261110-to-2026122)).
  With 2026.12.2 and the add-on's patch the first doctor pass could still log `… inference
  account was not migrated: Plugin acpx Doctor source must be prepared before loading` for
  jobs on a stored login, as described above; the second pass recorded them. In the
  rehearsal with 2026.12.3 neither doctor pass logged a "must be prepared" line.

**Fixes compared with other versions.** Earlier versions of this text and of the
changelog (`0.5.94-full7`, `0.5.94-full8`) said that 2026.11.11 and 2026.11.13 lack
openclaw/openclaw#199299 (image descriptions over a ChatGPT OAuth login when OpenAI has no
API key). That was wrong: 2026.11.10 to 2026.11.13 contain the fix (release-branch commit
3705d1437b0; the source files of the fix are identical in those tags), and so does
2026.12.3. Only 2026.11.4 (`0.5.94-full6`) lacks it.

2026.11.13 had what 2026.11.4 had and the never-shipped 2026.11.8 lacked: #190863, the notice
at once after a failed delivery recovery (#195400; both above) and #188833 (an agent's partial
`tools.exec` override no longer drops a stricter global one for the Claude CLI runtime).
#196539 (cron fallbacks of account-bound jobs) was new against both. The bundled 2026.12.3
keeps #190863 (the add-on's test checks the stock function) and #196539; for the Claude CLI
runtime OpenClaw's exec policy no longer covers the CLI's own tools at all ("Security-relevant
changes" above). It still carries the doctor
compatibility records whose earliest removal date is 2026-11-29 (OpenClaw's changelog,
"Upcoming deprecations"; among them the import of pre-July-2026 state, whose records are
unchanged in 2026.12.3). A later OpenClaw may drop them, so update from `0.5.94-full6` or
earlier through this version, not past it.

##### State upgrade at gateway start (OpenClaw 2026.11.10 and later)

From 2026.11.10 OpenClaw upgrades the state by itself when the gateway starts
(openclaw/openclaw#198389). How it does that changed with the 2026.12 line: 2026.11.10 to
2026.11.13 copy the state and swap the result in, and the bundled 2026.12.16 migrates the
live files (openclaw/openclaw#205165, #207448). Either way it would happen outside the gate
and its backup check, so the gate makes sure nothing is left for it; the HOLD codes are the
same for both.

**The bundled 2026.12.16: on the live files.** Every `openclaw gateway run` first runs an
upgrade step on the state directory. For a state or agent database below the bundled schema
(state 42, agent 45) it runs the schema steps in place (`Migrated <path> in place from
schema <n>.` in OpenClaw's log). It also imports legacy files, repairs the configuration
when it needs a repair, and makes two cron repairs (the scheduled tool policy, and the
inference accounts of jobs without one); before a cron repair it saves
`state/openclaw.sqlite.pre-startup-migration-<uuid>.bak`, a full plaintext copy of the
state database. It writes no work folder, no `plan.json`, no `<file>.pre-<version>` and no
`logs/state-upgrade-*.log`. The migration is one-way and has no backup check of its own.
A step that fails ends the start with exit code 78; the steps made before it stay:

- `State migration to <build> stopped: …. Free disk space, keep the recovery files in <state
  dir>, and start the Gateway again.` (disk full or an I/O error),
- `The config is invalid (…). Run openclaw config validate before retrying the update.`,
- `Changed config is a single-file mount and cannot be safely restored. Run openclaw doctor
  --fix before retrying the update. Nothing live was changed.`

That start migrates every agent database it finds, also a store OpenClaw holds back for a
pending deletion or for its reconstruction; it leaves out only the store of a completed
deletion that keeps its files. A `.upgrade-*` folder with a readable swap plan that
2026.11.10 to 2026.11.13 left is still applied first (`Finished an interrupted state upgrade
to <version>.`); OpenClaw then writes `/config/.openclaw/.upgraded-<version>.json`, the
applied plan without file contents. A plan it cannot read is skipped and the folder stays
(2026.11.12 and 2026.11.13 refused to start on it), and OpenClaw 2026.12.3 never removes a
folder without a plan: only the add-on does (below). This paragraph is read from OpenClaw's
source (`src/state/state-upgrade*.ts`); in the rehearsals no gateway start after a clean
gate run saved such a copy or left a `.pre-*` file.

**OpenClaw 2026.11.10 to 2026.11.13: copy and swap.** Before `openclaw gateway run` opens
anything, these versions check whether
the state database or an agent database they find is below the bundled schema (state 40,
agent 42). If so, they copy the whole state into
`/config/.openclaw/.upgrade-<version>-<pid>-<ms>/`, run their own doctor on that copy
(directly, not through the add-on's wrapper; killed after 30 minutes) and rename the result
over the live files through a swap plan (`plan.json`). If that doctor fails, they rebuild the
databases with a generic copy instead and still start. Before the swap plan is written,
each other file that changes is staged beside the live one, for example
`.openclaw.json.upgrade-<version>-<pid>-<ms>` (the migrated config); OpenClaw removes that
copy only when the upgrade fails with an error, so a crash before the plan leaves it. A
`.upgrade-*` folder with a swap plan that an earlier start left is applied first, before
the start reads the configuration, and then deleted; a plan the start cannot read makes it
refuse to start (`Cannot read interrupted state upgrade plan …; retained for recovery.
Gateway startup refused.`). A folder without a plan is left alone by OpenClaw from
2026.11.12 on (2026.11.10 and 2026.11.11 deleted it at the next start), so only the add-on
removes it (below). Every
file it replaced stays as `<file>.pre-<version>` (a hard link of the replaced file), and the
copy's doctor log as `logs/state-upgrade-<version>.log`. These are plaintext copies made
outside the gate: `state/openclaw.sqlite.pre-<version>` holds the auth profiles (keys and
OAuth tokens), `openclaw.json.pre-<version>` and the staged config copy the gateway token,
and a `.upgrade-*` folder is a full copy of the state. None of them is the rollback point;
the encrypted Home Assistant backup is.

**What the gate does about it.** The gate's doctor migrates in place (`openclaw doctor
--fix`, as before), with the backup check before it, so after a clean gate run nothing is
left for the gateway start, which then only opens the databases. The gate makes sure of
that (rules: no plaintext copies outside the encrypted Home Assistant backup, and no
one-way change without a checked backup):

- **Precheck.** A `.upgrade-*` folder without `plan.json` is an unfinished copy beside an
  untouched live state: a gate run deletes it, with the staged copies of the same attempt
  (`1/8 deleted .upgrade-… in /config/.openclaw: an unfinished state-upgrade copy …`, then
  `1/8 deleted .openclaw.json.upgrade-… in /config/.openclaw: the staged copy of the same
  attempt …`), whatever `gate_cleanup_hours` says: the gate cannot pass while it exists, and
  with 2026.12.3 nothing else would remove it. `oc-upgrade gate --dry-run` and
  `oc-upgrade check` only name it, and nothing is deleted while an OpenClaw process runs. If the delete fails,
  the gate holds with `startup-upgrade-leftover`. A folder with `plan.json` is an interrupted
  swap: some live files may already be replaced, and the next start applies the plan before
  anything else. The gate holds with `startup-upgrade-unfinished` before its doctor would run
  on such a state.
- **Postconditions.** After doctor the gate checks what the first start would upgrade, and
  holds with the hard code `pc-startup-upgrade` if anything is left: an orphan agent
  database doctor left below the target, a store whose deletion history doctor could not
  read ("deletion journal unavailable", "deletion history needs repair"), or any `.upgrade-*`
  entry. Stores that OpenClaw's deletion journal or its reconstruction holds stay an `info`
  line: the gate's doctor does not migrate them, so a HOLD for them could not be resolved.
  From 2026.12.3 the line says what the start does with them (`7/8 info: held agent
  database(s) … the gateway start of OpenClaw 2026.12.16 migrates such a store itself, on the
  live file, unless its deletion is complete (then it leaves it alone)`); with 2026.11.10 to
  2026.11.13 it ends `… the gateway does not open them, and its start does not upgrade
  them`. Otherwise the postconditions line says `no gateway-start upgrade pending`.
- **Every add-on start without a gate run.** Before OpenClaw starts, the plan checks for a
  database below its target, for example after an agent folder was restored from an older
  backup, and for a `.upgrade-*` folder with `plan.json`. It then holds with
  `startup-upgrade-pending` (`startup-upgrade-unfinished` for a `plan.json`) instead of
  starting OpenClaw, at every add-on start until the cause is gone (`oc-upgrade gate
  --dry-run` says `would HOLD …`). From 2026.12.3 the reason reads `the gateway start of
  OpenClaw 2026.12.16 would migrate the state itself, on the live files (one-way, outside the
  gate and its backup check; a .upgrade-* folder with a swap plan is applied first): …`, and
  a database below a symlinked directory counts too (that start renames nothing). A folder
  without a plan does not hold. A gateway restart after a crash within a running add-on is
  not checked again: if a database fell below its target while the add-on ran, that restart
  upgrades it (2026.12.3 to 2026.12.16: on the live file; 2026.11.10 to 2026.11.13: by copy and swap, with
  the leftovers described next).
- **After a failed start** (exit 78 or a crash loop) the HOLD text names what is pending and
  points at the gateway's own lines in the add-on log: from 2026.12.3 the three lines above;
  with 2026.11.10 to 2026.11.13 `State upgrade to <version> stopped: …` (disk full or an I/O
  error; nothing was changed), `State upgrade to <version> not applied: …` (the upgraded
  configuration is invalid; nothing was changed) and `State upgrade chain failed at …`.
- **Leftovers of a copy-and-swap start (2026.11.10 to 2026.11.13).** If such a start ran
  anyway (for example on a state restored outside the
  add-on), `oc-upgrade status` lists what it left: a `WARN` for each `.upgrade-*` folder
  with `plan.json`, then one line for the rest (`OpenClaw state-upgrade leftovers (a gateway
  start upgraded the state by copy and swap): N item(s), …`: `.upgrade-*` folders without a
  plan, `<file>.pre-<version>` files, `logs/state-upgrade-*.log` and the staged copies
  `.<file>.upgrade-*` in `/config/.openclaw`; staged copies beside `$include` files elsewhere
  are not looked for). The add-on deletes them `gate_cleanup_hours` after the newest of them
  was made (for a `<file>.pre-<version>`, a hard link with the old file's time, the time of
  the swap), and only after a healthy gateway start: a gateway that has been up 2 minutes, with no database below its target
  and no swap plan left. Until then `oc-upgrade cleanup` says `kept until the gateway has run
  2 min on the upgraded state, then due … h after the newest of them`. A `.upgrade-*` folder
  with `plan.json`, or one of a start that is still running, is never deleted, and neither
  are the staged copies with its suffix (the swap still needs them). Files below
  `node_modules`, in workspaces inside the state directory and in the folders the start never
  copies (`knowledge`, `browser`, `backups`, `cache`, `locks`, `tmp`) are not listed. With
  `gate_cleanup_hours: 0` they are only listed: delete them yourself (a `.upgrade-*` folder
  without a plan still goes at the next gate run, see Precheck). With an OpenClaw before
  2026.11.10 the add-on only lists them. The bundled 2026.12.16 lists and deletes them the
  same way when an earlier version left them; the `.upgraded-<version>.json` it writes after
  applying an old plan and the `*.pre-startup-migration-*.bak` of its cron repairs are not
  part of this list (the first holds no file contents; the second is listed with doctor's
  SQLite copies and is yours to delete).

What to do on these HOLDs:

- `startup-upgrade-unfinished`: do not delete the folder. Let OpenClaw finish the swap: in
  the add-on terminal run `OC_ADDON_UNSAFE=1 openclaw gateway run`, wait for `Finished an
  interrupted state upgrade to …`, stop it with Ctrl+C, then `oc-upgrade retry` and restart
  the add-on (not rehearsed yet). Or restore the encrypted Home Assistant backup, also when
  that line never comes: 2026.12.3 skips a plan it cannot read and leaves the folder.
- `startup-upgrade-leftover`: delete the listed folder by hand, then `oc-upgrade retry` and
  restart.
- `startup-upgrade-pending` and `pc-startup-upgrade`: move an agent folder you no longer use
  (neither configured nor registered) out of `/config/.openclaw/agents` (it is in your
  encrypted backup). Otherwise (for `pc-startup-upgrade` also a leftover `.upgrade-*` folder
  without a plan) run `oc-upgrade retry --doctor`, so that the gate's doctor migrates in place; for a store
  doctor held, first fix what doctor reported for it (`oc-upgrade log`). Then restart.

##### Default cron partition

OpenClaw keys its cron jobs, run history and receipts by their store ("partition", the
`jobs.json` path the job was created for). From 2026.11.5 (state schema 34; the same in
2026.12.3) the default store is a recorded identity (`cron.defaultStoreKey` in the state
database). The schema migration records it itself when the cron rows belong to the default
store `/config/.openclaw/cron/jobs.json` (or there are none), or when they all belong to one
other store; a `cron.store` that names another file needs no record. Otherwise OpenClaw
cannot tell which store to run: its doctor stops ("Doctor blocked"; its finding:
`Doctor could not complete State integrity: Default cron partition selection is unresolved;
cron is paused`) until a doctor run in a terminal selects the default ("Select the default
cron partition"). With heartbeat settings in `openclaw.json` it also leaves the heartbeat
migration for later and keeps those settings, which 2026.12.3 rejects (`Unrecognized key:
"heartbeat"`): do not remove them by hand, selecting the store lets doctor finish that
migration too. The gate's non-interactive doctor never selects one, so a retry alone does
not help.

- **Precheck:** a forecast from the state database (read-only): `WARN [gate] 1/8 the cron
  rows belong to N store(s) and none is the default /config/.openclaw/cron/jobs.json
  (partitions: <store> (<rows> row(s)); …): OpenClaw cannot tell which store to run, and its
  doctor stops (… HOLD doctor-cron-partition) … Only the jobs of the selected store run
  afterwards. The migration starts; the gate then holds with doctor-cron-partition …`.
  Nothing is printed when the record will be made.
- **Doctor pass:** the stop holds with the hard code `doctor-cron-partition`.
- **Postconditions:** should a doctor finish without the record (cron paused), the gate
  holds with the acceptable code `pc-cron-partition`.
- **What to do:** in the add-on terminal `OC_ADDON_UNSAFE=1 openclaw doctor --fix`. At
  "Select the default cron partition" the cursor starts on "Leave cron paused and decide
  later" (Enter alone keeps cron paused): press the down arrow to the store your jobs run
  from, then Enter. Doctor prints `Selected default cron partition <store>` and first saves
  a plaintext copy of the state database (from 2026.11.11
  `openclaw.sqlite.pre-startup-migration-<uuid>.bak`, earlier
  `openclaw.sqlite.doctor-cron-<ms>-<uuid>.bak`), which `oc-upgrade status` lists (delete it
  by hand once cron runs). Then `oc-upgrade retry` and restart. Only the jobs of the selected
  store run afterwards; those of the other stores stay in the database but no longer run
  (rehearsal: 5 jobs of a second store stopped). For `pc-cron-partition` you can instead
  `oc-upgrade retry --accept pc-cron-partition`: the gateway starts and cron stays paused
  until you select one.

##### HOLD codes added for OpenClaw 2026.11.5 to 2026.12.3

These codes apply from the OpenClaw version named, so all of them with the bundled
2026.12.16. 2026.12.3 to 2026.12.16 add no code of their own (`doctor-plugin-source-unprepared`
only up to 2026.12.2: 2026.12.3 fixes its cause). From 2026.12.3 the reasons of the
`startup-upgrade-*` codes and of `pc-startup-upgrade` speak of a migration on the live
files instead of a copy and swap.

| Code | Class | Cause | What to do |
|---|---|---|---|
| `doctor-plugin-source-unprepared` | hard | OpenClaw 2026.11.10 to 2026.12.2: doctor stopped in its config repair after the Codex plugin update ("Plugin codex Doctor source must be prepared before loading"; [Doctor's config repair after the Codex plugin update](#doctors-config-repair-after-the-codex-plugin-update-openclaw-20261110-to-2026122)). Fixed upstream from 2026.12.3 (openclaw/openclaw#211459); for 2026.11.10 to 2026.11.13 the add-on's patch prevents it. | `oc-upgrade retry` and restart; if it comes back, update the add-on to a build with the patch, or restore the encrypted backup. |
| `doctor-cron-partition` | hard | OpenClaw 2026.11.5+: doctor stopped because no default cron partition can be proven ("Default cron partition selection is unresolved"; [above](#default-cron-partition)). | Select the store in a terminal doctor as described above, then `oc-upgrade retry` and restart. |
| `pc-cron-partition` | acceptable | OpenClaw 2026.11.5+: after the migration no default cron partition is recorded and none follows from the rows: cron is paused ([above](#default-cron-partition)). | See above. |
| `doctor-config-unparsed` | hard | OpenClaw 2026.11.5+: doctor exited with code 2 because it could not parse `openclaw.json` ("config could not be parsed"). | Fix the file (`openclaw config validate` shows where), then `oc-upgrade retry` and restart. |
| `doctor-database-unresolved` | hard | OpenClaw 2026.11.5+: doctor exited with code 2 because it could not resolve its database target ("database target could not be resolved"). | Check the database settings in `openclaw.json` (and their credentials) and that `/config/.openclaw/state` is readable, then `oc-upgrade retry` and restart. |
| `startup-upgrade-unfinished` | hard | OpenClaw 2026.11.10+: a `.upgrade-*` folder with its swap plan (`plan.json`) in `/config/.openclaw`, in the precheck or at a start without a gate run: an interrupted state upgrade of a gateway start; some live files may already be replaced ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)). | Do not delete it; let OpenClaw finish the swap as described there, or restore the encrypted backup. |
| `startup-upgrade-leftover` | hard | OpenClaw 2026.11.10+: the precheck could not delete a `.upgrade-*` folder without a swap plan (an unfinished plaintext copy of the state; the live files are untouched). | Delete the listed folder by hand, then `oc-upgrade retry` and restart. |
| `startup-upgrade-pending` | hard | OpenClaw 2026.11.10+, at a start without a gate run: the gateway start would upgrade the state itself, outside the gate (2026.11.10 to 2026.11.13: by copy and swap; 2026.12.3: one-way on the live files, without the backup check); the reason lists the databases below their schema and the `.upgrade-*` folders (one without a swap plan alone does not hold). Decided again at every add-on start. | Move an agent folder you no longer use out of `/config/.openclaw/agents`, otherwise `oc-upgrade retry --doctor`; then restart. |
| `pc-startup-upgrade` | hard | OpenClaw 2026.11.10+, after doctor: the first gateway start would still upgrade the state itself (an orphan store doctor left below the target, a store whose deletion history doctor could not read, a `.upgrade-*` entry). | As for `startup-upgrade-pending`; for a store doctor held, fix what doctor reported for it (`oc-upgrade log`), then `oc-upgrade retry --doctor`. |

Other exit-2 runs keep `doctor-invocation`. `doctor-incomplete` (retry resumes) now also
covers "Doctor startup timed out after 60000ms", and `doctor-backup-unverifiable` also
"Doctor could not verify its admitted original recovery copy". A warning "Pre-repair
recovery copy was unavailable" is no HOLD: the end of the run names it (`doctor could not
save its pre-repair recovery copy (…); the encrypted Home Assistant backup stays the
rollback point`). A plugin install index doctor left unchanged ("uses a retired JSON format
and was left unchanged") counts as `doctor-retired-format`. The doctor of 2026.11.10 and later stops itself
with SIGTERM when something keeps it running 10 s after it finished ("command settled but
the process is still alive after 10000ms; …; terminating"), whatever exit code it meant (its
settled-exit watchdog; no setting turns it off). The gate then takes the exit code from
doctor's closing line (`Doctor complete.` is 0, "Doctor blocked; required repairs remain
incomplete." 1, the texts of exit 2 give 2) and goes on as for that code; the pass line says
so (`4/8 doctor pass 1: doctor finished, but a handle kept it running, so it stopped itself
with SIGTERM 10 s later (rc -15, OpenClaw's settled-exit watchdog); its outro says exit 0`),
and `oc-upgrade status` too (`doctor pass 1: rc -15 (stopped by its settled-exit watchdog;
outro: exit 0) …`). Without such a line the pass holds with `doctor-crashed`.

**What else the gate does differently with 2026.11.5 and later.**

- `doctor-not-idempotent` and the third doctor pass ignore doctor's own time stamp
  `wizard.lastRunAt`, which doctor writes on every config change (also 2026.11.4); the HOLD
  names the paths the third pass changed. The run directory keeps `config.post-pass2.json`
  from before the third pass and `config.post-pass3.json` after it (deleted with the run
  like the other `config.*.json`).
- Doctor logs its captures (`/config/.openclaw.update-captures/doctor-<uuid>/`) only at
  debug level now. The gate records the capture directories that appear during its doctor
  passes and deletes them with the run
  ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)).
- Retired pre-July-2026 files that doctor imports itself are left to it
  ([Pre-July-2026 leftovers](#upgrading-to-openclaw-202610-0594-full1--the-migration-gate)).
- The device identity has moved to `/config/.openclaw/client/credentials.sqlite` (with
  device keys and tokens); the gate's check for a leftover `identity/device.json` reads it
  there.
- Names of known provider variables that doctor does not copy as a literal key (cron
  report): also `BIFROST_VIRTUAL_KEY`, `OMLX_API_KEY` and `REQUESTY_API_KEY`, and the marker
  `omlx-local` (provider plugins new in the 2026.11.5 line), and `RERANK_API_KEY` (2026.11.10).

**What else the gate does differently with 2026.11.11 and later.**

- Doctor's pre-repair cron backup of the state database is a pre-migration copy now,
  `state/openclaw.sqlite.pre-startup-migration-<uuid>.bak`, still logged as `Saved pre-repair
  cron backup: …` (the `.doctor-cron-` name stays for PostgreSQL). Doctor's new cold-chat
  navigation step saves `openclaw-cold-navigation-recovery-<6 characters>/database.sqlite`
  beside an agent database with cold archives before its first write, in every doctor run that
  still finds archives without navigation (each run stops after 10 minutes of that work and
  the next one resumes, so two passes can save two such copies). The gate counts both in
  the pass line and deletes them with the run
  ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)).
- The end of the run names chats in cold archives whose navigation doctor added (`info:
  doctor: doctor added the navigation of N cold-archived chat(s) in …; M more follow at its next run
  (oc-upgrade retry --doctor); until then they open through the cold restore as before`):
  doctor works on it 10 minutes per run at most.
- A `doctor-blocked` reason does not quote doctor's cron inference-account findings (check
  `core/doctor/cron-inference-accounts`): they name auth profile ids, which can be e-mail
  addresses. It counts them (`N cron inference-account finding(s), only in oc-upgrade log`).
- The `orphan-agent-db` reason says that the gateway opens such a store read-only at each
  start, and that one still below the target makes every start copy the state, so the gate
  holds then (`pc-startup-upgrade`). From 2026.12.3 it says that the start migrates such a
  store itself.

**What else the gate does differently with the 2026.12 line (2026.12.3 to 2026.12.16).**

- The check for what a gateway start would upgrade follows the rules of the in-place
  migration ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)),
  and the reasons, the advice and the end-of-run lines for orphan and held stores say so.
- Two new precheck lines, neither a HOLD: a `WARN` for agents without a primary model
  (`WARN [gate] 1/8 model selection: N agent(s) have no primary model configured (…), and
  OpenClaw 2026.12.16 no longer runs a model of its own choice for them …`) and an `info` line
  for the two features that are on unless the configuration says `false` (`1/8 info:
  OpenClaw 2026.12.16 turns on what this config does not set: … To turn one off after the
  update: openclaw config set <key> false`). Both are described under "From 2026.11.13 to
  2026.12.3" in [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1).
- The end of the run repeats three doctor lines of 2026.12.3: `WARN … doctor paused
  automation <id>: its recorded human creator has no profile id …`, `info: … doctor saved
  the creator's profile as the owner of N automation(s) …` and `WARN … doctor wrote <model>
  into agents.defaults.model.primary: no model was configured there …`.
- The gate starts doctor and every `openclaw` check with
  `OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1` and without `OPENCLAW_LAUNCHER_IPC`, so they
  always run the image's OpenClaw (["`openclaw update` is disabled"](#openclaw-update-is-disabled)).
- Doctor of 2026.12.3 saves full copies of the agent databases it migrates instead of
  table-scoped ones (`Using full migration backups: Table-scoped migration backup is
  unsupported: session_pending_inputs uses shared sqlite_sequence metadata`, seen in the
  rehearsals); the gate counts and deletes them like the others
  ([Automatic deletion](#automatic-deletion-gate_cleanup_hours)). Until then they take the
  space of each migrated agent database once more.

#### Known limits with OpenClaw 2026.10.10 to 2026.12.3

These apply from `0.5.94-full5`; `0.5.94-full6` bundled OpenClaw 2026.11.4 (a maintenance
release of the 2026.11.3 line, built on 2026.11.1 and 2026.10.10), `0.5.94-full7` and
`0.5.94-full8` bundled 2026.11.11 and 2026.11.13 (of the 2026.11.10 line, a release line of
its own), `0.5.99-full1` bundled 2026.12.3 (of the 2026.12 line; the changes of both
lines are in [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1)), `0.5.99-full2` bundled
2026.12.4 ([OpenClaw 2026.12.4](#openclaw-2026124-0599-full2)), `0.5.99-full3` bundled
2026.12.5 ([OpenClaw 2026.12.5](#openclaw-2026125-0599-full3)), `0.5.99-full4` bundled
2026.12.10 ([OpenClaw 2026.12.10](#openclaw-20261210-0599-full4)), `0.5.99-full5` bundled 2026.12.14
([OpenClaw 2026.12.14](#openclaw-20261214-0599-full5)), `0.5.99-full6` bundled 2026.12.16
([OpenClaw 2026.12.16](#openclaw-20261216-0599-full6)), `0.5.99-full7` bundled 2026.12.17
([OpenClaw 2026.12.17](#openclaw-20261217-0599-full7)), `0.5.99-full8` bundled 2026.12.18
([OpenClaw 2026.12.18](#openclaw-20261218-0599-full8)), `0.5.99-full9` bundled 2026.12.19
([OpenClaw 2026.12.19](#openclaw-20261219-0599-full9)), `0.5.99-full10` bundled 2026.12.21
([OpenClaw 2026.12.21](#openclaw-20261221-0599-full10)), `0.5.99-full11` bundled 2026.12.22
([OpenClaw 2026.12.22](#openclaw-20261222-0599-full11)), `0.5.99-full12` bundled 2026.12.24
([OpenClaw 2026.12.24](#openclaw-20261224-0599-full12)), `0.5.99-full13` bundled 2026.12.25
([OpenClaw 2026.12.25](#openclaw-20261225-0599-full13)), and `0.5.99-full14` bundles 2026.12.27
([OpenClaw 2026.12.27](#openclaw-20261227-0599-full14)); add-on versions with
OpenClaw 2026.10.4 were not affected. The points below were written for 2026.12.3 and
earlier; they were not checked again one by one with 2026.12.4 to 2026.12.27 unless a point says so. The add-on cannot change them.

- **"Failed to discover vLLM models: TypeError: fetch failed" (2026.12 line).** OpenClaw's
  bundled vLLM plugin is on by default and looks for models of the provider id `vllm`
  whenever a key for that id exists: the environment variable `VLLM_API_KEY`, or a stored
  login for `vllm` (for example `vllm:default` from the setup choice "vLLM"). Without a
  `models.providers.vllm` entry it asks `http://127.0.0.1:8000/v1` and logs this line when
  nothing answers there. Providers with other ids (for example `vllm-fast`) do not stop it.
  It is harmless. To stop it, remove `VLLM_API_KEY` from the add-on's environment, delete
  the `vllm:*` login, or, if no provider uses the id `vllm`, run
  `openclaw plugins disable vllm`. Unchanged in 2026.12.4 and 2026.12.5 (read in source); from
  2026.12.6 OpenClaw can also discover vLLM with configured headers (#212388).
- **"Conversation context lookup is ambiguous: multiple current destinations match"
  (2026.12 line).** After OpenClaw confirms a sent reply it also records it in the
  destination conversation's history; when two current conversations match the same chat,
  for example the old and the new session right after a daily session reset, it skips that
  record and logs this warning. The reply itself is delivered. Unchanged in 2026.12.4 and 2026.12.5.
- **Fallback when a local model server refuses the connection (2026.12 line).** When a local
  OpenAI-compatible provider (`api: openai-completions`, for example a llama.cpp or vLLM
  server under your own provider id) refuses the connection, OpenClaw retries it for about a
  minute and a half before it moves to the next model of the chain. 2026.12.6 switches at
  once (#212287), but only for the provider `ollama`; 2026.12.16 still waits for other
  providers (read in source). An agent or job whose chain has no other model fails after that
  wait.
- **No command owner configured.** A chat allowlist (`channels.<id>.allowFrom`) lets a
  sender chat with the agent but does not make the sender a command owner: owner-only tools
  (for example automations and repairs) are refused in chats, and what a chat turn writes to
  memory counts as a non-owner write. OpenClaw's doctor only notes it ("No channel command
  owner is configured"), in 2026.11.13 as in 2026.12.16. From `0.5.99-full4` the gate repeats
  it as a `WARN` after the migration and names the command when exactly one chat sender is
  allowed: `openclaw config set commands.ownerAllowFrom '["telegram:<id>"]'`. It never sets
  it itself.
- **Control UI browsers.** The Control UI of OpenClaw 2026.10.10 to 2026.12.3 needs Safari 26.2 or
  later (macOS, iOS or iPadOS 26.2+), or a Chrome or Firefox released within the last six
  months (Chrome 147+, Firefox 150+ as of October 2026). Web views inside apps need the
  same engine, for example when the Home Assistant Companion app shows the Control UI:
  Android System WebView 147+, iOS/iPadOS 26.2+. An older browser shows an update screen
  instead of the dashboard. Before the update, check the browsers and devices you open the
  Control UI with. The add-on page and the terminal (Ingress) are the add-on's own pages
  and are not affected. Touch scrolling of dashboard panels is fixed from 2026.11.13
  (openclaw/openclaw#196797; 2026.11.4 and 2026.11.11 lacked it).
- **Large sessions (openclaw/openclaw#191847).** An open OpenClaw issue reports that the
  512 MB SQLite worker of 2026.10.10 runs out of memory on large Telegram direct-chat
  sessions (not verified by the add-on); 2026.11.1, 2026.11.3, 2026.11.4, 2026.11.13 and
  2026.12.3 have the same worker limits, and none of the session memory fixes in these
  versions refers to this issue. On a host or container with less than 8 GiB of memory
  2026.12.3 runs its core workers inside one shared worker (its "lean" resource profile,
  see [OpenClaw 2026.12.3](#openclaw-2026123-0599-full1)); that is no memory cap either. With
  these versions, the precheck shows your
  exposure before anything is changed (information only, no HOLD): `[gate] 1/8 info:
  largest agent database … (… with WAL); biggest session: N transcript events (agent …,
  <channel>, <chat type>)`; no session ids are shown.
- **Cron fallbacks (up to OpenClaw 2026.12.8).** From 2026.12.9, so with the bundled
  2026.12.16, none of this applies: a job without a recorded account chooses its account like
  a chat turn and its fallbacks go on
  ([OpenClaw 2026.12.10](#openclaw-20261210-0599-full4)). OpenClaw 2026.10.10 to 2026.12.8 refuse a cron job from before
  2026.10.10, or stop it at the first fallback, as soon as a model would use a stored
  login or AWS SDK credentials (openclaw/openclaw#192195). OpenClaw's own migration
  (from 2026.11.2 to 2026.12.8,
  openclaw/openclaw#172792) records only the account of a job's own model: a job that
  only stops at a fallback stays so. A job it binds had its fallbacks to other providers
  refused before 2026.11.10; from 2026.11.10 they run on live credentials
  (openclaw/openclaw#196539; there is no account per fallback), so binding no longer
  costs them. A literal key in
  `models.providers.<provider>.apiKey` (also a placeholder such as `EMPTY`) becomes a
  stored login during the migration: the gate sets `models.providers.<provider>.auth`
  to `"api-key"` itself where it can; act only on a remaining
  `WARN [gate] provider <provider>: …` line (`auth: "api-key"` or an env SecretRef). For
  AWS SDK credentials (`auth: "aws-sdk"`)
  this stays so with OpenClaw's own migration too: no account can be recorded for them.
  An `openai/…` model on the Codex runtime (the Codex plugin installed and enabled) is
  not refused at once: Codex first signs in with the stored login and looks up the
  account and its models (for a ChatGPT login at chatgpt.com), even for a job that
  OpenClaw then refuses (unless an earlier lookup already loaded them); without network
  that lookup fails and OpenClaw goes on to the next fallback. The gate marks such
  models; it cannot tell whether the lookup will work.
  Apart from its `auth: "api-key"` fixup the gate only reports the affected jobs; see
  [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010).
- **Cron warning at gateway start (OpenClaw 2026.11.2 to 2026.12.8; gone from 2026.12.9, so
  not with the bundled 2026.12.16).** The gateway
  writes `cron: automation has no recorded inference account; run openclaw doctor --fix
  before its next scheduled run …` to OpenClaw's own log (`openclaw logs`, the Control
  UI's Logs page; not the add-on log) for unbound agent-turn cron jobs, at every start and
  after each `cron.*` change. With 2026.11.10 to 2026.12.8 only for jobs whose own model is
  on a stored login, or on a key variable that is missing for the gateway; with 2026.11.4
  also for jobs on a configured key or a key from the environment, which doctor leaves
  unbound on purpose and which run fine. For those it is expected and harmless; `openclaw
  doctor --fix` is refused in the add-on, and `oc-upgrade retry --doctor` would not clear
  it either (see
  [Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)).
- **OpenClaw's release checks.** For 2026.11.10-beta.2 OpenClaw waived some live tests,
  among them the xAI and Z.AI lanes and a Control UI check, and the stable 2026.11.10
  accepted a memory and CPU performance gap (its release validation waivers). 2026.11.11 to
  2026.11.13 are maintenance releases on top of it; the release validation of 2026.12.1 to
  2026.12.3 was not read for this text. Among the fixes of 2026.11.11: how a cron run finishes when it
  spawned subagents (openclaw/openclaw#204621), internal turns (subagent results,
  `sessions_send`, restart continuations) that ran on the agent's default model instead of
  the chosen one (#204896), and the compaction of very large sessions, which 2026.11.10
  refused (#205783).
- **No forecast on the current image.** `oc-upgrade check` of the add-on version you
  update from does not know these checks. They run in the precheck of the new image,
  before anything is written: a precheck HOLD leaves the state unchanged, `WARN` lines
  (cron jobs, Skill Workshop proposals, memory search credentials, agents without a primary
  model) do not stop the migration.
- **OpenClaw's own plugin maintenance after every gateway start (OpenClaw 2026.12.3).**
  About a minute after it is ready, the gateway starts `openclaw update plugins` as a child
  process of its own; no setting turns it off, and the add-on does not block it
  ([OpenClaw 2026.12.3](#openclaw-2026123-0599-full1), "Plugin maintenance by the gateway").

#### Memory search credentials and output caps (OpenClaw 2026.11.3)

Two changes of OpenClaw 2026.11.3 can change how your agents work after the update; the
bundled 2026.12.16 keeps both. The gate checks your `openclaw.json` for both in the precheck (read-only, never a HOLD, also
in `oc-upgrade gate --dry-run`); it changes nothing.

**Memory search credentials per agent (openclaw/openclaw#184966).** Before 2026.11.3
(2026.10.4 included) an agent's own memory search settings took each of
`remote.baseUrl`, `remote.apiKey` and `remote.headers` from the shared memory search
settings when the agent did not set it. From 2026.11.3 an agent whose memory search
provider differs from the shared one no longer takes the shared `remote.apiKey` and
`remote.headers`, unless it sets no `remote.baseUrl` of its own and the shared
`remote.baseUrl` is set. Providers are compared as OpenClaw compares them: case and
blanks do not count, an unset provider or `auto` is `openai`, and `google` is `gemini`.
Before, such an agent could send the shared key or headers to another provider's
endpoint, which 2026.11.3 stops. The shared settings are `memory.search`, an agent's own
are `agents.entries.<id>.memory.search` (already the form of 2026.10.4); the gate also
reads the legacy keys `agents.defaults.memorySearch` and an agent's `memorySearch` (in
`agents.list` or `agents.entries`), which doctor moves there.

- **Precheck:** `WARN [gate] 1/8 memory search: OpenClaw 2026.12.16 no longer gives an
  agent whose memory search provider differs from the shared one … N agent(s) lose shared
  fields: agent <id>: remote.apiKey, remote.headers …`. Only agent ids and field names
  are printed, never a value.
- **What to do:** give each listed agent its own `remote.apiKey` (or `remote.headers`) in
  its memory search settings, or a key for its provider in `models.providers.<provider>`,
  or the same provider as the shared settings. Without a credential of its own the
  agent's memory embeddings fail. If the agent took shared headers that are no
  credential (for example a project or title header), its memory index no longer matches
  its settings and semantic search for that agent pauses until you rebuild the index:
  `openclaw memory index --force`.

**Model output caps (openclaw/openclaw#193899, not in OpenClaw's changelog).** A model
row in `models.providers.<provider>.models[]` without `maxTokens`, with no
provider-level `maxTokens` and no limit in OpenClaw's own model catalog, got an output
cap of 8192 tokens before 2026.11.3 (2026.10.4 included). From 2026.11.3 it gets
min(32768, max(8192, window/2)), where the window is the row's `contextWindow` (a
smaller `contextTokens` counts instead; without `contextWindow` OpenClaw assumes
200000): a 32k window gives 16384, a window of 64k or more, or none, gives 32768, and a
window under 8192 stays the cap. Only answers that reached the old cap get longer (long
thinking, runaway output).

- **Precheck:** `1/8 info: model output caps: OpenClaw 2026.12.16 gives a model row
  without maxTokens … : glm/<model> (no contextWindow, so 200000 is assumed; output cap
  8192 -> 32768), …`: provider/model ids, the context window and the old and new cap,
  information only.
- **What to do:** the add-on sets no value, so each model keeps as much output as
  OpenClaw allows it. For a local model server (vLLM, llama.cpp, TabbyAPI and the like),
  set `contextWindow` to the server's real context length, and `maxTokens` too if the
  server limits the output. For an OpenAI-compatible server on its own `baseUrl`
  OpenClaw lowers the requested output so that the estimated prompt and the output fit
  into `contextWindow`; with an assumed 200000 a server with a smaller limit can reject
  a request. The doctor of 2026.11.3 and later prints an information note for a row that
  pins `maxTokens` to 4096 or 8192 (it changes nothing); remove such a value only if your
  model really allows more output.

#### Delegated changes (OpenClaw 2026.11.4, GHSA-pw3x-g8v8-fvj2)

The security advisory GHSA-pw3x-g8v8-fvj2 affects OpenClaw 2026.9.2 up to before
2026.10.33 and 2026.11.1 up to before 2026.11.4, so also 2026.10.4 (`0.5.94-full1` …
`0.5.94-full4`) and 2026.11.3 (`0.5.94-full5`). In these versions the `openclaw` tool
applied a persistent change an agent asked for (configuration set or unset, plugin
installs, gateway restarts) without asking anyone whenever the exec defaults amounted to
full access, also for an agent whose tool policy denied it the exec tools. 2026.11.4 fixes
it (openclaw/openclaw#196984); 2026.11.13 (b8980ca9a0b), 2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14 and the bundled 2026.12.16 have the
same fix with the same rules. Without a setting of its own (below), such a change is now applied
without approval only

- in an explicit **Full Access** session: the session permission mode Full Access, which
  only an operator with admin rights can choose for a session (Control UI), together with
  exec `security` `full` and `ask` `off`; exec settings alone are no longer a grant;
- with **unrestricted Gateway execution**: the agent may call its exec tool on the gateway
  host with `security` `full` and `ask` `off`, without a sandbox, without a workspace-only
  file policy and without a plugin hook on exec. These are OpenClaw's defaults, and the
  add-on sets nothing else, so an agent with the exec tool still gets such changes
  applied: it could make them through a shell command anyway.

Otherwise, in particular for an agent whose exec tool is denied or restricted, a human
approves each change. OpenClaw checks this again at each persistent change.

2026.11.4 and 2026.11.8 have a follow-up ("preserve admitted delegation policy"; on
OpenClaw's main line from openclaw/openclaw#203901): the containment of a change (sandbox,
workspace-only file policy) is checked against the policy the run was admitted with.
2026.11.11 (`0.5.94-full7`) lacked it and compared with the configuration it read when the
tool was built. 2026.11.13 has it again (acf0aaf1ded: the delegation tool reads the policy
the host admitted the run with, as in 2026.11.4), and so do 2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14 and the bundled 2026.12.16, which
comes from OpenClaw's main line. The approval rules above are the same in
all of them, and with `tools.openclaw.autoApproveChanges: false` every delegated change
waits for a human approval (SECURITY.md, section 1).

**Plugin installs through the `openclaw` tool (OpenClaw 2026.12.3).** Up to 2026.11.13 the
tool installed only plugins from ClawHub, bundled plugins and plugins of OpenClaw's official
catalog; for anything else it pointed to `openclaw plugins install` in a trusted shell.
2026.12.2 and 2026.12.3 also accept an npm package or a remote `git:` source there, so an agent can
complete such an install from a chat (for example Telegram). A source outside ClawHub
always needs an explicit approval in the requesting chat ("Explicit approval is required
to acknowledge this non-ClawHub plugin source."), also in Full Access and with
`tools.openclaw.autoApproveChanges: true`; capabilities the plugin declares need a second,
separate approval. Local paths and archive URLs are still refused. A plugin runs inside
the gateway with its permissions: approve only a source you asked for yourself. Read in
OpenClaw's source (`system-agent/plugin-install-spec.ts`, `delegated-change-policy.ts`,
`gateway/server-methods/system-agent-approval.ts`), not rehearsed. A `tools.deny` entry
`"openclaw"` removes the tool as before.

The new setting `tools.openclaw.autoApproveChanges` (global) and
`agents.entries.<id>.tools.openclaw.autoApproveChanges` (one agent; it takes precedence
over the global one) has three states:

- **not set** (the default): automatic only in the two cases above;
- **`false`**: every change waits for a human approval, also in Full Access and for an
  agent with unrestricted exec;
- **`true`**: every permitted change is applied without approval, even for an agent whose
  exec tools are denied. Only containment still stops it: a session permission mode other
  than Full Access or a workspace-only file policy (`tools.fs.workspaceOnly`). This reopens
  the advisory's path on purpose.

A change of this setting that an agent asks the `openclaw` tool for always needs a human
approval, unless it only sets the setting to `false`. A `tools.deny` entry `"openclaw"`
removes the tool (`tools.deny`: for every agent; an agent's own list: for that agent), so a
setting in that scope has no effect.

The gate reports it (read-only; never a HOLD; only with OpenClaw 2026.11.4 and later; only
config paths are printed):

- **`true` where the tool is not denied:** the precheck, the end of the run and
  `oc-upgrade status` warn `WARN [gate] 1/8 delegated changes:
  tools.openclaw.autoApproveChanges is true, so OpenClaw 2026.12.16 applies every permitted
  change an agent asks the openclaw tool for (configuration, plugins, gateway restarts)
  without asking anyone, also for an agent whose exec tools are denied: the path
  GHSA-pw3x-g8v8-fvj2 closed (…). Only containment still stops it: … Unless you want that,
  set it to false (then every such change waits for a human approval, also in Full Access)
  or remove it (openclaw config unset <path>; then such changes are automatic only in Full
  Access sessions and for agents that may run exec on the gateway host unrestricted)`.
  Since 2026.10.4 does not know the key, this shows up only for a configuration you changed
  for the new version (a retry, or `oc-upgrade check` after an edit).
- **`true` where `tools.deny` denies the tool:** an info line instead, `delegated changes:
  … is true, but has no effect while tools.deny denies the openclaw tool …: set it to false
  or remove it before you remove the deny entry`.
- **`openclaw` still in `tools.deny`** (global, or an agent's `agents.entries.<id>.tools.deny`;
  group entries such as `group:openclaw` are not counted): the end of the run adds
  `[gate] info: delegated changes: OpenClaw 2026.12.16 contains the fix for
  GHSA-pw3x-g8v8-fvj2: for an agent whose exec tool is denied or restricted, a change it
  asks the openclaw tool for (…) now waits for a human approval. Without approval OpenClaw
  still applies such changes in a Full Access session, for an agent that may run exec on
  the gateway host unrestricted (security full, ask off, no sandbox: OpenClaw's default)
  and when tools.openclaw.autoApproveChanges is true. The "openclaw" entry in tools.deny
  still blocks that tool completely (the interim measure). It can stay; if you remove it,
  set tools.openclaw.autoApproveChanges to false (global or the agent's own) where every
  such change should wait for a human approval`.

A default configuration prints nothing, and nothing changes with OpenClaw 2026.10.4.

**Before the update (2026.10.4 or 2026.11.3).** These versions do not know
`tools.openclaw.autoApproveChanges`: setting it there makes the configuration invalid, and
the add-on holds. The interim measure there is to add `"openclaw"` to `tools.deny` (keep
the entries already there), which blocks the tool completely. After the update it can stay;
if you remove it, an agent with the exec tool gets the changes it asks for applied
automatically again (see above), unless you set `tools.openclaw.autoApproveChanges` to
`false`.

#### Automatic deletion (`gate_cleanup_hours`)

OpenClaw 2026.10 doctor leaves a copy of the databases in
`/config/.openclaw.update-captures/doctor-<uuid>/` on every pass of every gate run (the
2026.10 migration, later OpenClaw updates, `oc-upgrade retry --doctor`); it removes old
ones only during a later doctor run, and every add-on backup includes them.
`gate_cleanup_hours` (default 48 h) after a gate run has finished (`[gate] done`) the
add-on deletes the doctor captures that run created: it finds them in the run's doctor
logs and, since OpenClaw 2026.11.5 logs a capture only at debug level, also by the
`doctor-<uuid>` directories that appeared there after the run's first doctor pass (the
gate records them after each pass, before the next one and at the end of the run; one
that was there before the first pass is not the run's), and deletes only `doctor-<uuid>`
directories inside `/config/.openclaw.update-captures/`. That includes captures OpenClaw marked with an
`outcome.json`, which OpenClaw itself would keep: the rule against plaintext copies of
secrets takes precedence over OpenClaw's own retention. It also includes what OpenClaw
2026.11 keeps of a capture that failed (for example on an orphan task delivery row, before
doctor repairs it): doctor names that directory only as `Original update capture failed;
evidence retained at …` and `Database backup files retained at …/database.…`, and it holds
plaintext database copies too. A `doctor-<uuid>` directory that no gate run names or
recorded (a doctor you ran yourself while no gate run was open, or a capture from before a
run's first doctor pass) is kept; a doctor you run by hand while a gate run is held (for
example for `doctor-cron-partition`, before `oc-upgrade retry`) counts as part of that run:
its captures and SQLite copies are deleted with it; `oc-upgrade status` names it under
`Doctor captures no gate run names`: delete it yourself. The captures of a gate run that
never finished (for example a held run whose state you then deleted, so that the next
start closed it as abandoned) are kept as well, since the add-on cannot tell whether they
are still needed; `oc-upgrade status` names them under `Doctor captures of a gate run
that did not finish`: delete them yourself once you are satisfied. If the add-on held after the
run (gateway exit 78 or a crash loop), the time counts from when that hold was cleared
with `oc-upgrade retry`, since that is later.

**Doctor's SQLite copies.** Before it migrates a database, doctor saves a plaintext copy
beside it: `<database>.pre-startup-migration-<id>.bak` (a full copy), from OpenClaw
2026.10.10 for a fully declared migration instead `<id>.scoped.bak` (only the migrated
tables: not a database, and only `openclaw database restore-migration-backup` can
restore it). The update from 2026.10.4 to the 2026.10.10 line (2026.11.4) writes full
copies of every database; the pass lines of the update to 2026.12.3 count what its doctor
copies. OpenClaw keeps them; they are not the add-on's rollback point (the
encrypted Home Assistant backup is). The add-on deletes the copies a gate run's doctor
passes saved at the same time as that run's doctor captures: the copies the run
recorded per pass (`[gate] 4/8 doctor pass 1 … (1 full pre-migration SQLite copy by
doctor, …)`) and every copy of a backup group its doctor logs name (`Saved
pre-migration SQLite backup: …`), which covers the runs of earlier add-on versions too
(their copies go at the first check after this update). It deletes only regular files
with doctor's name pattern below `/config/.openclaw`, through directory handles that
never follow a link. Doctor also saves a copy beside an agent database registered outside
`/config/.openclaw` (elsewhere in `/config` or in `/share`); the add-on never deletes
there. The gate records the copies its doctor passes saved there and names them in a
`WARN` after the pass and at the end of the run (`… pre-migration SQLite copy by doctor
beside agent databases outside /config/.openclaw …: delete it yourself …`), in
`oc-upgrade status` and as `kept` in `oc-upgrade cleanup` and the cleanup log: delete
them yourself once the update is confirmed. Copies that no gate run made (for example
from the 2026.7 gateway's own startup migrations) are left alone; `oc-upgrade status`
counts all of them below `/config/.openclaw` (`Doctor pre-migration SQLite copies: …`),
and you can delete those by hand. Never copy a `.bak` or `.scoped.bak` over a database.
OpenClaw's own recovery records still name a copy after the add-on deleted it; that is
harmless (see [`openclaw update cleanup` lists doctor's SQLite copies](#openclaw-update-cleanup-lists-doctors-sqlite-copies-as-protected-or-blocked)).
The run's cleanup record (`/config/.openclaw-upgrade/gate/runs/<run>/cleanup.json`) lists
every deleted item with its size, and for these copies also the file's identity at the
moment it was deleted (device, inode, size, modification time).

**Doctor's pre-repair cron backups.** Before each cron repair it commits, doctor saves a
verified plaintext copy of the whole state database (with its device keys, tokens and
other stored secrets) beside it:
`/config/.openclaw/state/openclaw.sqlite.doctor-cron-<ms>-<uuid>.bak`, logged as `Saved
pre-repair cron backup: <path>`. From 2026.11.11 on SQLite this backup is a pre-migration
copy instead, `state/openclaw.sqlite.pre-startup-migration-<uuid>.bak`, logged the same
way (the `.doctor-cron-` name stays for PostgreSQL); the add-on handles it like doctor's
other pre-migration copies (above). OpenClaw never deletes it. Doctor writes it for its
legacy cron repairs and the dreaming cron repair (also with 2026.10.4), from 2026.10.10
also for provider renames, and from 2026.11.2 when its own cron account migration binds
at least one job
([above](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010)). The add-on
treats these copies like the pre-migration copies: the gate records the ones a doctor
pass saved after the run started (the pass line, for example `[gate] 4/8 doctor pass 1 …
(1 pre-repair cron backup of the state database by doctor, …; not the rollback point)`,
and the end of the run), and deletes them at the same time as the run's doctor captures,
together with every copy its doctor logs name (also from a pass that was stopped, and in
the runs of earlier add-on versions). `oc-upgrade status` lists all of them (`Doctor
pre-repair cron backups of the state database (openclaw.sqlite.doctor-cron-*.bak): …`);
copies no gate run made are left alone, delete those by hand. Never copy one over
`openclaw.sqlite`.

**Doctor's pre-repair recovery directories.** Before some other repairs it commits,
doctor saves a verified full plaintext copy of the database it repairs in a private
directory beside it, `<database directory>/openclaw-<repair>-recovery-<6 characters>/database.sqlite`,
logged as `Saved pre-repair SQLite backup: <path>` (a failed index repair: `Preserved
pre-repair database: <path>`), and never deletes it: the index repair (also with
2026.10.4), from the 2026.10.10 line also the media-persistence and transcript-directives
migrations and the transcript-header, transcript-label and session-window repairs, from
2026.11.11 the cold-chat navigation step (`openclaw-cold-navigation-recovery-*`, per doctor
run and agent database that still has cold archives without navigation, before its first
write), and
with every version the repair of orphaned `task_delivery_state` rows that the precheck
lets doctor make (`state/openclaw-task-delivery-recovery-*/` also holds those rows in
`orphan-rows.jsonl` and a `manifest.json`; logged as `… backup and row export: <path>`).
For an agent database the copy holds its transcripts, for the state database its device
keys, tokens and other stored secrets. The add-on treats these directories like the cron
backups: the gate records the ones a doctor pass made after the run started (`[gate]
4/8 doctor pass 1 … (1 pre-repair recovery directory with a full database copy by
doctor, …; not the rollback point)`, and the end of the run) and deletes them with the
run's doctor captures, together with every directory its doctor logs name; only
directories that hold nothing but doctor's files (the copy, and for the task delivery
repair the row export and manifest), file by file without following a link; another
entry in one stops its deletion (`WARN [cleanup] … unexpected entry …`). `oc-upgrade
status` lists all of them (`Doctor pre-repair recovery directories
(openclaw-*-recovery-*/database.sqlite): …`); directories no gate run made are left
alone, delete those by hand. Beside an agent database outside `/config/.openclaw` they
are only named in a `WARN`, as the pre-migration copies are. Never copy a
`database.sqlite` from one over a database.

**Doctor's pre-repair SQLite snapshots.** Before its auth profile, ACP, exec approvals and
gateway token migrations doctor saves a verified full plaintext copy of the database beside
it: `<database>.auth-profile-migration-<uuid>.bak` (the database holding the auth profile
store: API keys and OAuth tokens), `<database>.pre-acp-key-migration-<uuid>.bak`,
`<database>.pre-acp-metadata-migration-<uuid>.bak`,
`<database>.pre-exec-approvals-migration-<uuid>.bak` and
`<state database>.doctor-gateway-token.<uuid>.bak` (before doctor moves the gateway token
into its secret store) (OpenClaw 2026.11.4 and later).
OpenClaw never deletes them. The gate records the ones a doctor pass saved (the pass line,
for example `[gate] 4/8 doctor pass 1 … (1 pre-repair SQLite snapshot (auth profile, ACP,
exec approvals or gateway token migration) by doctor, …)`) and deletes them with the run's
doctor captures, like the cron backups. `oc-upgrade status` lists all of them (`Doctor
pre-repair SQLite snapshots (*.auth-profile-migration-*.bak, …): N (…)`); those no gate run recorded, for
example from a gate run of `0.5.94-full6`, which did not know them yet, are named on a line
of their own (`Doctor pre-repair SQLite snapshots no gate run names: …: kept, the add-on
does not delete them: delete them yourself once you are satisfied`). Never copy one over a
database.

Three other things OpenClaw leaves are never deleted by the add-on, only listed by
`oc-upgrade status`: a database doctor set aside as `<database>.corrupt-<time>` (the
renamed original, a complete plaintext database; see
[HOLD codes added for the OpenClaw 2026.10.10 line](#hold-codes-added-for-the-openclaw-20261010-line)),
which you delete by hand once you are satisfied; the credential files OpenClaw keeps after
importing them (referenced OAuth sidecars, `credentials/oauth.json` and the agents' old auth
files as `<file>.migrated-<time>-<uuid>`, earlier imports as `<file>.sqlite-import.<…>.bak`,
the `allowFrom` files of removed channel accounts as `*.migrated`) in
`/config/.openclaw/credentials/`, `credentials/auth-profiles/` and `agents/<id>/agent/`
(`Credential archives OpenClaw kept after importing them (*.migrated*, *.sqlite-import.*.bak):
…`; `credentials/oauth.json` and `auth-profiles.json` hold keys and OAuth tokens in
plaintext), which you delete by hand once the logins work; and the plugin captures in
`/config/.openclaw/tmp/plugin-captures/`, which OpenClaw still uses and removes itself
(see [Official plugins follow OpenClaw's version](#official-plugins-follow-openclaws-version)).

**Doctor's copy of an agent's `models.json` (OpenClaw 2026.11.11 and later).** When an agent's
`models.json` holds a provider block that is only an exact copy of a plugin's generated
catalog (written there by an earlier OpenClaw, for example `azure-openai` or
`google-antigravity`), doctor removes the block and first keeps the whole previous file as
`agents/<id>/agent/models.json.bak-<ms>` (`Removed provider "…" (a copy of plugin …'s
generated catalog) from …/models.json; backup: …`). The copy holds every other provider block
of that file, literal `apiKey` values included. A gate run journals the copies its doctor
passes made (the pass line counts them), and the add-on deletes them with that run's doctor
captures. `oc-upgrade status` lists every such copy (`Doctor copies of an agent's
models.json …`); delete one that no gate run made yourself once the models work.

**What OpenClaw's own state upgrade at a gateway start leaves (OpenClaw 2026.11.10 to
2026.11.13).**
`.upgrade-*` folders without a swap plan, `<file>.pre-<version>` files,
`logs/state-upgrade-*.log` and staged copies `.<file>.upgrade-*` are plaintext copies too.
The add-on deletes them `gate_cleanup_hours` after the newest of them was made, but only once
the gateway has run 2 minutes on the upgraded state with nothing left to upgrade. A
`.upgrade-*` folder with `plan.json` is never deleted. A gate run's precheck deletes a
`.upgrade-*` folder without a plan at once, also with `gate_cleanup_hours: 0`. This still
applies with the bundled 2026.12.16 to what an earlier version left. A gateway start of
2026.12.16 itself makes no such copies: it migrates on the live files. When that start
repairs cron jobs (their scheduled tool policy, or a missing inference account), it first
saves `state/openclaw.sqlite.pre-startup-migration-<uuid>.bak`, a full plaintext copy of
the state database made outside a gate run: `oc-upgrade status` lists it with doctor's
other SQLite copies, and the add-on does not delete it (delete it yourself once cron runs).
After a clean gate run doctor has made these repairs already, and in the rehearsals no
gateway start left such a copy. See
[State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later).

**Chat cold archives (OpenClaw 2026.11.11 and later)** in `/config/.openclaw/agents/<id>/sessions/cold/`
are no copy: they are the only history of archived chats. The add-on never deletes them,
and every Home Assistant backup of the add-on includes them.

**Doctor's copy of `MEMORY.md` (OpenClaw 2026.11.4).** When a workspace still holds both a
legacy `memory.md` and a `MEMORY.md` with other text, doctor moves `memory.md` to
`<workspace>/.openclaw-repair/root-memory/<time>-<6 characters>/`, merges its text into
`MEMORY.md` and, from 2026.11.4, first saves the old `MEMORY.md` beside it as
`MEMORY.md.pre-merge`. It holds workspace memory text, not credentials. The add-on leaves
it with the workspace and does not delete it. A state from `0.5.94-full1` … `0.5.94-full4`
normally never gets one, because the doctor of 2026.10.4 already merged these files.

**The gate's own copies of `openclaw.json`.** A gate run keeps copies of `openclaw.json`
from before and after each step in its run directory
(`/config/.openclaw-upgrade/gate/runs/<run>/config.pre-pass1.json`, `config.post-pass1.json`,
`config.post-fixups.json`, `config.post-pass2.json`, `config.post-pass3.json` and the others
named `config.*.json`):
plaintext, with the gateway token, literal provider keys and channel tokens. The same goes
for its saved output of `openclaw models status` and `models auth list`
(`pc-models-status.json`, `pc-probe.json`, `pc-auth-list.json`, `pc-auth-order.json`), which
holds OpenClaw's masked key fragments (the first and last characters of each stored key)
and profile ids with e-mail addresses. The add-on deletes them at the same time as the
run's doctor captures (rule: no plaintext secrets outside the encrypted Home
Assistant backup). The run's journal, logs, `transform-ledger.json`, `events.log` and
the Skill Workshop export (redacted) stay. Runs of earlier add-on versions are covered
too: their copies go at the first check after this update.

It also deletes the copies that earlier add-on versions left, each
`gate_cleanup_hours` after its own time:

- gate archive directories `/share/openclaw-upgrade/<run>/` of 0.5.94-full1
  (plaintext) and 0.5.94-full2 (encrypted): together with the doctor captures of
  their run, as above; directories that no finished run refers to (for example after
  a Home Assistant restore of the add-on, which does not touch `/share`, or after an
  abandoned run): after their last modification;
- rehearsal exports in `/share/openclaw-rehearsal/<timestamp>[-<random>]/`, encrypted
  or not: after they were written. Only the export's own files are deleted; the
  directory goes only if nothing else is left in it;
- the plaintext 2026.7 pre-upgrade archives from 0.5.93,
  `/config/.openclaw/upgrade-backups/openclaw-state-*.tar.gz` (and leftover `.tmp`
  files): after the later of their modification time and the completion of a 2026.8+
  migration (the gate's migrated marker). Nothing is deleted there before such a
  migration.

It leaves alone what belongs to a run that can still continue, doctor captures and
SQLite copies that no gate run created, and the gate's Skill Workshop exports
(`/config/.openclaw-upgrade/gate/runs/<run>/skill-workshop/`, kept until you delete them).

The deletion runs next to the gateway: once at start, then hourly. It pauses while a
HOLD is active, a gate run is running, interrupted or held, or a retry is pending
(`[cleanup] paused: …`). Each run is announced once
(`[cleanup] run <id>: … will be deleted at <time>`) and logged when it is deleted
(`[cleanup] run <id>: deleted …`). An archive or capture directory is first renamed to
`.oc-addon-deleting-<name>` and then removed, so an interrupted deletion never leaves
a partial copy under its real name (the next pass finishes it); a rehearsal export's
files are unlinked one by one and its directory is removed once empty. Other add-ons can
write to `/share`, so every delete there goes through directory handles that never
follow a symbolic link: a planted link is removed as a link or the delete is refused,
and its target is never touched. If one item cannot be deleted, the log shows
`WARN [cleanup] …` and the pass goes on with the others (the next check tries again).
Progress is kept in
`/config/.openclaw-upgrade/gate/runs/<run>/cleanup.json`; `oc-upgrade status` shows
`auto-delete due …` or `deleted …` for the current run.

```sh
oc-upgrade cleanup           # list what is deleted when (read-only)
oc-upgrade cleanup --apply   # delete what is due now instead of waiting for the hourly check
```

With `gate_cleanup_hours: 0` nothing is deleted: not by the hourly check and not by
`oc-upgrade cleanup --apply`. `oc-upgrade cleanup` still lists every item, marked
`kept (gate_cleanup_hours=0)`, and you delete them yourself. The hourly check keeps
running and reads the option at every check, but Home Assistant writes a changed option
into the add-on only when the add-on starts: after changing `gate_cleanup_hours`
(from or to `0`, or any other value), restart the add-on. The check at start then uses
the new value and deletes at once what is already due under it. No command deletes
before the due time: lower `gate_cleanup_hours` and restart, or delete the listed
paths by hand.

#### GLM thinking levels (option `glm_thinking_levels`)

A GLM model configured with `compat.thinkingFormat: "qwen-chat-template"` only gets
thinking on or off (`chat_template_kwargs.enable_thinking`): for a provider id of
your own, OpenClaw sends no level (`/think high`, `thinkingDefault: "low"` and so
on). Measured on 2026.7.35, 2026.9.9, 2026.10.2 to 2026.10.4 and 2026.10.5-beta; in that format
only the bundled `vllm` provider id gets levels, from 2026.10.5.

**What the option changes.** With `glm_thinking_levels: true` (the default) the gate converts
each model that has `glm` at the start of its id or after a separator
(`GLM-5.3-Flash-EXL3`, `zai-org/glm-4.6`; not `chatglm3`), `reasoning: true`, that
thinking format and `api: "openai-completions"` (or no `api`). It leaves alone, and
names in the log, models under the provider id `vllm` and models that already have
their own `supportedReasoningEfforts` or `reasoningEffortMap`. For each converted
model, `compat.thinkingFormat` is removed and these are set:

```json
"supportsReasoningEffort": true,
"supportedReasoningEfforts": ["none", "low", "high", "max"],
"reasoningEffortMap": {"minimal": "low", "medium": "high", "xhigh": "max"}
```

A static `params.reasoning_effort` on such a model is removed as well: OpenClaw
2026.7–2026.10 does not send it, but it contradicts the levels.

OpenClaw then sends the level as the root `reasoning_effort` (gateway turns, chat
`/think`, session levels, `thinkingDefault`, per-agent defaults): off → `"none"`,
minimal/low → `"low"`, medium/high → `"high"`, xhigh/max → `"max"`. It no longer
sends `chat_template_kwargs.enable_thinking`.

**Check your GLM server first.** "Off" then works only if the server treats
`reasoning_effort: "none"` as no thinking, and a server that rejects `"none"` or
`"max"` makes those turns fail. Test it before turning the option on:

```sh
curl -s http://<glm-host>:<port>/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"<model id>","messages":[{"role":"user","content":"2+2?"}],"reasoning_effort":"none","max_tokens":300}'
```

The reply must succeed without reasoning (no or an empty `reasoning_content`); the
same request with `"max"` must succeed too. Add `-H 'Authorization: Bearer <key>'`
if your server needs a key.

**When it applies.** At the gate's next run: the update to 2026.10 (the option is on
by default; turn it off after updating and before starting to keep on/off only,
runbook step 4), or later with
`oc-upgrade retry --doctor` followed by an add-on restart (a full maintenance gate:
backup check, doctor). A normal restart does not apply it. While the option is on,
every later gate run, including each OpenClaw update, converts matching models
again. `oc-upgrade check` (section F) and `oc-upgrade gate --dry-run` show which
models it would change.

**Log and ledger.** The gate log names the converted models
(`[gate] 5/8 GLM thinking levels: …`). Each change, with its old value, is in
`/config/.openclaw-upgrade/gate/runs/<run>/transform-ledger.json` (step `G1`), and
the config before the step is in `config.pre-g1.json` next to it. If
`config validate` rejects the result, or the step is interrupted, the gate puts
the file back, prints a `WARN` and goes on.

The gate only applies it with OpenClaw 2026.9 or newer (7.35 would send `"high"` for
off). `oc-upgrade status` shows whether the last gate run applied it.

**Undo.** Switching the option off does not undo the change. Switch it off first
(otherwise the next gate run converts the model again), then restore the old
values, for example for the first model of the provider `glm`:

```sh
openclaw config set 'models.providers.glm.models[0].compat.thinkingFormat' qwen-chat-template
openclaw config unset 'models.providers.glm.models[0].compat.supportsReasoningEffort'
openclaw config unset 'models.providers.glm.models[0].compat.supportedReasoningEfforts'
openclaw config unset 'models.providers.glm.models[0].compat.reasoningEffortMap'
```

**Request fields on the model entry are not sent.** OpenClaw (2026.7.35 to 2026.10.5-beta,
measured) ignores `params` on `models.providers.<id>.models[]` for request fields. A
GLM entry meant to never think, such as `params.chat_template_kwargs.enable_thinking: false`
there, therefore thinks with the server's default. Put it under
`agents.defaults.models["<provider>/<model id>"].params` instead; that is sent (also on 2026.7.35):

```sh
openclaw config set 'agents.defaults.models["glm-nothink/<model id>"].params.chat_template_kwargs.enable_thinking' false
```

**`preserve_thinking`.** The gate does not set it. With a provider id of your own,
OpenClaw does not send it with either format (measured on 2026.10.2 to 2026.10.4
and 2026.10.5-beta). If your server needs it, add
`agents.defaults.models["glm/<model id>"].params.chat_template_kwargs.preserve_thinking: true`
yourself (provider id in lower case). A `chat_template_kwargs` there replaces one in
`agents.defaults.params`; it is not merged.

#### Memory search recency (half-life 365 days)

OpenClaw 2026.10 dropped the memory search tuning keys (doctor removes
`query.hybrid.temporalDecay.halfLifeDays` and the others, see the 0.5.94-full1
changelog) and hard-codes a temporal-decay half-life of 30 days: a result's score is
multiplied by 0.5^(age in days / 30). In 2026.10.4 the minimum score
(`memory.search.query.minScore`, default 0.35) is applied **after** that decay. A
dated note therefore fell below 0.35 after about 45 days even on a perfect match
(1.0 × 0.5^(45/30) ≈ 0.35), and a good match of 0.7 after 30 days, so memory search
no longer returned it (OpenClaw's keyword fallback could still return it in some
cases, for example when no other result passed `minScore`).
OpenClaw 2026.10.10-beta.1 applies `minScore` before the decay
(openclaw/openclaw#168692); so do 2026.10.10, 2026.11.1, 2026.11.3, 2026.11.4, 2026.11.13,
2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14 and 2026.12.16 (the bundled version).
There the threshold no longer filters old notes out. The half-life (still
30 days) sets the order of the results and the score shown, and with the order which of
the eligible results fit into the returned `maxResults` (default 6): with more eligible
hits than that, the 30-day decay can still push a strong older match out. The patch below
keeps strong older matches among them.

**What the add-on changes.** The image sets the half-life to 365 days in OpenClaw's
memory-search resolver (`dist/memory-search-*.mjs`; `memory-search-lw06tdG-.mjs` in
2026.12.16, which still hard-codes 30 days), as one of the add-on's patches to OpenClaw (see "Patches to OpenClaw's files"
below). There is no option for it.

**Effect.** A note keeps 84 % of its score after 90 days (12.5 % with 30 days) and
half of it after one year; with 2026.10.4 a perfect match stays above 0.35 for about 553
days. Among equally relevant results, newer ones still rank first. Older dated notes and session
transcripts come back in the results and rank noticeably higher than before.

Measured in the add-on's rehearsal (keyword-only memory search on OpenClaw 2026.10.4,
two identical notes dated 80 days and 1 day ago): without the patch the older note
scored 0.161 of the newer one's score (0.154, below the default `minScore` 0.35, so it
was not returned); with the patch 0.861 (0.858, returned).

What decays: dated files `memory/YYYY-MM-DD.md` (also
`memory/<folder>/YYYY-MM-DD-<name>.md`) by the date in the name, session transcripts
and other indexed files by their modification time. `MEMORY.md`, `USER.md` and
undated files under `memory/` do not decay.

`minScore` can stay at the default 0.35. If you lowered it as a workaround, you can
remove that override again (`openclaw config unset memory.search.query.minScore`, and
per agent where you set one).

#### Telegram replies with voice (hotfix TG-20261023)

This hotfix was written on 2026-10-23, after a Telegram
outage on 21/22 October had swallowed voice replies together with their text. It ran
in the container until 0.5.94-full4 put the same files into the image. It does not
change timeouts, DNS, proxy or the Telegram API address, and it cannot prevent a
Telegram outage; it makes replies more robust against one. Three changes; with the
bundled OpenClaw 2026.12.16 the add-on still patches the first and the third, OpenClaw itself
fixes the second:

1. **Long voice replies send their text first** (OpenClaw's queued reply delivery,
   which carries normal replies with media). A voice reply whose text is longer than a
   Telegram caption (1024 characters) is sent as text first and then as audio without
   caption. If the audio then fails on the network or is refused by the recipient's
   voice-privacy setting, the text stays delivered, the add-on logs `telegram optional
   voice failed after confirmed text; text retained, audio not replayed`, and the audio
   is not retried. A short reply still travels as the caption of the voice message.
   Without the hotfix the text followed the audio, so a hanging upload (30 s timeout)
   lost both.
2. **No false "couldn't confirm" notice during a delivery** (all reply deliveries).
   OpenClaw sends "I couldn't confirm whether my previous reply reached this chat, so I
   won't resend it automatically. Please ask for any missing remainder." before the next
   answer when the outcome of a reply stayed unknown. Without the hotfix this could also
   happen while the reply was still being sent (for example when you wrote again during
   a voice upload). Now the notice waits until that delivery has ended; a reply whose
   outcome really stayed unknown is still reported once. OpenClaw fixed this itself from
   2026.11.5 (openclaw/openclaw#154417: the delivery's custody now ends only when the reply
   is recorded as delivered, and the notice checks for a delivery in progress), so the
   bundled 2026.12.16 needs no patch for it; 2026.10.4 and 2026.11.4 (the patch sets kept for
   rollback and emergency builds) still have the add-on's two patches. When OpenClaw's
   delivery recovery gives up on a reply (its retries used up, outcome unknown, for example
   after a Telegram outage or a restart during a reply), 2026.11.4 and 2026.11.13 send the
   notice at once, without a new message from you (in 2026.11.13 openclaw/openclaw#195400;
   not checked again for the 2026.12 line).
3. **Voice and audio uploads use a fresh connection** (all Telegram requests), like text
   messages already did, with the same rule: an upload that broke off after Telegram may
   have received it is not sent again.

**Known limits.** A lost reply is never resent automatically; ask the assistant to repeat it.
The notice can still appear although the text arrived: when Telegram definitively
rejects the audio after the text (for example "file is too big"), when the assistant already
answered your next message before the upload of the previous one ended, or when the
session was reset during the upload. For a reply whose delivery recovery gave up (after a
Telegram outage or a restart during a reply) it arrives on its own, without a new message
from you; expected, not a failure of the hotfix. From 2026.11.10 a routed
text-only final reply whose send stayed ambiguous is sent once more
(openclaw/openclaw#192779), so a text can rarely arrive twice; a voice reply is never sent
again. Replies that do not go through the queued delivery
(some fallback paths of the Telegram channel) still send the audio before the text. An
upload that failed before the connection was made is not sent again successfully either
(as before the hotfix). The
regression tests are in `openclaw_assistant/tests/oc_patches/telegram_hotfix_<OpenClaw version>.test.mjs`
(2026.12.16, the bundled version; 2026.12.14, 2026.12.10, 2026.12.5, 2026.12.4, 2026.12.3, 2026.11.13, 2026.11.11, 2026.11.4 and 2026.10.4 for an image built
with those versions); they need the image's OpenClaw (run them in a container of the image with
`node --test`; the negative controls, three each for 2026.12.16, 2026.12.14, 2026.12.10, 2026.12.5, 2026.12.4, 2026.12.3 and 2026.11.13, two for 2026.11.11, three for
2026.11.4 and two for 2026.10.4, need the stock modules in `OC_STOCK_DIST`).

#### Telegram replies to the assistant's own voice messages (hotfix TG-20261112)

When you reply to one of the assistant's own voice messages in Telegram, or quote it (also without
meaning to, for example with the quick reply of a notification on the phone), stock
OpenClaw downloads that voice message and adds it to **your** message, as if you had sent
it. The assistant then reads "[Audio attachment could not be analyzed]" or, with audio
transcription, `[Audio] User text: … Transcript: <the assistant's own words>`, and answers as if
you had said them. This happens with every OpenClaw version the add-on has patch sets for
(2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3, 2026.12.4, 2026.12.5, 2026.12.10, 2026.12.14 and 2026.12.16) and with 2026.11.3, 2026.11.6, 2026.11.8, 2026.11.10, 2026.12.2, 2026.12.6 and 2026.12.8;
OpenClaw
has not fixed it.

**What the add-on changes.** In OpenClaw's Telegram reply handling
(`dist/bot-message-*.mjs`; `bot-message-DrEemrQc.mjs` in 2026.12.16) the voice and audio
of messages the bot sent itself (sender id = the bot's own id) are no longer added to your
message. They stay in the reply context under the bot's name (`Assistant (you)` with
`<media:audio>` and the file), so the assistant still knows which message you answered. "Audio"
means Telegram voice and audio messages (the assistant's voice replies are voice messages), plus a
file with an `audio/…` type further up the reply chain once OpenClaw has downloaded it. A
file the bot sent as a document (an `.mp3`, say) stays a document when you reply to it
directly and is still added to your message, as before, as long as OpenClaw records it as a
document without an audio type. That depends on what OpenClaw knows about the message:
from 2026.11.5 (openclaw/openclaw#174884, so with the bundled 2026.12.16) the media type of
a cached reply entry wins over the reply target's Telegram kind, and without a cached reply
chain the downloaded file's content type is used (also with 2026.11.4). Where that is an
`audio/…` type, the file counts as audio and is not added.

**Unchanged.** Your own media, including your voice messages (also older ones further up
the reply chain); the bot's images, documents, stickers and videos (they are still
attached when you reply to them); the text of the reply context; the download of the
replied-to file; the assistant's voice replies (TTS; only with `tts.auto` "inbound" does a text reply to the assistant's voice message no longer count as a voice message, which was a side effect of the bug). If an update carries no bot identity, nothing
changes. A voice message of another bot, or one forwarded into the chat, is not the bot's
own and is handled as before.

The patch (`telegram-reply-self-audio`) is in the patch sets for 2026.12.16 (bundled),
2026.12.14, 2026.12.10, 2026.12.5, 2026.12.4, 2026.12.3, 2026.11.13, 2026.11.11, 2026.11.4 and 2026.10.4. From 2026.12.6 OpenClaw
skips a reply file whose path it already added (a set of paths); the add-on's check sits in
the same early return, before the path is recorded. Its regression tests,
`openclaw_assistant/tests/oc_patches/telegram_reply_self_audio.test.mjs` (one file for all
ten versions; for the minified dists from 2026.11.11 it maps the short local names), run the real statements of the installed chunk with synthetic reply
chains and need no runtime dependencies (Node 22 or 24): `node --test` in a container of
the image, or `OC_DIST=<package>/dist` for an unpacked package patched by
`oc_dist_patch.py`; against a stock package the four bot-audio cases fail.

#### Doctor's config repair after the Codex plugin update (OpenClaw 2026.11.10 to 2026.12.2)

On the update from `0.5.94-full6`, stock OpenClaw 2026.11.10 to 2026.11.13 stops in the gate's first
doctor pass with `Plugin codex Doctor source must be prepared before loading` (doctor exit
code 1), and every retry stops the same way. This happens when the Codex plugin is
enabled and `openclaw.json` holds something the new OpenClaw no longer accepts, so that doctor
repairs the config after it has updated the plugin, for example the retired
`agents.defaults.heartbeat` that the add-on writes for several agents. Doctor first
updates `@openclaw/codex` from 2026.11.4 to its own version. In the config repair that
follows, it restores the `${VAR}` references in `openclaw.json` outside the set of plugins
it still defers, so it loads Codex's new setup code without preparing it. The same error
is reported upstream (openclaw/openclaw#205695 for codex, #203442 for an npm provider
plugin); 2026.12.2 still had the same statement (the source file was identical to that of
2026.11.13). 2026.11.8 did not have it.

**Fixed from 2026.12.3, so in the bundled 2026.12.16.** OpenClaw fixed it itself in 2026.12.3
(openclaw/openclaw#211459, commit 709753704e0, "fix: let Doctor finish config repair after a
plugin refresh"): it moves the restore of the references into the same deferred-plugin
scope as the rest of the repair, the same change as the add-on's patch. The add-on
therefore no longer patches it for 2026.12.3 to 2026.12.16; the patch stays in the sets for 2026.11.11
and 2026.11.13 (rollback and emergency builds).

The add-on's patch `doctor-restore-env-refs-deferral` changes that one statement in
`dist/automatic-config-repair-*.mjs` (`automatic-config-repair-C1L1_NVD.mjs` in 2026.12.2,
whose set was never shipped). Doctor now restores the references with the same
deferred plugins as the preparation, migration and check of the repaired config around
it. Nothing changes where the two sets already agree. In the rehearsals on 2026.11.11 and
2026.11.13 the gate then migrated the 2026.11.4 state without a hold: both doctor passes ended
with exit code 0, pass 2 left the config unchanged, and the first gateway loaded codex, acpx
and Brave; on 2026.11.11 a `${VAR}` reference in `openclaw.json` was also checked and was
still a reference afterwards. In the
rehearsal on 2026.11.10 (the same module) a state that the stock version had already
stopped on completed with `oc-upgrade retry`.

Should the error still appear (an image of OpenClaw 2026.11.10 to 2026.12.2 without the
patch), the gate holds with its own code `doctor-plugin-source-unprepared`. Its reason says
which versions are affected: OpenClaw 2026.11.10 to 2026.12.2, fixed upstream from 2026.12.3
by openclaw/openclaw#211459, and for 2026.11.10 to 2026.11.13 fixed by the add-on's patch.
The advice is `oc-upgrade retry`. If the same reason comes back, update the add-on to a
build with the fix, or restore the encrypted backup. Doctor's own advice, `openclaw update repair`, is refused by the add-on, and the
add-on does not suggest the bypass: it also gets past the error, but it leaves a plaintext
copy `openclaw.json.pre-update` that neither the gate nor `oc-upgrade status` tracks.

#### Patches to OpenClaw's files

The add-on changes a few of OpenClaw's own files in the image: the memory search
half-life, the two Telegram hotfixes and, for 2026.11.11 and 2026.11.13, the doctor fix
above (OpenClaw 2026.12.3 to 2026.12.16 have it themselves). They are kept per OpenClaw version in
`openclaw_assistant/oc-patches/<version>/`: one unified diff per file and a
`manifest.json` with each file's sha256 before and after. `oc_dist_patch.py` applies
them at build time and fails the build when the installed OpenClaw is another version,
a file is not the stock file, a diff does not apply exactly at its stated lines, or the
result differs from the expected sha256; all checks, including `node --check` of the
patched files, run before the first file is replaced. It then updates OpenClaw's content
inventory (`dist/postinstall-content-inventory.json`, so OpenClaw's own package
integrity check still passes) and the chunk hashes in
`dist/runtime-dependency-ownership.json`, and re-checks every inventory entry. Every
OpenClaw bump needs the patches re-derived, or dropped where OpenClaw fixed the problem
itself; a version that needs none has a manifest with an empty `patches` list. Derive
diffs with `diff -u` (lines are split on newlines only). Most files of the dist (from 2026.11.11)
end without a newline: a diff whose hunk reaches such a last line carries diff's `\ No
newline at end of file` marker, and `oc_dist_patch.py` keeps or drops the final newline as
the diff says. It refuses a marker that does not fit the file ("… does not match the file's
final newline") and an empty stock file.

**Patch sets in the repository (maintainers).** The image ships OpenClaw 2026.12.27
(`OPENCLAW_VERSION=2026.12.27`, `NPM_BEFORE=2027-01-01T15:35:00Z`, just after
`openclaw@2026.12.27` was published at 2027-01-01T15:34:50.140Z; its newest exact
dependency `@openclaw/ai@2026.12.27` at 15:18:50Z, the lockstep plugins
`@openclaw/acpx`, `@openclaw/brave-plugin` and `@openclaw/codex` 2026.12.27 at 15:02:57Z,
15:01:16Z and 15:05:24Z on 2027-01-01; against 2026.12.25 only the exact dependency
`@openclaw/ai` changes; acpx 0.27.2, the Node requirement, its security floor and the Codex
app-server 0.180.0 stay). 2026.12.1, 2026.12.2, 2026.12.6 to 2026.12.9, 2026.12.12, 2026.12.13, 2026.12.15,
2026.12.20, 2026.12.23 and 2026.12.26 were skipped (2026.12.8, which `0.5.99-full4` was first prepared with, and 2026.12.11,
which `0.5.99-full5` was first prepared with, have no set any more). The repository keeps eighteen
patch sets:

- `oc-patches/2026.12.27/`, the bundled version: the four patches of the 2026.12.25 set with the same
  edits, none fixed upstream. `memory-search.ts` (`dist/memory-search-DLEjTOap.mjs`) and `send-message.ts`
  (`dist/send-Dajg1GdX.mjs`) are unchanged. `fetch-transport.ts` (`dist/fetch-transport-6k5SSLaF.mjs`)
  gained a polling retry after a TLS record error (openclaw/openclaw#222233) outside the patched region,
  and its export letters moved, so the import `telegram-voice-text-first` adds to the send chunk was
  derived again by name. The bot-message chunk (`dist/bot-message-BKz4olhF.mjs`, helper
  `dist/send-outbound-DyF62qgR.mjs`) changed only outside the reply-media region. The setup probe copy and
  the module with openclaw/openclaw#190863 are byte-identical to 2026.12.25.
  `tests/oc_patches/telegram_hotfix_2026.12.27.test.mjs`, `gateway_capability_path_2026.12.27.test.mjs`
  and the 2026.12.27 entry of `telegram_reply_self_audio.test.mjs` cover it.
- `oc-patches/2026.12.25/`, the OpenClaw of `0.5.99-full13`, the version users update from; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.25 --build-arg
  NPM_BEFORE=2026-12-31T12:32:00Z`) and for the image a rollback returns to with the restored backup: the four patches of the 2026.12.24 set, none fixed
  upstream. All patched modules are unchanged apart from chunk names (`dist/memory-search-BEpvPQ4s.mjs`,
  `dist/send-BrnIQWDj.mjs`, `dist/fetch-transport-Bq4q4KRK.mjs`, `dist/bot-message-BZ4PqJBc.mjs`); the
  setup probe copy and the module with openclaw/openclaw#190863 are byte-identical to 2026.12.24.
  `tests/oc_patches/telegram_hotfix_2026.12.25.test.mjs`, `gateway_capability_path_2026.12.25.test.mjs`
  and the 2026.12.25 entry of `telegram_reply_self_audio.test.mjs` cover it.
- `oc-patches/2026.12.24/`, the OpenClaw of `0.5.99-full12`; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.24 --build-arg
  NPM_BEFORE=2026-12-30T03:44:00Z`): the four patches of the 2026.12.22 set, none fixed
  upstream. `memory-search.ts` was reorganised and `memory-search-half-life` is derived again with the
  same edit (`dist/memory-search-DB9WoqF7.mjs`); `send-message.ts`, `send-prepared.ts`
  (`dist/send-CbbqQB8s.mjs`), `fetch-transport.ts` (`dist/fetch-transport-BDejHy5v.mjs`; the setup probe
  copy is now `dist/extensions/telegram/.setup/probe-DBiXqXnz.mjs`, listed under `unpatched_copies`) and
  `bot-message-context.session.ts` (`dist/bot-message-C2EwngnO.mjs`) are unchanged apart from chunk
  names. The module with openclaw/openclaw#190863 is byte-identical to 2026.12.22.
  `tests/oc_patches/telegram_hotfix_2026.12.24.test.mjs`, `gateway_capability_path_2026.12.24.test.mjs`
  and the 2026.12.24 entry of `telegram_reply_self_audio.test.mjs` cover it.
- `oc-patches/2026.12.22/`, the OpenClaw of `0.5.99-full11`; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.22 --build-arg
  NPM_BEFORE=2026-12-27T13:54:00Z`): the four patches of the 2026.12.21 set, none fixed
  upstream. `memory-search.ts`, `fetch-transport.ts` (and its setup probe copy, still listed under
  `unpatched_copies`) and `bot-message-context.session.ts` are unchanged apart from chunk names
  (`dist/memory-search-DwkJjQh3.mjs`, `dist/fetch-transport-Um9p5BoY.mjs`,
  `dist/bot-message-CqYbDQEx.mjs`, helper `dist/send-outbound-CP_0Wy6d.mjs`); in `send-message.ts`
  (`dist/send-2oXzz8QT.mjs`) one statement changed (openclaw/openclaw#232343, no document fallback for
  a spoken reply) and `telegram-voice-text-first` makes the same six edits. The module with
  openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) is byte-identical to
  2026.12.21. `tests/oc_patches/telegram_hotfix_2026.12.22.test.mjs` (37 cases, three new for the
  document fallback) and `tests/oc_patches/gateway_capability_path_2026.12.22.test.mjs` cover it, and
  `telegram_reply_self_audio.test.mjs` maps 2026.12.22 too.
- `oc-patches/2026.12.21/`, the OpenClaw of `0.5.99-full10`; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.21 --build-arg
  NPM_BEFORE=2026-12-25T13:00:00Z`): the four patches of the 2026.12.19 set, each checked
  for whether OpenClaw now does it itself (none does). `memory-search.ts` still hard-codes 30 days
  (`dist/memory-search-FIUQTOk_.mjs`) and `fetch-transport.ts` still lists only `sendmessage` and
  `sendrichmessage` (`dist/fetch-transport-DrZ9BIK-.mjs`; the setup probe copy is byte-identical to
  2026.12.19 and stays listed under `unpatched_copies`): same edits. In
  `bot-message-context.session.ts` (`dist/bot-message-Buk3OAif.mjs`, helper
  `dist/send-outbound-Dx2ykTPL.mjs`) only the minified locals were renamed again. In
  `send-message.ts` (`dist/send-Bkdgt0Kz.mjs`) openclaw/openclaw#230835 rewrote the media sending
  (`deliverTelegramMediaBatches`, `MediaRejectedError`; the album retry is gone), so
  `telegram-voice-text-first` is rewritten on the new code with the same four edits; it applies only
  to a single voice item with follow-up text, and multi-attachment, split and rejection handling stay
  OpenClaw's. Upstream still sends such a reply audio first, loses the text when the audio fails on
  the network, and its voice-privacy fallback would send the text a second time after text-first.
  The module with openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) is
  byte-identical to 2026.12.19. `tests/oc_patches/telegram_hotfix_2026.12.21.test.mjs` (34 cases,
  with a call-by-call comparison against the stock module) and
  `tests/oc_patches/gateway_capability_path_2026.12.21.test.mjs` cover it, and
  `telegram_reply_self_audio.test.mjs` maps 2026.12.21 too.
- `oc-patches/2026.12.19/`, the OpenClaw of `0.5.99-full9`; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.19 --build-arg
  NPM_BEFORE=2026-12-23T23:34:00Z`): the four patches of the 2026.12.18 set. None is
  fixed upstream, and all four modules are unchanged from 2026.12.18 apart from chunk names
  (`dist/memory-search-BW9TJ_iy.mjs`, `dist/send-Cz2zaLJd.mjs`, `dist/fetch-transport-DD8i3J7K.mjs`,
  `dist/bot-message-CiGYWLES.mjs` with its helper `dist/send-outbound-B_cM_tbw.mjs`), so the edits
  are the same. 2026.12.19 also bundles a second copy of `fetch-transport.ts` in the Telegram setup
  probe (`dist/extensions/telegram/.setup/probe-CH0itvLz.mjs`), which only checks a bot token with
  `getMe` during setup and sends no messages; it stays unpatched. The manifest lists it with its stock
  sha256 under `unpatched_copies` (new in `oc_dist_patch.py`): without that entry the patcher refuses a
  second copy of a patched module, and a listed copy that changed fails the build until it is reviewed
  again. The module with
  openclaw/openclaw#190863 (`dist/plugin-node-capability-BFk_C7G2.mjs`) is byte-identical to
  2026.12.18; `tests/oc_patches/gateway_capability_path_2026.12.19.test.mjs` checks the stock
  function, `tests/oc_patches/telegram_hotfix_2026.12.19.test.mjs` holds the hotfix tests, and
  `telegram_reply_self_audio.test.mjs` maps 2026.12.19 too.
- `oc-patches/2026.12.18/`, the OpenClaw of `0.5.99-full8`; kept for
  emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.18 --build-arg
  NPM_BEFORE=2026-12-22T17:31:00Z`): the four patches of the 2026.12.17 set. None is
  fixed upstream. `memory-search.ts`, `send-message.ts` and `fetch-transport.ts` are unchanged
  apart from chunk names (`dist/memory-search-DUoGh7sz.mjs`, `dist/send-bVkrfci9.mjs`,
  `dist/fetch-transport-B25c3E9s.mjs`); in `bot-message-context.session.ts`
  (`dist/bot-message-C3vA_6vw.mjs`, helper `dist/send-outbound-wUfybR2R.mjs`) a new
  command-interpretation field renamed the minified locals of the reply-chain code, so
  `telegram-reply-self-audio` makes the same three edits with the new names. The module with
  openclaw/openclaw#190863 is unchanged under a new chunk name
  (`dist/plugin-node-capability-BFk_C7G2.mjs`); `tests/oc_patches/gateway_capability_path_2026.12.18.test.mjs`
  checks the stock function, `tests/oc_patches/telegram_hotfix_2026.12.18.test.mjs` holds the
  hotfix tests, and `telegram_reply_self_audio.test.mjs` maps 2026.12.18 too. `oc_dist_patch.py`
  applies all four patches to a fresh `openclaw@2026.12.18` install (patched sha256 checked, 20538
  inventory entries re-checked); the harnesses pass 31 of 31 on the patched dist, and the
  unpatched dist fails 4 of the 7 reply cases.
- `oc-patches/2026.12.17/`, the OpenClaw of `0.5.99-full7`; kept
  for emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.17 --build-arg
  NPM_BEFORE=2026-12-21T10:51:00Z`) and for the image a rollback returns to with the restored
  backup: the four patches of the 2026.12.16 set at new chunk names (all four modules
  byte-identical to 2026.12.16 apart from chunk names; see
  [OpenClaw 2026.12.17](#openclaw-20261217-0599-full7)).
- `oc-patches/2026.12.16/`, the OpenClaw of `0.5.99-full6`, kept for emergency builds
  (`--build-arg OPENCLAW_VERSION=2026.12.16 --build-arg NPM_BEFORE=2026-12-19T08:28:00Z`): the four patches of the 2026.12.14 set
  (`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
  `telegram-reply-self-audio`). None of the four is fixed upstream, and all four modules are
  byte-identical to 2026.12.14 apart from chunk names (`dist/memory-search-lw06tdG-.mjs`,
  `dist/send-Cvvn0Qc6.mjs`, `dist/fetch-transport-CZR-cJmA.mjs`, `dist/bot-message-DrEemrQc.mjs`
  with its helper `dist/send-outbound-CkKMntlN.mjs`), so the edits are the same at the new chunk
  names (`findTelegramRequestAuthorityError` is still export `o` of the fetch-transport chunk).
  The module with openclaw/openclaw#190863 (`dist/plugin-node-capability-Bm6dJr_K.mjs`) is
  byte-identical to 2026.12.14, chunk name included;
  `tests/oc_patches/gateway_capability_path_2026.12.16.test.mjs` checks the stock function,
  `tests/oc_patches/telegram_hotfix_2026.12.16.test.mjs` holds the hotfix tests, and
  `telegram_reply_self_audio.test.mjs` maps 2026.12.16 too. `oc_dist_patch.py` applies all four
  patches to a fresh `openclaw@2026.12.16` install (patched sha256 checked, 20222 inventory
  entries re-checked); the harnesses pass 31 of 31 on the patched dist (including the three
  negative controls of the hotfix harness), and the unpatched dist fails 4 of the 7 reply cases.
- `oc-patches/2026.12.14/`, the OpenClaw of `0.5.99-full5`; kept
  for emergency builds (`--build-arg OPENCLAW_VERSION=2026.12.14 --build-arg
  NPM_BEFORE=2026-12-17T07:32:00Z`) and for the image a rollback returns to with the restored
  backup: the four patches of the 2026.12.10 set. None of
  the four is fixed upstream. `memory-search.ts` and `bot-message-context.session.ts` are
  unchanged apart from chunk names (`dist/memory-search-Cd6dOLfl.mjs`,
  `dist/bot-message-Cny63MPy.mjs` with its helper `dist/send-outbound-Dp_-R8j4.mjs`), so those
  edits are the same. In `send-message.ts` (`dist/send-B5U4VNYF.mjs`) 2026.12.12 renamed the
  minified locals of `sendMessageTelegram` (prepareTelegramOutbound also returns the requested
  target), so the text-first edits are re-applied with the new names, and
  `findTelegramRequestAuthorityError` is now export `o` of the fetch-transport chunk. In
  `fetch-transport.ts` (`dist/fetch-transport-BXxvNhOu.mjs`) 2026.12.12 added a retry for a
  `getFile` download whose connection was reset (it replays no message); the send list still
  names only `sendmessage` and `sendrichmessage`, so the edit that adds `sendvoice` and
  `sendaudio` is unchanged. The module with openclaw/openclaw#190863
  (`dist/plugin-node-capability-Bm6dJr_K.mjs`) is byte-identical to 2026.12.10 apart from its
  import order; `tests/oc_patches/gateway_capability_path_2026.12.14.test.mjs` checks the stock
  function, `tests/oc_patches/telegram_hotfix_2026.12.14.test.mjs` holds the hotfix tests with the
  new minified names, and `telegram_reply_self_audio.test.mjs` maps 2026.12.14 too.
  `oc_dist_patch.py` applies all four patches to a fresh `openclaw@2026.12.14` install (patched
  sha256 checked, 19857 inventory entries re-checked); the harnesses pass 31 of 31 on the
  patched dist (including the three negative controls of the hotfix harness), and the
  unpatched dist fails 4 of the 7 reply cases.
- `oc-patches/2026.12.10/`, the OpenClaw of `0.5.99-full4`; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.12.10 --build-arg NPM_BEFORE=2026-12-12T03:36:00Z`): the four patches of the 2026.12.5 set
  (`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
  `telegram-reply-self-audio`) with the same logic, rebuilt by hand for 2026.12.6's moved code
  and carried from the never-shipped 2026.12.8 set (the patched lines are unchanged apart from
  chunk names and import order): `memory-search-half-life` is anchored on
  `temporalDecay:{enabled:true,halfLifeDays:30}` (once in `dist/memory-search-BjWs0z8Z.mjs`;
  its module line grew again, with `memory.search.excludePaths`);
  `telegram-voice-text-first` (`dist/send-Eovtow3E.mjs`, the sending code byte-identical to
  2026.12.5) imports `findTelegramRequestAuthorityError` from the fetch-transport chunk;
  `telegram-fetch-fresh-audio` moved with the code into
  `extensions/telegram/src/fetch-transport.ts` (`dist/fetch-transport-Cr_ah_D9.mjs`, renamed
  locals); `telegram-reply-self-audio` (`dist/bot-message-BdkkPmcK.mjs` with its helper
  `dist/send-outbound-CD3qx-7r.mjs`) checks in the early return of the reply-media
  path set (from 2026.12.6). None of the four is fixed upstream. The chunk with openclaw/openclaw#190863
  (`dist/plugin-node-capability-C3FKPhfC.mjs`) is unchanged, so there is still no gateway
  path patch (the chunk is byte-identical to 2026.12.8);
  `tests/oc_patches/gateway_capability_path_2026.12.10.test.mjs` checks the stock
  function, and `tests/oc_patches/telegram_hotfix_2026.12.10.test.mjs` holds the hotfix tests
  (its fetch locals follow fetch-transport.ts; `telegram_reply_self_audio.test.mjs` maps
  2026.12.10 too). `oc_dist_patch.py` applies all four patches to a fresh `openclaw@2026.12.10`
  install (patched sha256 checked, 19916 inventory entries re-checked, `node --check` on the
  four chunks); the harnesses pass 31 of 31 on the patched dist (including the three negative
  controls of the hotfix harness), and the unpatched dist fails 4 of the 7 reply cases.
- `oc-patches/2026.12.5/`, the OpenClaw of `0.5.99-full3`; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.12.5 --build-arg NPM_BEFORE=2026-12-08T10:21:00Z`; `openclaw@2026.12.5`
  became npm `latest` at 2026-12-08T10:20:14.475Z): the same four patches as the 2026.12.4 set
  (`memory-search-half-life`, `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and
  `telegram-reply-self-audio`). The four patched chunks are identical to those of 2026.12.4
  apart from chunk names (`dist/memory-search-BTkyRwX2.mjs`, `dist/send-a_JBsUPy.mjs`,
  `dist/fetch-CdHEP9ML.mjs`, unchanged, and `dist/bot-message-D9WiJxHM.mjs` with its helper
  `dist/send-outbound-cz2TQxRn.mjs`), and every edit is byte-identical to the 2026.12.4 set
  at the same place. The chunk with openclaw/openclaw#190863
  (`dist/plugin-node-capability-C3FKPhfC.mjs`) is unchanged, so there is still no gateway
  path patch; `tests/oc_patches/gateway_capability_path_2026.12.5.test.mjs` checks the stock
  function, and `tests/oc_patches/telegram_hotfix_2026.12.5.test.mjs` holds the hotfix tests
  (`telegram_reply_self_audio.test.mjs` maps 2026.12.5 too). `oc_dist_patch.py` applies all four
  patches to a fresh `openclaw@2026.12.5` install (patched sha256 checked); the harnesses pass
  31 of 31 on the patched dist, and the unpatched dist fails the hotfix cases (4 of 7 in
  `telegram_reply_self_audio.test.mjs`, the negative controls of the TG-20261023 harness).
- `oc-patches/2026.12.4/`, the OpenClaw of `0.5.99-full2`, which some installations still
  update from; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.12.4 --build-arg NPM_BEFORE=2026-12-07T00:17:00Z`; `openclaw@2026.12.4`
  became npm `latest` at 2026-12-07T00:16:34.909Z, its newest exact dependency
  `@openclaw/ai@2026.12.4` at 2026-12-06T23:52:33Z): the same four patches. The patched
  source files are unchanged from 2026.12.3; only the chunk names differ
  (`dist/memory-search-Ceur4nll.mjs`, `dist/send-5wuA2GlS.mjs`, `dist/fetch-CdHEP9ML.mjs`,
  `dist/bot-message--JLypLlf.mjs` with its helper `dist/send-outbound-DmzfRLjb.mjs`). In the
  sandbox `oc_dist_patch.py` patched the 4 files of a 2026.12.4 package and re-checked its
  18707 inventory entries; the patch harnesses passed 31 of 31 tests against the patched
  package, and the reply harness fails 4 of its 7 tests against the stock package, as
  expected.
- `oc-patches/2026.12.3/`, the OpenClaw of `0.5.99-full1`, which some installations still
  update from; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.12.3 --build-arg NPM_BEFORE=2026-12-05T02:25:00Z`; `openclaw@2026.12.3`
  became npm `latest` at 2026-12-05T02:24:11Z): `memory-search-half-life`,
  `telegram-voice-text-first`, `telegram-fetch-fresh-audio` and `telegram-reply-self-audio`.
  `doctor-restore-env-refs-deferral` is gone: 2026.12.3 fixes openclaw/openclaw#205695
  itself (#211459, above). The four patched source files are unchanged from 2026.12.2, and
  every edit is byte-identical to the 2026.12.2 set at its new place; only the chunk names
  differ, also in imports (`dist/memory-search-CWu0dLu_.mjs`, `dist/send-DrMixOZi.mjs`,
  `dist/fetch-BAP6FbVH.mjs`, `dist/bot-message-Bx7B5lu9.mjs` with its helper
  `dist/send-outbound-BJNStKSX.mjs`). The logic is that of the 2026.11.13 set. The dist
  layout is that of 2026.11.13 (minified, one module per line after a `//!<source path>`
  marker, most files without a final newline). There is still no gateway path patch: the
  chunk with openclaw/openclaw#190863 (`dist/plugin-node-capability-C3FKPhfC.mjs`) is
  unchanged from 2026.12.2 and byte-identical to that of 2026.11.13, and
  `tests/oc_patches/gateway_capability_path_2026.12.3.test.mjs` checks that stock function
  (the real function of the chunk in a vm, no runtime dependencies; it fails when the check
  is missing). In the sandbox `oc_dist_patch.py` patched the 4 files of a 2026.12.3 package
  and re-checked its 18706 inventory entries; the patch harnesses passed 31 of 31 tests
  against the patched package (including the three negative controls of the hotfix
  harness), and the reply harness fails 4 of its 7 tests against the stock package, as
  expected.
- `oc-patches/2026.11.13/`, the OpenClaw of `0.5.94-full8`, which some installations still
  update from; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.11.13 --build-arg NPM_BEFORE=2026-12-01T01:21:00Z`): the same five
  patches, with `tests/oc_patches/*_2026.11.13.test.mjs`.
  The 2026.11.13 dist is minified (function-local names are single letters), puts each
  module on one line after a `//!<source path>` marker (before: `//#region <source path>`)
  and leaves most files without a final newline. The four diffs have the same logic as
  those of 2026.11.4: the voice diff also imports `findTelegramRequestAuthorityError` from
  the fetch chunk, and the reply diff uses the short local names. Against the 2026.11.11
  set, the fetch and the reply diff are derived anew (OpenClaw changed both modules around
  the patched statements, and the reply module's short names moved); the other three differ
  only in chunk names.
  `telegram-delivery-live-custody` and `telegram-notice-live-guard` are dropped: OpenClaw
  fixed that part of the hotfix itself (openclaw/openclaw#154417). There is no gateway path
  patch: 2026.11.13 carries openclaw/openclaw#190863 itself (d4c687ac8c97), so a
  capability-scoped path `/__openclaw__/cap/<cap>/<rest>` whose `<rest>` starts with a second
  slash or an encoded slash or backslash (`//`, `%2f`, `%5c`) is malformed and answered with
  400, as with 2026.11.4.
- `oc-patches/2026.11.11/`, the OpenClaw of `0.5.94-full7`, which some installations still
  update from; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.11.11 --build-arg NPM_BEFORE=2026-11-28T04:06:00Z`): the same five
  patches, with `tests/oc_patches/*_2026.11.11.test.mjs`.
- `oc-patches/2026.11.4/`, the OpenClaw of `0.5.94-full6`, which some installations still
  update from; kept for rollback and emergency builds (`--build-arg
  OPENCLAW_VERSION=2026.11.4 --build-arg NPM_BEFORE=2026-11-16T04:07:00Z`): the memory search
  half-life, the three parts of TG-20261023 and `telegram-reply-self-audio`. There the
  notice guard follows OpenClaw's own `expectedIntentId` and
  `hasActiveDirectPendingFinalDelivery` checks and applies only to calls without
  `expectedIntentId`, so OpenClaw's recovery hand-over sends the notice at once, as stock
  2026.11.4 does; that upstream guard ends at the custody release, before the reply is
  recorded as delivered, so both custody patches stay in that set. A rehearsal of the update
  from `0.5.94-full6` starts from the published, immutable
  `ghcr.io/nosdave/openclaw-assistant-aarch64:0.5.94-full6`, never from a build with this pin.
- `oc-patches/2026.10.4/`, the OpenClaw of `0.5.94-full1` … `0.5.94-full4`, the version
  users update from and a rollback returns to. It stays for rollback and emergency builds:
  `--build-arg OPENCLAW_VERSION=2026.10.4 --build-arg NPM_BEFORE=2026-10-16T00:30:00Z`
  gives an image of the current add-on with OpenClaw 2026.10.4 (the Dockerfile lists this
  earlier pin; the Brave plugin version follows, and the build checks that
  `@openclaw/codex` and `@openclaw/acpx` exist in that version). Such an image is not
  `0.5.94-full4`: it has this add-on's start script, migration gate, plugin update step and
  packages, and the 2026.10.4 set gained `telegram-reply-self-audio`. A rehearsal of the
  update from `0.5.94-full4` therefore starts from the published, immutable
  `ghcr.io/nosdave/openclaw-assistant-aarch64:0.5.94-full4` (or a build of commit
  `5d0aa95` on `main`), never from such a build.

The sets for 2026.10.10 (the rehearsal stand-in of the 2026.11.1 line) and 2026.11.1
(the target until 2026.11.3) were never shipped and were removed with `0.5.94-full5`,
together with their hotfix tests. The set for 2026.11.3 (the target of `0.5.94-full5`,
which no installation updated to: `0.5.94-full1` … `0.5.94-full4` go straight to
`0.5.94-full6`) was removed with `0.5.94-full6`, together with
`telegram_hotfix_2026.11.3.test.mjs`. The set for 2026.11.8 (the first target of
`0.5.94-full7`, never shipped) was removed with `0.5.94-full7`, together with
`telegram_hotfix_2026.11.8.test.mjs` and `gateway_capability_path_2026.11.8.test.mjs`;
`0.5.94-full7` kept 2026.10.4 and 2026.11.4 and added 2026.11.11. `0.5.94-full8` kept
those three and added 2026.11.13. `0.5.99-full1` keeps those four and adds 2026.12.3. The set for 2026.12.2 (the first target
of `0.5.99-full1`, never shipped) was removed with `0.5.99-full1`, together with
`telegram_hotfix_2026.12.2.test.mjs`, `gateway_capability_path_2026.12.2.test.mjs` and
`doctor_restore_env_refs_2026.12.2.test.mjs`. `0.5.99-full2` keeps those five and adds
2026.12.4, `0.5.99-full3` keeps those six and adds 2026.12.5, `0.5.99-full4` keeps those
seven and adds 2026.12.10 (2026.12.6 to 2026.12.9 were skipped and have no set; the set first
prepared for 2026.12.8 became the 2026.12.10 set), `0.5.99-full5` keeps those eight and adds
2026.12.14, and `0.5.99-full6` keeps those nine and adds 2026.12.16 (2026.12.15 was skipped). An image of another
OpenClaw version does not build.
Checks:
`OC_DIST_PATCH_REAL_PKG=<unpacked openclaw package> python3 -m unittest
tests.test_dist_patch` applies the shipped set to a copy (it picks
`oc-patches/<package version>/`), and in a container of the image
`OC_STOCK_DIST=<stock package>/dist node --test
tests/oc_patches/telegram_hotfix_2026.12.16.test.mjs` runs the hotfix tests (Node 24; outside
the image, `OC_DIST=<copy>/dist` points them at a package patched by `oc_dist_patch.py`
whose runtime dependencies resolve) and `node --test
tests/oc_patches/telegram_reply_self_audio.test.mjs` those of TG-20261112, `node --test
tests/oc_patches/gateway_capability_path_2026.12.16.test.mjs` those of the gateway path check,
and for an image built with 2026.11.11 or 2026.11.13
`node --test tests/oc_patches/doctor_restore_env_refs_<version>.test.mjs` those of the
doctor patch (the real `planConfigRepair` in a vm with synthetic stubs, plus a negative
control with the stock statement; against a stock package the patched-statement cases fail;
there is none for 2026.12.3 to 2026.12.16, which need no doctor patch)
(no runtime dependencies needed for these three, so `OC_DIST=<copy>/dist` works for any
unpacked package). Moving to the 2026.12 line changes the databases one-way (from 2026.11.11 and
2026.11.13: state 40 → 41, agent 42 → 43; from 2026.11.4: state 22 → 41, agent 27 → 43; from
2026.10.4: state 20 → 41, agent 24 → 43); 2026.12.3 → 2026.12.4 → 2026.12.5 keeps them, and 2026.12.10 (`0.5.99-full4`) moves them on to state 42, agent 47, which 2026.12.14 (`0.5.99-full5`) keeps; 2026.12.16 (`0.5.99-full6`) moves the agent schema on to 48
(state stays 42), which the gate of `0.5.99-full5` refuses as `newer-state`. The encrypted
Home Assistant backup stays the only rollback.

**Test build without publishing (maintainers).** The image workflow
(`.github/workflows/build-image.yaml`) publishes only from `main`. Started by hand on
another branch (**Actions → Build & Push OpenClaw image → Run workflow**, or
`gh workflow run build-image.yaml --ref <branch>`), its job `test-build` builds the same
Dockerfile for `linux/arm64` on the same native runner with the same build arguments,
so the dist patches and the build's checks run as for a release, but it pushes nothing
(no registry login, no package write, no tag).

**Release checklist (maintainers).**

- The CHANGELOG's `[Unreleased]` section gets its release label and
  `openclaw_assistant/config.yaml` gets the same `version`, in one commit. The new version
  must differ from the ones users update from (`0.5.99-full13`, `0.5.99-full12`, `0.5.99-full11`, `0.5.99-full10`, `0.5.99-full9`, `0.5.99-full8`, `0.5.99-full7`, `0.5.99-full6`, `0.5.99-full5`, `0.5.99-full4`, `0.5.99-full3`, `0.5.99-full2`, `0.5.99-full1`, `0.5.94-full8`, `0.5.94-full7`,
  `0.5.94-full6` and `0.5.94-full1` … `0.5.94-full4` for `0.5.99-full14`; `0.5.94-full5` was
  never installed): the
  gate's backup check accepts only an encrypted backup that holds the add-on version from
  before the update, so an image that still said `0.5.94-full4` would hold every update
  from `0.5.94-full4` with `ha-backup-missing`. `tests/test_release_version.py` checks that
  `config.yaml` stays at the last released label while the top section is `[Unreleased]`,
  and equals the top label (and differs from the one below it) once it is labelled.
- Before the release: a test build of the branch (above) and a host rehearsal of the
  update from the published image of the version most installations run (for
  `0.5.99-full14`: `ghcr.io/nosdave/openclaw-assistant-aarch64:0.5.99-full13`, not a build of
  this branch with the 2026.12.25 pin; for `0.5.99-full13` it was `0.5.99-full12`, for `0.5.99-full12` it was `0.5.99-full11`, for `0.5.99-full11` it was `0.5.99-full10`, for `0.5.99-full10` it was `0.5.99-full9`, for `0.5.99-full9` it was `0.5.99-full8`, for `0.5.99-full8` it was `0.5.99-full7`, for `0.5.99-full7` it was `0.5.99-full6`, for `0.5.99-full6`
  `0.5.99-full5`, for `0.5.99-full5` it was `0.5.99-full4`, for `0.5.99-full4` it was `0.5.99-full3`, for `0.5.99-full3` it was `0.5.99-full2`, for `0.5.99-full2`
  `0.5.99-full1`, for `0.5.99-full1` `0.5.94-full8`) to the image
  as it will be released (OpenClaw 2026.12.27; the earlier rehearsals used 2026.10.10,
  2026.11.1, 2026.11.3, from `0.5.94-full4` 2026.11.4, then 2026.11.8, 2026.11.10,
  2026.11.11, 2026.11.13, 2026.12.2, 2026.12.3, 2026.12.4, 2026.12.5, 2026.12.8, 2026.12.10, 2026.12.11, 2026.12.14, 2026.12.16, 2026.12.17, 2026.12.18, 2026.12.19, 2026.12.21, 2026.12.24 and 2026.12.25), and of
  the update from the published images of the older versions that still update
  (`0.5.99-full6`, `0.5.99-full5`, `0.5.99-full4`, `0.5.99-full3`, `0.5.99-full2`, `0.5.99-full1`, `0.5.94-full8`, `0.5.94-full7`, `0.5.94-full6`). On the 2026.12 line check in particular that the first gateway
  start after the gate logs no `Migrated … in place from schema …` line and saves no
  `*.pre-startup-migration-*.bak` (nothing may be left for its own migration), what the
  gateway's plugin maintenance does about a minute after the start (its `npm view` calls,
  the plugin reload, the Telegram account restart), that `oc-health` and the session-lock
  cleanup find the gateway process (it has no `openclaw-gateway` title any more), the
  precheck lines for agents without a primary model and for the features that are on by
  default, and that no automation was paused by doctor's owner repair. From an older
  version check as before that the first gateway start leaves no `*.pre-<version>`
  file and no `.upgrade-*` folder, the exit codes of the doctor passes (the settled-exit
  watchdog), the default cron partition (the precheck forecast against the store keys the
  migration records), the heartbeat jobs doctor makes (one per agent), that doctor leaves
  your cron jobs on a configured key unbound, the update of `@openclaw/codex` from 2026.11.4
  (below the minimum 2026.11.5-beta.1 that 2026.11.10 and later load), the cold archives of chats
  older than 30 days, the doctor captures and pre-repair snapshots of the run (recorded,
  then deleted after `gate_cleanup_hours`), a second run's idempotency, disk space and time
  of the schema change (from 2026.11.4: state 22 → 41, agent 27 → 43), the Telegram hotfix tests and the
  gateway path tests in a container of the image, and the official plugin update to
  the bundled version. The
  checks of the 2026.11.4 rehearsal still apply: doctor's own cron account migration (the
  precheck's info and `WARN` lines
  against the jobs doctor binds and leaves, the pre-repair cron backup in the pass line,
  its deletion after `gate_cleanup_hours`), the gateway's cron warning at start for jobs
  on a configured key, the memory search and output cap lines of the precheck, the
  delegated changes lines (`tools.openclaw.autoApproveChanges`, `openclaw` in
  `tools.deny`; GHSA-pw3x-g8v8-fvj2), the official plugin update to 2026.11.4 and the
  Telegram hotfix tests in a container of the image.
- Patch sets: keep the set of the bundled OpenClaw and the one of the version users
  update from (for rollback and emergency builds); remove the sets of versions that were
  never shipped, with their hotfix tests and their entries in `tests/test_dist_patch.py`
  and `tests/oc_patches/telegram_reply_self_audio.test.mjs` (for `0.5.99-full6`: kept
  2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3, 2026.12.4, 2026.12.5, 2026.12.10 and 2026.12.14, added 2026.12.16; for `0.5.99-full5`: kept
  2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3, 2026.12.4, 2026.12.5 and 2026.12.10, added 2026.12.14; for `0.5.99-full4`: kept
  2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3, 2026.12.4 and 2026.12.5, added 2026.12.10; for `0.5.99-full3`: kept
  2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3 and 2026.12.4, added 2026.12.5; for
  `0.5.99-full2`: kept 2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13 and 2026.12.3, added
  2026.12.4; for `0.5.99-full1`: kept
  2026.10.4, 2026.11.4, 2026.11.11 and 2026.11.13, added 2026.12.3, removed 2026.12.2; for
  `0.5.94-full8`: kept
  2026.10.4, 2026.11.4 and 2026.11.11, added 2026.11.13; for `0.5.94-full7`: kept 2026.10.4
  and 2026.11.4, added 2026.11.11, removed 2026.11.8; for `0.5.94-full6`: kept
  2026.10.4 and 2026.11.4, removed 2026.11.3; for `0.5.94-full5`: kept 2026.10.4 and
  2026.11.3, removed 2026.10.10 and 2026.11.1).

### Backup

Home Assistant's built-in backup system automatically includes add-on configuration data (`/config/`). By default this covers the important user state: OpenClaw config, skills, workspace, keys, and tokens — without large optional toolchains.

**Use only encrypted Home Assistant backups, and keep them inside Home Assistant.**
Rule: no plaintext secrets in archives or backups; Home Assistant backups only in the
Home Assistant backup system and encrypted. The add-on's data holds tokens, OAuth
logins and API keys, so:

- turn encryption on for every backup location (**Settings → System → Backups**; keep
  the backup encryption key safe, a restore needs it);
- do not download backups or copy them to other machines, and do not copy `/config`
  paths elsewhere as a "manual backup";
- do not create unencrypted backups (`ha backups new` without `--password` creates one).

Before it changes the OpenClaw state, the migration gate checks for a recent encrypted
backup that contains this add-on and warns about unencrypted ones (see the
[runbook](#upgrading-to-openclaw-202610-0594-full1--the-migration-gate)). That backup
is the only rollback point: the add-on keeps no copy of its state outside the Home
Assistant backup system.

### What is excluded from backups (v0.5.90+)

The add-on tells the Supervisor to skip regenerable caches and tooling, so backups stay small no matter how your persistence options are set:

| Excluded | Why it is safe |
|---|---|
| `.node_global/` | npm/pnpm global installs — reinstallable |
| `.npm/` | npm download cache — rebuilt on demand |
| `.cache/` | tool caches (Chromium, build artifacts) — rebuilt on demand |
| `__pycache__/` | Python bytecode — regenerated automatically |
| `*.jsonl.lock` | stale session locks — never useful to restore |

Everything else is backed up: `openclaw.json`, config snapshots, skills, agent sessions, the `clawd` workspace, keys, secrets and TLS certificates. That includes OpenClaw 2026.10's doctor captures in `/config/.openclaw.update-captures/` (database copies from each doctor pass) and doctor's SQLite copies beside the databases (`*.pre-startup-migration-*.bak`, `.scoped.bak`, its pre-repair cron backups `state/openclaw.sqlite.doctor-cron-*.bak` and its pre-repair recovery directories `openclaw-*-recovery-*/`) until the add-on deletes them, `gate_cleanup_hours` after their gate run, likewise the gate's own plaintext copies of `openclaw.json` in `/config/.openclaw-upgrade/gate/runs/<run>/` (`config.*.json`, with the saved `models status` output), the gate's Skill Workshop exports in `/config/.openclaw-upgrade/gate/runs/<run>/skill-workshop/` (secrets redacted) until you delete them, and the plaintext 2026.7 archives in `/config/.openclaw/upgrade-backups/` until they are deleted after the 2026.10 migration (see [Automatic deletion](#automatic-deletion-gate_cleanup_hours)).

> **Important**: restoring a backup replaces `/config` wholesale, so excluded directories are **removed** by a restore rather than left in place. After restoring, reinstall any brew or global npm tools you depend on. Caches rebuild themselves.

### Persistence vs. backups

These are two different things, and since v0.5.90 they no longer trade off against each other:

- **Persistence** (`persist_node_global`, `persist_brew_tools`) controls whether tooling survives an **add-on rebuild**. Both default to `false`.
- **Backup exclusion** (above) controls whether it lands in a **Home Assistant backup**. Always on.

So you can safely enable persistence to stop losing `brew`/npm tools on every add-on update, without inflating your backups. The cost is that those tools are not restored from a backup — you reinstall them.

> **Fork note:** this fork does **not** exclude `.linuxbrew/`. `persist_brew_tools` defaults to `true` here, so brew-installed tools are part of the add-on's working state and are restored with a backup (at the cost of a larger backup).

### Migration note for older installs

If you used an older add-on version, you may already have legacy directories such as `/config/.node_global/` or `/config/.linuxbrew/` from previous persistent behavior. Since v0.5.90 these no longer count toward backup size, but they still occupy disk. The add-on warns about them at startup; remove them when you no longer need them:

```sh
rm -rf /config/.node_global /config/.linuxbrew
```

**To create a backup**: go to **Settings → System → Backups**, with encryption on (see above). There is no separate manual backup: do not copy `/config/.openclaw/`, `/config/clawd/`, `/config/keys/` or `/config/secrets/` out of Home Assistant; they hold secrets in plaintext.

### Factory reset

To reset the add-on to a clean state, remove the persistent data:

```sh
rm -rf /config/.openclaw /config/clawd /config/.node_global /config/.linuxbrew
```

Then restart the add-on. It will re-bootstrap a fresh configuration.

> **Warning**: This deletes all your OpenClaw configuration, skills, workspace data, and any optionally persisted tool installations. Back up first if needed.

---

## 10. Troubleshooting

### How to read add-on logs

Go to **Settings → Add-ons → OpenClaw Assistant → Log** tab. Logs show startup messages, errors, and service status.

### Port 48099 conflict (add-on page won't load)

**Symptom**: `bind() to 0.0.0.0:48099 failed (98: Address already in use)` in logs.

**Cause**: A stale nginx process from a previous run is still holding the port. This can happen after a crash or unclean restart.

**Fix**: Restart the add-on. The startup script automatically cleans up stale processes. If the problem persists, stop the add-on, wait 10 seconds, then start it again.

### Port 7681 conflict (terminal won't load)

**Symptom**: `lws_socket_bind: ERROR on binding fd to port 7681` in logs.

**Fix**: Either restart the add-on (stale process cleanup), or change `terminal_port` to a different value (e.g., `7682`).

### Direct access to port 48099 returns `403`

This is expected. Port `48099` is the internal backend for authenticated Home
Assistant Ingress and rejects direct LAN clients. Open the add-on page from the
Home Assistant UI instead; the landing page and terminal continue to work there.

### ERR_CONNECTION_REFUSED

**Symptom**: Browser shows connection refused when opening the Gateway Web UI.

**Checks**:
1. Is the gateway running? In the terminal: `oc-gateway status`
2. Is the bind mode correct? `openclaw config get gateway.bind` — must be `lan` for direct LAN access, or `loopback` if using `lan_https` mode
3. Is the port correct? `openclaw config get gateway.port`
4. Is the firewall blocking the port? Check your HA host firewall rules

### Gateway restart loop: `web_search provider is not available: brave`

**Symptom**: Logs repeat `Invalid config at /config/.openclaw/openclaw.json` and `tools.web.search.provider: web_search provider is not available: brave`.

**Cause**: The persisted OpenClaw config selects the Brave web search provider, but that provider plugin is not currently installed or enabled in the add-on runtime.

**Fix**: In v0.5.72+ the add-on clears that unavailable provider automatically during startup. On older versions, run this in the add-on terminal, then restart:

```sh
jq 'del(.tools.web.search.provider)' /config/.openclaw/openclaw.json > /tmp/openclaw.json && mv /tmp/openclaw.json /config/.openclaw/openclaw.json
```

### "disconnected (1008): control ui requires device identity"

**Symptom**: the Control UI connects, then drops with error 1008 mentioning device identity.

**Cause**: the browser has not been paired yet. Since the `2026.8.x` line every Control UI browser pairs once, on any origin — the old `dangerouslyDisableDeviceAuth` bypass is retired and inert.

**Fix**: approve the browser from the add-on terminal — see [Device pairing](#device-pairing-first-connection):

```sh
openclaw devices list
openclaw devices approve <requestId>
```

> Older versions of this documentation said the Control UI "requires HTTPS or localhost". That restriction was removed upstream: device identity is signed with pure-JS Ed25519 and no longer depends on a secure context. HTTPS remains recommended so your token is not sent in clear text.

### "disconnected (1008): origin not allowed"

**Symptom**: Gateway UI shows `origin not allowed (open the Control UI from the gateway host or allow it in gateway.controlUi.allowedOrigins)`.

**Cause**: OpenClaw v2026.2.21+ checks the browser's `Origin` header against an allow-list. When using the built-in HTTPS proxy (`lan_https`), the origin (`https://<ip>:<port>`) must be registered in `gateway.controlUi.allowedOrigins`.

**Fix**: In **v0.5.50+** defaults are configured automatically on startup. In **v0.5.54+**, the add-on now merges defaults with existing values and user extras.
1. Restart the add-on (the startup script detects LAN IP and updates origins).
2. If needed, set `gateway_additional_allowed_origins` in add-on configuration (comma-separated), then restart.
3. If the IP has changed since you last started, restart again — the cert and defaults are refreshed.
4. **Manual override** (advanced, from the add-on terminal):
   ```sh
   openclaw config set gateway.controlUi.allowedOrigins '["https://192.168.1.10:18789"]'
   ```
   Then restart the add-on to re-merge defaults + extras.

### "Device pairing required" when opening the Gateway Web UI

**Symptom**: the Gateway Dashboard shows **Device pairing required** with a request ID and will not connect.

**Cause**: expected on a browser's first connection. OpenClaw pairs each Control UI browser once.

**Fix**: in the add-on terminal (the gateway host *is* this container):

```sh
openclaw devices list
openclaw devices approve <requestId>
```

Then click **Connect** again. Full walkthrough: [Device pairing](#device-pairing-first-connection).

> **Fork note:** on the bundled OpenClaw `2026.7.x` the `controlui_disable_device_auth` option (default `true`) still skips pairing. From OpenClaw `2026.8.x` on, `gateway.controlUi.dangerouslyDisableDeviceAuth` is retired — it is inert, `openclaw doctor --fix` removes it, and the add-on strips it — so approving the device is then the only path.

### Gateway UI shows "Unauthorized"

**Fix**: Get the correct token and use it:

```sh
oc-config gateway-token
```

> **Note**: Since OpenClaw v2026.2.22+ `openclaw config get` redacts sensitive values (returns `openclaw_redacted`). Use `jq` to read the token directly from the config file.

Paste this token when the UI prompts for authentication, or append it to the URL: `http://<ip>:18789/?token=<your-token>`

### CLI shows unauthorized with `trusted_proxy_user_missing`

**Symptom**: In add-on terminal, commands that open direct gateway WebSocket (for example some `openclaw status`/gateway probes) fail with unauthorized and logs mention `trusted_proxy_user_missing`.

**Cause**: `gateway_auth_mode: trusted-proxy` expects identity headers from your reverse proxy. Direct local CLI connections are not proxied, so they may be rejected.

**What to do**:
- Keep `trusted-proxy` for browser traffic via your reverse proxy.
- For local terminal workflows that require direct gateway auth, temporarily switch to `gateway_auth_mode: token` (or run via proxy path that injects trusted headers), then switch back if needed.

### Terminal not visible

1. Check that `enable_terminal` is **true** in the add-on configuration
2. Check logs for `Starting web terminal (ttyd)` — if missing, the terminal is disabled
3. If you see a port conflict error, change `terminal_port` to a different value

### `web_fetch failed: fetch failed` / HTTP tool calls time out

**Symptom**: OpenClaw's `web_fetch` tool (or any outbound HTTP call from a skill) fails with `fetch failed`.

**Cause**: Node 22 uses `autoSelectFamily` which tries IPv6 first. Most HAOS VMs have IPv6 DNS resolution but no IPv6 egress, so connections time out before falling back to IPv4.

**Fix**: Ensure `force_ipv4_dns` is **true** (default since v0.5.51). If you upgraded from an older version, the option may still be set to `false` — change it to `true` in **Settings → Add-ons → OpenClaw Assistant → Configuration** and restart.

### Telegram network errors (`TypeError: fetch failed` / `getUpdates` fails)

If Telegram is configured but polling fails with network fetch errors:

1. In add-on terminal, test IPv4 vs IPv6 explicitly:
   ```sh
   curl -4 https://api.telegram.org/bot<token>/getMe
   curl -6 https://api.telegram.org/bot<token>/getMe
   ```
2. If IPv4 works but default/IPv6 fails, ensure add-on option `force_ipv4_dns` is `true` (default) and restart.
3. Keep `channels.telegram.network.autoSelectFamily: false` (default on Node 22).
4. If still failing, check host/VM IPv6 routing and DNS configuration.

### Telegram: the assistant takes its own voice message for yours

**Symptom**: after you replied to one of the assistant's voice messages (also by accident, for
example with a notification's quick reply), the assistant answers as if you had sent that voice
message: it comments on its own words as yours, or says your audio attachment could not be
analyzed.

**Cause**: stock OpenClaw adds the replied-to voice message to your message (still in
2026.12.16). The add-on's patch `telegram-reply-self-audio` keeps the bot's own
voice and audio out of your message; see "Telegram replies to the assistant's own voice messages
(hotfix TG-20261112)".

**Fix**: update to an image with that patch. Until then, send your message without the
reply (remove the quoted message before sending); your chat history stays as it is.

### Outbound proxy not applied

**Symptom**: External API/network calls still fail in restricted networks even after setting proxy.

**Checks**:
1. Set add-on option `http_proxy` with full URL format: `http://host:port` (example: `http://192.168.2.1:3128`).
2. Restart the add-on after changing configuration.
3. Check logs for `INFO: Outbound HTTP/HTTPS proxy enabled from add-on configuration.`
4. If you see `WARN: Invalid http_proxy value`, fix the URL format and restart.

When proxy is enabled, add-on startup also applies default bypass ranges via `NO_PROXY`/`no_proxy` for localhost and private network ranges.

### Skills disappearing after update

Built-in skills are synced to persistent storage on each startup. If skills are missing:

1. Check logs for `INFO: Synced built-in skills to persistent storage` — this confirms the sync ran
2. If you see `WARN: Built-in skills directory not found`, the OpenClaw installation may be corrupted. Try reinstalling the add-on.
3. User-installed skills (via dashboard) survive updates only when `persist_node_global` is enabled. With the default backup-friendly setting (`false`), they are ephemeral and may need to be reinstalled after an add-on rebuild.

### Homebrew errors / CPU compatibility

**Symptom**: `Homebrew's x86_64 support on Linux requires a CPU with SSSE3 support!`

**Cause**: Your CPU doesn't support SSSE3 instructions (required by Homebrew). Affects older Intel Atom, Celeron, or pre-2006 processors.

**Impact**: Skills that depend on Homebrew-installed CLI tools (e.g., `gemini`, `aider`) won't work. Core OpenClaw functionality is unaffected.

**Workarounds**:
- Use a machine with a newer CPU (Intel Core 2 or newer, ~2006+)
- Install the required CLI tools manually if possible
- Use alternative skills that don't require Homebrew dependencies

### "openclaw: command not found"

The OpenClaw binary should be installed at `/usr/lib/node_modules/openclaw/`. If this error appears:

1. Check the add-on logs for npm installation errors during build
2. Try restarting the add-on
3. If the problem persists, uninstall and reinstall the add-on

### Gateway won't start / config errors

**Symptom**: `ERROR: Failed to apply gateway settings` in logs.

**Fix**: First try rolling back to the last known-good config instead of starting over:

```sh
oc-config list
oc-config diff 1        # see what changed
oc-config restore 1     # then restart the add-on
```

If the config is genuinely corrupted beyond repair, reset it:

```sh
rm /config/.openclaw/openclaw.json
```

Restart the add-on — it will generate a fresh config. You'll need to run `openclaw onboard` again.

### A setting I configured keeps getting changed back

**Symptom**: A value in `openclaw.json` reverts every time the add-on restarts.

**Cause**: Settings the add-on manages from its own options are re-applied on every start — `gateway.bind`, `gateway.port`, `gateway.auth.mode`, `gateway.trustedProxies`, `gateway.controlUi.allowedOrigins` and `chatCompletions.enabled`.

**Fix**: Change those in **Settings → Add-ons → OpenClaw Assistant → Configuration**, not in `openclaw.json`. To see exactly what the add-on changed on the last start:

```sh
oc-config diff 1
```

### `proxy_attribution_required` / "Proxy client attribution is required"

**Symptom**: the gateway is running, but every request returns:

```json
{"error":{"message":"Proxy client attribution is required. Configure gateway.trustedProxies narrowly and make the proxy overwrite or safely rebuild forwarded client headers.","type":"proxy_attribution_required"}}
```

**Cause**: OpenClaw `2026.8.2+` rejects requests that carry forwarded identity headers (`X-Forwarded-For`, `X-Real-IP`, `Forwarded`) from a source that is not listed in `gateway.trustedProxies`. It fails closed rather than trusting a client-supplied IP.

**In `lan_https` mode** the add-on handles this automatically. Its HTTPS proxy
runs on loopback, so only the actual nginx hop (`127.0.0.1` / `::1`) needs to
be trusted. For LAN clients nginx overwrites the forwarded identity with the
address of its direct peer. For same-host clients (for example a Home Assistant
integration calling the add-on through the host address), it omits forwarded
identity headers so token authentication is not misclassified as proxy auth.

**In `lan_reverse_proxy` mode** (or `custom` with your own proxy), set `gateway_trusted_proxies` to the address your proxy connects *from* — not the address clients use:

```
gateway_trusted_proxies: "172.30.0.0/16"
```

Your proxy must also send a trustworthy `X-Forwarded-For`. In Nginx Proxy
Manager this is the default. In a hand-written single-hop nginx configuration,
overwrite any client-supplied chain with the address of nginx's direct peer:

```nginx
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
```

Do not append an untrusted incoming chain with `$proxy_add_x_forwarded_for`
unless every preceding proxy is known and validates or rebuilds that chain.

### The add-on is in HOLD after the OpenClaw 2026.10 update (migration gate)

**Symptom**: the add-on page and terminal work, OpenClaw does not, and the log ends
with `[gate] HOLD <code> in <phase>: …` followed by `[gate] next: …`.

**Cause**: the [migration gate](#upgrading-to-openclaw-202610-0594-full1--the-migration-gate)
stopped before or during the one-way migration because a check failed. Nothing
was written yet if the HOLD happened in `precheck`.

**Fix**:

```sh
oc-upgrade status      # reason, phase, whether state was already changed, next step
oc-upgrade log         # doctor output of the run (redacted)
```

Fix what the `next:` line says (for example free disk space or restore network
access), then `oc-upgrade retry` and restart the add-on. If the code is marked as
acceptable and you understand the consequence, `oc-upgrade retry --accept <code>`.
The codes of the backup check (`ha-backup-missing`, `ha-backup-unverified`) are
explained in [Backup HOLD codes](#backup-hold-codes), the codes added for the OpenClaw
2026.10.10 line (`orphan-agent-db`, `agent-db-held`, `sqlite-fk-violation`, the
`*-unimported` codes, `doctor-retired-warning`, `skill-workshop-export-failed`,
`config-heartbeat-hours`, `doctor-blocked`) in
[HOLD codes added for the OpenClaw 2026.10.10 line](#hold-codes-added-for-the-openclaw-20261010-line),
those of OpenClaw 2026.11.5 to 2026.12.3 (`doctor-cron-partition`, `pc-cron-partition`,
`doctor-config-unparsed`, `doctor-database-unresolved`, `startup-upgrade-unfinished`,
`startup-upgrade-leftover`, `startup-upgrade-pending`, `pc-startup-upgrade`,
`doctor-plugin-source-unprepared`) in
[HOLD codes added for OpenClaw 2026.11.5 to 2026.12.3](#hold-codes-added-for-openclaw-2026115-to-2026123).
If the HOLD happened after doctor started (`State: partially migrated`), either
retry forward or roll back with the backup
([Safe rollback](#safe-rollback-after-an-openclaw-database-upgrade)). Do not run
`openclaw doctor --fix` by hand — the wrapper refuses it; `oc-upgrade retry --doctor`
does the same with a backup check first.

Messages in the doctor log may advise `openclaw update repair`,
`openclaw plugins update <id>`, `openclaw doctor --fix` or (OpenClaw 2026.11.1 and later, in a
`fix:` hint) `openclaw config unset <key>`. In the add-on the wrapper refuses
`openclaw update` and a writing `doctor`, and during a HOLD everything but read-only
commands; use `oc-upgrade retry` (or `oc-upgrade retry --doctor`) instead, and edit
`openclaw.json` by hand for a configuration value.
Example: started without network access (`--accept no-network`) with the Codex
plugin from 2026.7, doctor cannot update it ("Official runtime plugin codex
2026.7.35 is incompatible …") and the gate holds with `doctor-plugin-load`; once npm
is reachable again, `oc-upgrade retry` and a restart finish the migration.
Accepting `no-network` is slow in any case: doctor retries each npm fetch for many
minutes (over 10 minutes per pass were seen) and a pass can run into its time budget
(`doctor-timeout`, one hour or more). Make the npm registry reachable instead where you
can.

### Log: `excluding USER.md from automatic memory context: memory provenance is untrusted`

**From OpenClaw 2026.12.21 (`0.5.99-full10`) this exclusion is gone**
(openclaw/openclaw#225963): OpenClaw no longer keeps the trust record, no longer leaves a file
out of the automatic context and has no `core/doctor/memory-provenance` check. A `MEMORY.md` or
`USER.md` that an earlier version excluded is loaded into every new session again after the
update, with whatever text it holds; access rules, the sandbox and tool permissions still apply.
Review both files (and `users/<profile>/USER.md`) before you update, and keep the `AGENTS.md` rule
under **Prevention** below: it is now the only thing that keeps text from web results out of
these files. The rest of this section applies to `0.5.99-full9` and earlier.

**Symptom**: OpenClaw's log shows this line (or the same for `MEMORY.md`), once per file after
each gateway start, and the assistant no longer seems to know what these files say. From
OpenClaw 2026.11.10 the end of a gate run repeats doctor's finding (`WARN [gate] doctor:
USER.md … is not loaded into the agent's context automatically …`).

**Cause**: OpenClaw keeps a trust record for `MEMORY.md` and `USER.md` in the workspace
root (and `users/<profile>/USER.md`): the hash, time and session of the last write through
its file tools (`write`, `edit`, `apply_patch`). The record becomes `untrusted` when that
write came from a turn that was not the owner's, from a turn that had web results before it
(search, fetch, browser; until the next user message), or after the file was changed
outside these tools (a shell command, an editor, a restore) and then written by a tool
again. Later tool writes keep it `untrusted`. Such a file is left out of the automatic
context; it stays readable through the memory tools and as a file. `AGENTS.md`, `SOUL.md`
and the other workspace files are not affected, and a file without a record counts as
trusted. This rule is older than the log line: OpenClaw has applied it since August 2026
(openclaw/openclaw#127469), and 2026.11.4 applied it without saying so. The warning and doctor's check
`core/doctor/memory-provenance` came with 2026.11.10; the update did not cause the
exclusion.

**Fix**: there is no command that marks a file as trusted again, and doctor only reports.
`openclaw doctor --lint` (allowed in the add-on, read-only) prints the finding as JSON
(`"checkId":"core/doctor/memory-provenance"`, with the time and session of the last recorded
write; that is the latest write, not necessarily the one that caused it); the gate's doctor
log (`oc-upgrade log`) has it too. Review the file's content first: the record says that it
may hold text from web results or from someone else. OpenClaw removes the record only when
the file is deleted through `apply_patch` while its content still matches the recorded
hash. In a rehearsal with OpenClaw 2026.11.11 this sequence, in one turn of your own chat
and without a web search in that turn, made the file trusted again: the assistant
overwrites the file with `write` (the whole, unchanged content), deletes it with
`apply_patch` (Delete File) and creates it again with `write` (the same content).
Afterwards `openclaw doctor --lint` no longer lists the finding, and the log line no longer
appears after the next gateway start. The first `write` is needed when the file was changed
outside OpenClaw's tools since its last tool write; without it the record stays. Deleting
and recreating the file with a shell command does not remove the record either. Keep a
copy of the file and compare it afterwards: the assistant has to write the content back
word for word. To keep the exclusion from coming back, let the assistant update these
files only in your own chat, not in a turn in which it has searched the web, and not from
sessions that other systems start (for example a Home Assistant automation that sends the
assistant a message).

**Prevention**: two settings keep a chat write trusted. First, a command owner: without
`commands.ownerAllowFrom` no chat turn counts as the owner's, so every write from a chat makes
the file untrusted (from `0.5.99-full4` the gate warns about this and names the command; see
"Command owner" in the OpenClaw 2026.12.10 section). Second, a standing rule for the assistant
in its `AGENTS.md`, because the web-results condition lasts until your next message and the
assistant cannot see it. For example:

```
Write MEMORY.md and USER.md only in a turn of my own chat in which you have not used web
search, web fetch or the browser and have not read mail or other outside content. If such a
turn produced something worth remembering, say so and ask me to confirm it in a new message;
write it then, before any other tool use.
```

A write that comes later in the same turn as a web search still counts as tainted, even when
its text has nothing to do with the search.

### Log: `cron: automation has no recorded inference account; run openclaw doctor --fix …`

**Not with the bundled OpenClaw 2026.12.16** (`0.5.99-full6`; nor with 2026.12.14 in `0.5.99-full5` or 2026.12.10 in `0.5.99-full4`): 2026.12.9 removed this warning
with the recorded inference accounts. What follows applies to OpenClaw 2026.11.2 to 2026.12.8.

**Symptom**: from OpenClaw 2026.11.2 to 2026.12.8 OpenClaw's own
log shows this warning for cron jobs at every gateway start, and again after a
configuration reload that restarts cron. It is in OpenClaw's file log, which `openclaw
logs` (in the add-on terminal) and the Control UI's Logs page show, not in the add-on
log in Home Assistant (the gateway does not print it to its console).

**Cause**: the job (enabled or not) has no recorded inference account. With
2026.12.8 (as with 2026.12.3 to 2026.12.5, 2026.11.11 and 2026.11.13) the warning names only a job whose own model's first credential is no
configured key: a stored login, AWS SDK credentials, or a key variable that is missing for
the gateway (a `gateway_env_vars` entry such as `OPENAI_API_KEY` or `GEMINI_API_KEY`, for a
provider without a key in `models.providers`). From 2026.11.13 that includes a saved
system-event job (a reminder that posts into a session) whose session model is on a stored
login and which doctor left without an account, and an unbound job on the Codex runtime
with a stored profile. Jobs on a key in `models.providers.<p>.apiKey`
(for example after the gate's `auth: "api-key"` fixup) or in a set variable get none. With
2026.11.4 it also named those jobs, which is expected and harmless: OpenClaw's doctor
leaves such jobs unbound on purpose, and their own model runs on that key. The end of the
gate run and `oc-upgrade status` list the jobs on a key from the environment in one info
line (with 2026.11.4 also the jobs on a configured key): the gate cannot check whether the
variable is set for the gateway, and without it the job has no credential and fails when
it runs. From 2026.11.10 the check stops after 5 s in all (`cron: startup inference
diagnostics reached their time budget; N jobs were not checked …`).

**Fix**: for a job on a key from the environment, check that its `gateway_env_vars` entry
is set, then restart the add-on. `openclaw doctor --lint` (allowed in the add-on) checks
every job. Do not run `openclaw doctor --fix` (the wrapper refuses it); `oc-upgrade retry
--doctor`, its add-on equivalent, would not record an account for jobs on a key either. A
job on a stored login, or one that stops at a fallback on a stored login, is reported by
the gate with a `WARN` line and what to do; a saved system-event job doctor left without
an account is listed in an info line at the end of the gate run and in `oc-upgrade status`,
with the command that records it (`openclaw automations edit <id> --model '<the session's
model>@<profile id>'`); see
[Cron jobs without a recorded inference account](#cron-jobs-without-a-recorded-inference-account-openclaw-20261010).

If such a fallback is an `openai/…` model on the Codex runtime (the gate's line says
`runs on the Codex runtime`), OpenClaw's log can show `model fallback decision:
decision=candidate_failed … candidate=openai/… next=…` with `detail=workspace routing
discovery failed` (without network), and then the next fallback being tried or refused:
Codex looks up the account with the stored login before OpenClaw refuses the model, and
a failed lookup counts as an ordinary failure of that fallback. With network the lookup
is expected to work, and OpenClaw then stops at that fallback.

### `openclaw update cleanup` lists doctor's SQLite copies as `protected` or `blocked`

**Symptom**: `openclaw update cleanup --dry-run` lists files named
`<database>.pre-startup-migration-<id>.bak` or `….scoped.bak` that no longer exist, as
`protected: <path> (<n> bytes; awaiting-later-completed-update)`, `protected: <path> (<n>
bytes; incomplete-recovery-operation)`, `protected: <path> (<n> bytes;
unsupported-target-ownership)` or `blocked: <path> (<n> bytes;
unexpectedly-missing-artifact)`. The byte counts are the sizes the copies had. With `--yes`,
a `blocked` line makes the command end with exit code 1 after it removed everything else it
could. In the add-on you only see this when you run OpenClaw's own entry directly (for
example with support) or after moving the state to a plain OpenClaw install: the add-on's
wrapper refuses `openclaw update`.

**Cause**: before it migrates a database, doctor records its copy in OpenClaw's recovery
records (`/config/.openclaw/session-sqlite-migration-runs/startup-migration-<id>.json`). The
add-on deletes the copies of a gate run `gate_cleanup_hours` after the run ([Doctor's SQLite
copies](#automatic-deletion-gate_cleanup_hours)) and leaves OpenClaw's records unchanged,
so OpenClaw still expects the files. Which line you see depends on OpenClaw's own
bookkeeping and on where the state is:
- `incomplete-recovery-operation` when doctor never completed that record. It stays, also
  after a later OpenClaw update, until a doctor run completes the record.
- For a completed record, `awaiting-later-completed-update` as long as OpenClaw has
  recorded no successful `openclaw update` after the migration (always the case in the
  add-on), and `blocked … unexpectedly-missing-artifact` once a later OpenClaw update has
  completed.
- `unsupported-target-ownership` once the state is no longer at `/config/.openclaw` (for
  example after moving it to a plain OpenClaw install), because the records name
  `/config/.openclaw` paths. This also applies to copies the add-on did not delete.

**Fix**: none needed. The gateway and `openclaw doctor --fix` do not depend on these lines,
and the encrypted Home Assistant backup is the rollback point. Outside the add-on,
OpenClaw's `openclaw doctor --session-sqlite recover`, which the add-on's wrapper refuses,
reports `recover_manifest_missing` ("No failed session SQLite migration manifest found.")
and ends with exit code 1 when there is nothing to recover and such a line is `blocked` or
`unsupported-target-ownership`. Do not recreate the files. Do not edit the record files by
hand: OpenClaw cannot read an edited record. It then lists that record as `blocked …
unreadable-manifest` and every other recorded file it could remove as `blocked …
unreadable-recovery-dependencies`, so `--yes` removes none of them (only update captures)
and exits 1, and doctor's session import becomes more cautious. Do not delete them either:
a copy that a deleted record still names is then listed as `protected …
unmanifested-recovery-original`, and OpenClaw can no longer remove it. The cleanup log
(`[cleanup] run …: deleted …`) and the run's `cleanup.json` (with each deleted copy's file
identity) show what the add-on deleted and when. `oc-upgrade status` shows the time of
deletion for the current run; `oc-upgrade cleanup` lists only what is still to be deleted.
Doctor's captures in `/config/.openclaw.update-captures/`, its pre-repair cron backups and
its recovery directories leave no such entries.

### Gateway exited with code 78

**Symptom**: after a successful migration the gateway stopped with exit code 78
and the add-on is in HOLD (`exit78`) instead of restarting in a loop.

**Cause**: OpenClaw 2026.9+ refuses to start when the configuration is invalid,
the state needs a migration, or another gateway holds the lock.

**Fix**: `oc-upgrade status` shows which case the add-on found: "needs
migration", "newer state", or "configuration, lock or gateway.mode problem" (the
last one is not narrowed down further). For a configuration problem run
`openclaw config validate` (allowed in HOLD), fix the reported key, then
`oc-upgrade retry` and restart. If the state needs a migration, `oc-upgrade retry`
runs a maintenance gate (backup check, doctor twice, checks); a 2026.7 state gets the full migration gate instead. "Newer state" means a backup that matches this add-on
version has to be restored. With OpenClaw 2026.11.10 and later the HOLD text also names what the
gateway start would upgrade itself, if anything, and the gateway's own lines on
it ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)).
The gateway's own log is `/tmp/openclaw/openclaw-<date>.log`.

With the bundled OpenClaw 2026.12.16 a gateway start migrates a database below the bundled
schema on the live files, and exit code 78 is also how such a start ends when one of its
steps fails. Its lines in the add-on log say which: `State migration to <build> stopped: ….
Free disk space, keep the recovery files in <state dir>, and start the Gateway again.`
(disk full or an I/O error; the steps made before it stay), `The config is invalid (…). Run
openclaw config validate before retrying the update.`, or the error of the migration step
that failed. After a clean gate run nothing is left for that start to migrate, so this
case needs a state that changed outside the gate (for example an agent folder restored
from an older backup). Free space or fix the configuration, then `oc-upgrade retry` and
restart; `oc-upgrade retry --doctor` lets the gate's doctor migrate what is left, with the
backup check.

> On OpenClaw 2026.7 (up to `0.5.93-full2`) a gateway that cannot start is
> restarted with a backoff (2 s doubling to 60 s); the terminal, landing page and
> Ingress remain usable.

### Safe rollback after an OpenClaw database upgrade

OpenClaw database migrations are one-way: 2026.7 cannot open a 2026.10 state,
2026.10.4 cannot open a state that 2026.11.3 or 2026.11.4 migrated (state 22, agent 27),
2026.11.4 cannot open a state that 2026.11.11 or 2026.11.13 migrated (state 40, agent 42),
2026.11.13 cannot open a state that 2026.12.3, 2026.12.4 or 2026.12.5 migrated (state 41, agent 43: `uses newer
schema version 41; this build supports 40`), and 2026.12.5 and older cannot open a state
that 2026.12.10 or 2026.12.14 migrated (state 42, agent 47). The add-on's gate up to `0.5.99-full5`
(OpenClaw 2026.12.14) holds with `newer-state` on a state that 2026.12.15 or 2026.12.16 migrated
(agent 48), and OpenClaw 2026.12.14 itself refuses to start its gateway on a config that
2026.12.16 wrote.
The only rollback point is **the encrypted Home Assistant backup** you made with the
add-on stopped, right before updating (`oc-upgrade status` shows the one the gate
checked under "HA backup checked"). Restoring the add-on from it brings back both the
previous add-on version and its `/config` data:

1. Stop the add-on.
2. In **Settings → System → Backups**, restore only the add-on from that backup (you
   need the backup encryption key).
3. Check that the add-on page shows **the add-on version you updated from**, then start
   it. The log must show that version's OpenClaw: `0.5.99-full5` →
   `OpenClaw runtime version: 2026.12.14`; `0.5.99-full4` → `2026.12.10`; `0.5.99-full3` →
   `2026.12.5`; `0.5.99-full2` → `2026.12.4`; `0.5.99-full1` →
   `OpenClaw runtime version: 2026.12.3`; `0.5.94-full8` →
   `OpenClaw runtime version: 2026.11.13`; `0.5.94-full7` → `2026.11.11`; `0.5.94-full6` →
   `OpenClaw runtime version: 2026.11.4`; `0.5.94-full1` to `0.5.94-full4` →
   `OpenClaw runtime version: 2026.10.4`; `0.5.93-full2` →
   `OpenClaw runtime version: 2026.7.35` (then a Codex/ChatGPT login may have to be
   repeated, because 2026.10 refreshes tokens).

Work created after the backup is not present after a rollback, and Telegram messages
that the newer OpenClaw already processed are not delivered again. The `<file>.pre-<version>`
files that a gateway start of 2026.11.10 to 2026.11.13 can leave after its own state upgrade are no
rollback point either: never copy one over a live file. The same goes for the
`openclaw.sqlite.pre-startup-migration-<uuid>.bak` a gateway start of 2026.12 can save before
a cron repair ([State upgrade at gateway start](#state-upgrade-at-gateway-start-openclaw-20261110-and-later)).
Do not download the backup or
copy it, or `/config` paths, elsewhere as a second rollback point: the add-on needs
none.

Before 2026.8 runtimes start for the first time, the add-on also keeps a compressed
archive under `/config/.openclaw/upgrade-backups/` (the three newest are kept). Those
2026.7 archives are **not encrypted** (`oc-upgrade status` marks them `PLAINTEXT`) and
are not a rollback point for the 2026.10 update: the add-on deletes them
`gate_cleanup_hours` after the 2026.10 migration completed, and the gate archives and
rehearsal exports of earlier add-on versions in `/share` after their own time (see
[Automatic deletion](#automatic-deletion-gate_cleanup_hours)).

### HOLD: "Persistent OpenClaw state is newer than the bundled runtime"

**Symptom**: the add-on starts, the add-on page and terminal work, but OpenClaw
does not, and the log shows `HOLD — OpenClaw will NOT be started`.

**Cause**: the data under `/config/.openclaw` was written by a newer OpenClaw than
the one in this add-on image — typically after a Home Assistant restore brought
back an older add-on version without its matching data (or the reverse). An
older OpenClaw cannot open databases a newer one has migrated, and starting it
anyway can damage them. Earlier add-on versions silently `npm install`ed the
newer OpenClaw in this case. The add-on now holds instead: OpenClaw is not
started, and its config, databases, sessions and plugins are not modified (only
the built-in skill files are refreshed from the image, as on every start). The
same hold applies when the OpenClaw inside the container no longer matches the
version pinned in the image.

**Fix**: run `oc-upgrade status` to see what was detected, then restore the Home
Assistant backup that matches this add-on version (or update the add-on to the
version that wrote the data). Do not start OpenClaw by hand on that state.

### `JavaScript heap out of memory` / gateway restart loop on a Raspberry Pi

**Symptom**: The gateway restarts repeatedly; the log shows heap allocation failures, or the whole add-on is killed.

**Cause**: The workload exceeds the Node heap budget for the active [resource profile](#8a-resource-profiles), or the device is genuinely out of RAM.

**Fix**:
1. Check what profile is active — it is printed at startup and shown on the landing page.
2. If the device has headroom, move `resource_profile` up one step (`low` → `balanced`).
3. If it does not, reduce the load: `openclaw config set browser.enabled false`, and switch local embeddings to a remote provider.
4. Watch `sensor.openclaw_gateway_memory` over time (see [Health sensors](#6g-home-assistant-health-sensors)) to see whether you are near the ceiling.

### Health sensors do not appear in Home Assistant

**Symptom**: `ha_health_sensors` is on, but no `sensor.openclaw_*` entities exist.

**Checks**:
0. If your Home Assistant serves **HTTPS**, plain-HTTP probes fail with `HTTP 000` (curl reports *Empty reply from server*). Auto-detection tries `https` first from v0.5.90; if Home Assistant is on a non-default port or host, set `ha_base_url` explicitly.
1. Confirm `homeassistant_token` is set — the log says so at startup if it is missing.
2. Verify the data collection works at all (this needs no token):
   ```sh
   oc-health show
   ```
3. Diagnose credentials and connectivity in one step:
   ```sh
   oc-health check
   ```
   It reports which endpoint was chosen, whether the token is present, and the result of a live probe.
4. Try one real publish and read the error:
   ```sh
   oc-health once
   ```
   `HTTP 401` means the token is invalid or expired — create a new long-lived token in your Home Assistant profile → **Security**. `HTTP 000` means Home Assistant could not be reached at all.
5. Remember these entities are created via the REST API, so they disappear on a Home Assistant restart and come back at the next update interval (up to `ha_health_interval` seconds).

### Disk space running low / "no space left on device"

**Symptom**: Build or startup fails, or the landing page shows a red disk-usage indicator.

**Cause**: Old Docker images and container layers accumulate on the host. Each add-on rebuild (~1–2 GB) keeps the previous image until pruned.

**Fix (from inside the add-on)**:
1. Open the terminal and run `oc-cleanup` to clear npm/pnpm caches, pycache, and temp files.

**Fix (from the host)** — you need a **root shell on the HAOS host**, not the `ha` CLI
(the `ha docker` command does **not** support `prune`):

*Option A — Advanced SSH & Web Terminal add-on (easiest):*
1. Install the **Advanced SSH & Web Terminal** add-on from the HA store.
2. In its Configuration, **disable Protection Mode** (required for host-level access).
3. Open the terminal and run:
   ```sh
   docker image prune -a       # remove all unused images
   docker builder prune -a      # remove build cache
   ```

*Option B — HAOS debug console (VirtualBox / physical):*
1. On the HAOS console (keyboard/VirtualBox window), type `login` to get a root shell.
2. Run the same `docker image prune -a` and `docker builder prune -a` commands.

> **Note:** The `ha docker` CLI (shown by `ha docker --help`) only exposes `info`,
> `options`, and `registries` — it cannot prune images. You must use the raw `docker`
> command from a host root shell.

**Prevention**: If running HAOS in VirtualBox, resize the VDI to at least 64 GB:
```
VBoxManage modifymedium disk haos.vdi --resize 64000
```

---

## 11. FAQ

**Does this work on Raspberry Pi?**
Yes. The add-on supports aarch64 (Raspberry Pi 4/5) and armv7 (Raspberry Pi 3). Note that Homebrew may not work on all ARM devices, but core functionality is unaffected.

**Can I run multiple agents?**
OpenClaw supports multiple agent profiles. Configure them via `openclaw configure` or by editing `/config/.openclaw/openclaw.json`. The gateway serves all configured agents.

**Can I use a remote gateway?**
Yes. Set `gateway_mode` to `remote` and set `gateway_remote_url` in add-on configuration. The add-on syncs it into OpenClaw config automatically. See [Remote Gateway Mode](#6b-remote-gateway-mode).

**How do I change the AI model or provider?**
Run `openclaw configure` in the terminal to reconfigure your AI providers, or edit `/config/.openclaw/openclaw.json` directly. You can use OpenAI, Google (Gemini), Anthropic (Claude), local models, and more.

**Can other devices on my network use the OpenClaw API?**
Yes. Set `access_mode` to `lan_https` (recommended) or `lan_reverse_proxy`. Any device on your network can connect to `https://<ha-ip>:18789`. Use the gateway token for authentication. This also enables the [Assist pipeline integration](#6c-assist-pipeline-integration-openai-api) from other HA instances or standalone OpenClaw integrations.

**Where is my data stored on the host?**
The add-on's `/config/` directory maps to `/addon_configs/<slug>/` on the Home Assistant host. This is included in HA backups automatically.

The add-on also mounts Home Assistant `/share` and `/media` as writable paths inside the container (`/share`, `/media`) for file access workflows. These are separate from OpenClaw's default persistent workspace under `/config`.
