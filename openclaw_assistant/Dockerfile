ARG BUILD_FROM
FROM ${BUILD_FROM}

# Base image is Debian Bookworm (glibc). This avoids musl-related native module issues
# that occur on Alpine (e.g. clipboard, node-llama-cpp).

# Install base packages (without nodejs/npm - we'll get Node 24 from NodeSource)
# build-essential provides gcc/cc needed by Homebrew for OpenClaw's brew-managed dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    git \
    openssh-client \
    ca-certificates \
    tzdata \
    jq \
    curl \
    tar \
    xz-utils \
    file \
    python3 \
    cmake \
    nginx \
    gnupg \
    build-essential \
    sudo \
    vim \
    nano \
    fd-find \
    ripgrep \
    rsync \
    bat \
    less \
    openssl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js 24 LTS from NodeSource.
# OpenClaw's package.json engines: >=24.16.0 <25 || >=26.1.0 for 2026.10.4 and
# again from 2026.10.10 (also 2026.11.1, 2026.11.3, 2026.11.4, 2026.11.10 to 2026.11.13 and 2026.12.2 to 2026.12.27), which only
# recommends the security releases below (openclaw/openclaw#186589); 2026.10.6 to 2026.10.9
# required them.
# On an older Node OpenClaw refuses to run or tries to install another Node.
# The image requires >=24.24.0 <25 || >=26.15.1, the security floor OpenClaw 2026.12.27 recommends (unchanged from 2026.12.16)
# (node-version.mjs NODE_SECURITY_RELEASE_FLOORS; below it every CLI run prints "openclaw: SECURITY
# WARNING: Node.js <v> is below the recommended security patch level"): the December 9, 2026 Node
# security releases (24.24.0, 26.15.0; 26.15.1 also fixes the JSON.parse memory corruption
# CVE-2026-143945 of the 26.x line). They include the October 2026 releases (>=24.22.1, >=26.12.1),
# which reject TLS chains signed with the compromised certificate keys and are the remedy OpenClaw
# 2026.10.10 to 2026.12.27 name when Node's SQLite fails its WAL-safety check (node-sqlite.mjs is
# unchanged from 2026.11.3 to 2026.11.4, and from 2026.11.5 its probe is in node-sqlite-capabilities.mjs
# behind the same exports; 2026.11.10 to 2026.12.27 have the same two files). From 2026.11.10 OpenClaw
# also checks the release floors on every start (openclaw.mjs:68, :69 in 2026.12.16, unchanged from
# 2026.12.2; :67, :79 in 2026.12.17, openclaw.mjs unchanged in 2026.12.18 to 2026.12.24, its Node checks also in 2026.12.25, and again unchanged in 2026.12.27): below them it reuses a patched Node it finds installed, but never downloads one. That
# never happens on this image. NodeSource's node_24.x repository installs the newest 24.x.
# Use explicit keyring + apt source instead of setup_24.x pipe script for deterministic builds.
RUN mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && chmod 644 /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_24.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && NODE_VERSION="$(node -v)" \
    && echo "$NODE_VERSION" \
    && node -e 'const[a,b,c]=process.versions.node.split(".").map(Number);if(!((a===24&&b>=24)||(a===26&&(b>15||b===15&&c>=1))||a>26)){console.error("Node "+process.versions.node+" does not satisfy >=24.24.0 <25 || >=26.15.1");process.exit(1)}' \
    && rm -f /etc/apt/sources.list.d/nodesource.list /etc/apt/keyrings/nodesource.gpg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install ttyd (web terminal) - not in Debian repos, download binary
# Docker TARGETARCH: amd64, arm64, arm/v7 → ttyd filenames: x86_64, aarch64, armhf
ARG TARGETARCH
RUN ARCH=$(echo ${TARGETARCH:-$(dpkg --print-architecture)} | sed 's|arm64|aarch64|;s|arm/v7|armhf|;s|armv7|armhf|;s|amd64|x86_64|') \
    && echo "Downloading ttyd for arch: ${ARCH}" \
    && curl -fsSL "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.${ARCH}" -o /usr/local/bin/ttyd \
    && chmod +x /usr/local/bin/ttyd

RUN node -v && npm -v

# Install pnpm globally (required by some OpenClaw skills like clawhub)
RUN npm install -g pnpm && pnpm -v

# Install Chromium for website automation tasks
# Includes necessary dependencies for headless browser operation
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    chromium-driver \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# FFmpeg (Debian package; ffprobe exists only in it). OpenClaw runs ffmpeg/ffprobe
# only from trusted system directories (/usr/bin, /bin, /usr/sbin, /sbin,
# /usr/local/bin), never from PATH or Homebrew. Uses: duration of Telegram voice and
# audio uploads (ffprobe, OpenClaw 2026.10.10+; without it Telegram can show 0:00),
# video dimensions for Telegram video sends (ffprobe), Control UI playback
# conversion, video understanding and the Opus voice-note conversion of Google
# (Gemini) and MiniMax TTS replies (ffmpeg; already in 2026.10.4). Without it these
# are skipped, or OpenClaw falls back to the next TTS provider (with ffmpeg, a
# Google/MiniMax TTS setup answers Telegram voice replies with that provider).
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && test -x /usr/bin/ffmpeg && test -x /usr/bin/ffprobe \
    && ffprobe -hide_banner -version | head -n 1

# Install Homebrew (Linuxbrew) for OpenClaw skill dependencies
# Homebrew is optional - some skills need CLI tools like gemini, aider, etc.
# NOTE: Homebrew requires CPU with SSSE3 support (Intel Core 2 or newer, ~2006+)
# If installation fails (e.g., older CPUs), the add-on will still work but some skills may not install
ENV HOMEBREW_NO_AUTO_UPDATE=1 \
    HOMEBREW_NO_INSTALL_CLEANUP=1 \
    HOMEBREW_NO_ANALYTICS=1

RUN useradd -m -s /bin/bash linuxbrew \
    && mkdir -p /home/linuxbrew/.linuxbrew \
    && chown -R linuxbrew:linuxbrew /home/linuxbrew

USER linuxbrew
RUN /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || \
    (echo "WARNING: Homebrew installation failed (likely unsupported CPU - requires SSSE3). Some skills may not work." && exit 0)
RUN if [ -d /home/linuxbrew/.linuxbrew/Homebrew ]; then \
    cd /home/linuxbrew/.linuxbrew/Homebrew && \
    git config --global --add safe.directory /home/linuxbrew/.linuxbrew/Homebrew && \
    /home/linuxbrew/.linuxbrew/bin/brew update --force || true; \
    fi
USER root

# Add Homebrew to PATH for all users (wrapper comes first to intercept root calls)
# PATH is set even if brew failed - wrapper will handle missing brew gracefully
ENV PATH="/usr/local/bin:/home/linuxbrew/.linuxbrew/bin:/home/linuxbrew/.linuxbrew/sbin:${PATH}"

# Copy brew wrapper that allows root to run brew by delegating to linuxbrew user
COPY brew-wrapper.sh /usr/local/bin/brew
RUN chmod +x /usr/local/bin/brew

# Verify brew is available and install gcc (needed for compiling some brew packages)
# Skip if brew installation failed
USER linuxbrew
RUN if [ -x /home/linuxbrew/.linuxbrew/bin/brew ]; then \
    /home/linuxbrew/.linuxbrew/bin/brew --version && \
    /home/linuxbrew/.linuxbrew/bin/brew install gcc || true; \
    else \
    echo "Skipping gcc installation - Homebrew not available"; \
    fi
USER root

# Install OpenClaw globally.
# Bundle node-llama-cpp so the default local memory/embeddings provider works
# in HAOS without requiring manual npm installs in /usr/lib.
# Bundle mcporter so Home Assistant MCP auto-configuration works out of the box.
# The image now ships Node 24, so use the current mcporter line.
#
# Version pins — bump them together (and re-verify the migration gate's
# assumptions against the new dist, see the Stage B notes); OPENCLAW_VERSION needs
# oc-patches/<version>/ (below), tests/oc_patches/telegram_hotfix_<version>.test.mjs,
# tests/oc_patches/gateway_capability_path_<version>.test.mjs and, while the doctor patch is
# needed, tests/oc_patches/doctor_restore_env_refs_<version>.test.mjs:
#   OPENCLAW_VERSION      the bundled OpenClaw (the migration gate migrates the
#                         persistent state to it, one-way). The official
#                         @openclaw/codex and @openclaw/acpx plugins move with it
#                         (CalVer lockstep); the build checks that both exist at
#                         this version.
#   BRAVE_PLUGIN_VERSION  @openclaw/brave-plugin, CalVer lockstep with OpenClaw
#                         (defaults to OPENCLAW_VERSION; pass it only when no
#                         plugin of that version exists); recorded in the image
#                         for run.sh (installed at runtime into the persistent
#                         state, so it cannot be baked in).
#   NPM_BEFORE            npm resolves every dependency as of this UTC time.
#                         openclaw ships no npm-shrinkwrap.json, so this limits
#                         dependency drift between rebuilds. Must be after the
#                         publish times of the pins (openclaw@2026.12.27,
#                         2027-01-01T15:34:50.140Z, its newest exact dependency
#                         @openclaw/ai@2026.12.27 2027-01-01T15:18:50.968Z; every package of the
#                         resolved tree, with node-llama-cpp and mcporter, must be
#                         older, which only the image build shows;
#                         @openclaw/brave-plugin@2026.12.27 15:01:16Z is
#                         installed at runtime by run.sh, @openclaw/codex@2026.12.27
#                         15:05:24Z and @openclaw/acpx@2026.12.27 15:02:57Z by
#                         OpenClaw's doctor or oc-upgrade plugins-sync; all three
#                         are checked here only for existence). Against
#                         2026.12.25 (2026.12.26 was skipped), openclaw@2026.12.27
#                         changes only the exact dependency @openclaw/ai (whose own
#                         dependencies are unchanged; @openai/codex 0.180.0 stays in
#                         @openclaw/codex, @openclaw/acpx still pins acpx 0.27.2). Keep the
#                         exact value the release image is rehearsed and built with: a
#                         different cutoff can resolve a different transitive tree.
# Earlier pin, for an image of the current add-on with OpenClaw 2026.10.4 (emergency builds
# on the OpenClaw a rollback returns to; oc-patches/2026.10.4/ stays for it). That is not
# the 0.5.94-full4 image (this add-on's code, packages and patch set): a rehearsal of the
# update from 0.5.94-full4 starts from the published, immutable
# ghcr.io/nosdave/openclaw-assistant-aarch64:0.5.94-full4 (or a build of commit 5d0aa95).
#   2026.10.4 (0.5.94-full4): --build-arg OPENCLAW_VERSION=2026.10.4
#     --build-arg NPM_BEFORE=2026-10-16T00:30:00Z (openclaw@2026.10.4
#     2026-10-15T23:58:28Z, @openclaw/ai 23:43:35Z, @openclaw/brave-plugin
#     23:19:50Z)
#   2026.11.4 (0.5.94-full6): --build-arg
#     OPENCLAW_VERSION=2026.11.4 --build-arg NPM_BEFORE=2026-11-16T04:07:00Z
#     (openclaw@2026.11.4 2026-11-16T04:06:42Z, @openclaw/ai 03:48:02Z; oc-patches/2026.11.4/
#     stays for it; the global acpx CLI of that image was 0.19.4)
#   2026.11.11 (0.5.94-full7, the version full8 updates from): --build-arg
#     OPENCLAW_VERSION=2026.11.11 --build-arg NPM_BEFORE=2026-11-28T04:06:00Z
#     (openclaw@2026.11.11 2026-11-28T04:05:49Z, @openclaw/ai 03:44:47Z; oc-patches/2026.11.11/
#     stays for it)
#   2026.11.13 (0.5.94-full8): --build-arg
#     OPENCLAW_VERSION=2026.11.13 --build-arg NPM_BEFORE=2026-12-01T01:21:00Z
#     (openclaw@2026.11.13 2026-12-01T01:20:26.986Z, @openclaw/ai 00:51:26Z; oc-patches/2026.11.13/
#     stays for it)
# Only versions with a patch set build. The rehearsal versions 2026.10.10 and 2026.11.1
# (never shipped) lost theirs with 0.5.94-full5, 2026.11.3 (0.5.94-full5, which no
# installation updated to: full1 to full4 go straight to full6) with 0.5.94-full6, and
# 2026.11.8 and 2026.11.10 (never shipped; 0.5.94-full7 bundles 2026.11.11 instead) with
# 0.5.94-full7. 2026.11.12 was skipped (0.5.94-full8 bundles 2026.11.13), and so was
# 2026.12.1; 2026.12.2 (0.5.99-full1 was first prepared with it, never shipped) lost its set
# when 0.5.99-full1 moved to 2026.12.3.
#   2026.12.3 (0.5.99-full1): --build-arg
#     OPENCLAW_VERSION=2026.12.3 --build-arg NPM_BEFORE=2026-12-05T02:25:00Z
#     (openclaw@2026.12.3 2026-12-05T02:24:11.991Z, @openclaw/ai 02:03:05Z; oc-patches/2026.12.3/
#     stays for it)
#   2026.12.4 (0.5.99-full2): --build-arg
#     OPENCLAW_VERSION=2026.12.4 --build-arg NPM_BEFORE=2026-12-07T00:17:00Z
#     (openclaw@2026.12.4 2026-12-07T00:16:34.909Z, @openclaw/ai 2026-12-06T23:52:33Z;
#     oc-patches/2026.12.4/ stays for it)
#   2026.12.5 (0.5.99-full3, the version 0.5.99-full4 updates from; schemas 41/43, which
#     2026.12.10 migrates one-way to 42/47): --build-arg OPENCLAW_VERSION=2026.12.5
#     --build-arg NPM_BEFORE=2026-12-08T10:21:00Z (openclaw@2026.12.5 2026-12-08T10:20:14.475Z,
#     @openclaw/ai 09:55:06Z; oc-patches/2026.12.5/ stays for it). 2026.12.6 to 2026.12.9 were
#     skipped (0.5.99-full4 bundles 2026.12.10; 2026.12.8, prepared for it and never shipped,
#     lost its patch set; 2026.12.6 to 2026.12.8 have schemas 42/45, 2026.12.9 42/47).
#   2026.12.10 (0.5.99-full4, the version 0.5.99-full5 updates from; schemas 42/47 like
#     2026.12.14, so no migration either way): --build-arg OPENCLAW_VERSION=2026.12.10
#     --build-arg NPM_BEFORE=2026-12-12T03:36:00Z (openclaw@2026.12.10 2026-12-12T03:35:04.481Z,
#     @openclaw/ai 03:16:27Z; oc-patches/2026.12.10/ stays for it). 2026.12.11 (0.5.99-full5 was
#     first prepared with it, never shipped) lost its patch set when 0.5.99-full5 moved to
#     2026.12.14; 2026.12.12 and 2026.12.13 were skipped.
#   2026.12.14 (0.5.99-full5, the version 0.5.99-full6 updates from; schemas 42/47; 2026.12.16
#     migrates the agent databases to 48 and keeps their recorded minimum reader (45 at most),
#     but the 0.5.99-full5 gate holds with newer-state and the 2026.12.14 gateway refuses a config
#     2026.12.16 wrote, so only the HA backup leads back): --build-arg OPENCLAW_VERSION=2026.12.14
#     --build-arg NPM_BEFORE=2026-12-17T07:32:00Z
#     (openclaw@2026.12.14 2026-12-17T07:31:46.623Z, @openclaw/ai 06:59:11Z; oc-patches/2026.12.14/
#     stays for it; its global acpx CLI was 0.21.1). 2026.12.15 was skipped (0.5.99-full6 bundles
#     2026.12.16; schemas 42/48 as there).
#   2026.12.16 (0.5.99-full6, the version 0.5.99-full7 updates from; schemas 42/48 like
#     2026.12.17, so no migration either way, but 2026.12.16 refuses a config 2026.12.17 wrote,
#     so only the HA backup leads back):
#     --build-arg OPENCLAW_VERSION=2026.12.16 --build-arg NPM_BEFORE=2026-12-19T08:28:00Z
#     (openclaw@2026.12.16 2026-12-19T08:27:32.378Z, @openclaw/ai 08:02:59Z; oc-patches/2026.12.16/
#     stays for it; its global acpx CLI was 0.26.0, as in 2026.12.17).
#   2026.12.17 (0.5.99-full7, the version 0.5.99-full8 updates from; schemas 42/48 like
#     2026.12.18, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.17 --build-arg NPM_BEFORE=2026-12-21T10:51:00Z
#     (openclaw@2026.12.17 2026-12-21T10:50:58.965Z, @openclaw/ai 10:21:41Z; oc-patches/2026.12.17/
#     stays for it; its global acpx CLI was 0.26.0, as in 2026.12.18).
#   2026.12.18 (0.5.99-full8, the version 0.5.99-full9 updates from; schemas 42/48 like
#     2026.12.19, so no migration either way; see DOCS.md for what a rollback needs): --build-arg OPENCLAW_VERSION=2026.12.18
#     --build-arg NPM_BEFORE=2026-12-22T17:31:00Z (openclaw@2026.12.18 2026-12-22T17:30:59.406Z,
#     @openclaw/ai 16:30:33Z; oc-patches/2026.12.18/ stays for it; its global acpx CLI was 0.26.0).
#   2026.12.19 (0.5.99-full9, the version 0.5.99-full10 updates from; schemas 42/48 like
#     2026.12.21, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.19 --build-arg NPM_BEFORE=2026-12-23T23:34:00Z
#     (openclaw@2026.12.19 2026-12-23T23:33:40.180Z, @openclaw/ai 23:15:43Z; oc-patches/2026.12.19/
#     stays for it; its global acpx CLI was 0.26.0). 2026.12.20 was skipped.
#   2026.12.21 (0.5.99-full10, the version 0.5.99-full11 updates from; schemas 42/48 like
#     2026.12.22, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.21 --build-arg NPM_BEFORE=2026-12-25T13:00:00Z
#     (openclaw@2026.12.21 2026-12-25T12:59:26.515Z, @openclaw/ai 12:42:06Z; oc-patches/2026.12.21/
#     stays for it; its global acpx CLI was 0.26.0).
#   2026.12.22 (0.5.99-full11, the version 0.5.99-full12 updates from; schemas 42/48 like
#     2026.12.24, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.22 --build-arg NPM_BEFORE=2026-12-27T13:54:00Z
#     (openclaw@2026.12.22 2026-12-27T13:53:05.579Z, @openclaw/ai 13:34:06Z; oc-patches/2026.12.22/
#     stays for it; its global acpx CLI was 0.26.0). 2026.12.23 was skipped.
#   2026.12.24 (0.5.99-full12; schemas 42/48 like
#     2026.12.25, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.24 --build-arg NPM_BEFORE=2026-12-30T03:44:00Z
#     (openclaw@2026.12.24 2026-12-30T03:43:56.468Z, @openclaw/ai 03:30:37Z; oc-patches/2026.12.24/
#     stays for it; its global acpx CLI was 0.27.2).
#   2026.12.25 (0.5.99-full13, the version 0.5.99-full14 updates from; schemas 42/48 like
#     2026.12.27, so no migration either way; see DOCS.md for what a rollback needs):
#     --build-arg OPENCLAW_VERSION=2026.12.25 --build-arg NPM_BEFORE=2026-12-31T12:32:00Z
#     (openclaw@2026.12.25 2026-12-31T12:31:54.933Z, @openclaw/ai 12:14:19Z; oc-patches/2026.12.25/
#     stays for it; its global acpx CLI was 0.27.2). 2026.12.26 was skipped.
ARG OPENCLAW_VERSION=2026.12.27
ARG BRAVE_PLUGIN_VERSION=${OPENCLAW_VERSION}
ARG NPM_BEFORE=2027-01-01T15:35:00Z
# Repeated here (cheap) so this part of the build also checks the Node range
# when it is built on top of another base.
RUN node -e 'const[a,b,c]=process.versions.node.split(".").map(Number);if(!((a===24&&b>=24)||(a===26&&(b>15||b===15&&c>=1))||a>26)){console.error("Node "+process.versions.node+" does not satisfy >=24.24.0 <25 || >=26.15.1");process.exit(1)}'
# Never use --ignore-scripts: the package lifecycle marker would make the first
# CLI run replay the install scripts (or exit 1). The checks below fail the build
# when the installed package is not the pinned, fully installed version, when it
# lacks the schema targets the migration gate reads, when Node's bundled SQLite
# fails OpenClaw's own capability probe, when Node rejects the NODE_OPTIONS
# flags run.sh sets, or when the pinned Brave plugin version or the official
# @openclaw/codex / @openclaw/acpx plugins of this OpenClaw version do not exist
# (existence only; they are installed into the persistent state at runtime), or
# when the package holds a release-launcher marker (OpenClaw 2026.12+: the entry
# would run another release instead of this tree; run.sh checks the same at
# every start).
# The last step names the image as the owner of this installation
# (openclaw-install-owner.json, read by OpenClaw 2026.12's infra/install-owner.ts;
# OpenClaw's own container image writes the same marker): the gateway then does
# not offer its update method, and doctor and `openclaw update status` name the
# add-on update instead of an OpenClaw update. Older OpenClaw ignores the file.
RUN npm config set fund false && npm config set audit false \
    && npm install -g --before="${NPM_BEFORE}" "openclaw@${OPENCLAW_VERSION}" node-llama-cpp@3.18.1 mcporter@0.12.3 \
    && pkg="$(npm root -g)/openclaw" \
    && test "$(jq -r .version "$pkg/package.json")" = "${OPENCLAW_VERSION}" \
    && test ! -e "$pkg/.openclaw-lifecycle-pending" \
    && test ! -e "$pkg/dist/openclaw-install-guard" \
    && jq -e '.openclaw.schemaVersions.state and .openclaw.schemaVersions.agent' "$pkg/package.json" >/dev/null \
    && OCQ_PKG="$pkg" node --input-type=module -e "const m=await import(process.env.OCQ_PKG+'/node-sqlite.mjs');const p=await m.detectCurrentSqliteCapabilities();const f=m.nodeRuntimeFailure(process.versions.node,p);if(f){console.error(f);process.exit(1)}console.log('node',process.versions.node,'sqlite',p.version)" \
    && NODE_OPTIONS="--disable-sigusr1 --disable-warning=ExperimentalWarning" node -e 0 \
    && test "$(npm view "@openclaw/brave-plugin@${BRAVE_PLUGIN_VERSION}" version)" = "${BRAVE_PLUGIN_VERSION}" \
    && test "$(npm view "@openclaw/codex@${OPENCLAW_VERSION}" version)" = "${OPENCLAW_VERSION}" \
    && test "$(npm view "@openclaw/acpx@${OPENCLAW_VERSION}" version)" = "${OPENCLAW_VERSION}" \
    && test ! -e "$pkg/.openclaw-launcher" && test ! -e "$pkg/.git/openclaw-launcher" \
    && printf '%s\n' '{"schemaVersion":1,"owner":"container-image","displayName":"the OpenClaw Assistant add-on image","updateHint":"Update the add-on in Home Assistant (Settings > Add-ons > OpenClaw Assistant) to update OpenClaw."}' > "$pkg/openclaw-install-owner.json" \
    && jq -e '.schemaVersion == 1 and .owner == "container-image"' "$pkg/openclaw-install-owner.json" >/dev/null

# Patches to the installed OpenClaw dist (oc-patches/<OpenClaw version>/manifest.json, applied by
# oc_dist_patch.py; DOCS: "Patches to OpenClaw's files"). Each patch is a unified diff for exactly one
# dist file of exactly this OpenClaw version, guarded by sha256 before and after; another version, a
# re-packed file or a diff that does not apply at its stated lines fails the build (re-derive every
# patch on each OpenClaw bump). OpenClaw's content inventory and runtime-dependency ownership hashes
# are updated to match; every inventory entry is re-checked. From 2026.11.10 the dist puts each module on
# one line (unless a template literal holds a newline) after a '//!<source path>' marker (before:
# '//#region <source path>'), and most of its files have no final newline; a diff that reaches such a
# last line carries diff's "\ No newline at end of file" marker.
#  - memory search half-life 365 days: OpenClaw hard-codes the temporal-decay half-life of memory
#    search at 30 days (dist/memory-search-*.mjs, the module after //!src/agents/memory-search.ts;
#    no config key, doctor removes the old ones; still so in 2026.12.27). 2026.10.4 checks minScore
#    0.35 after the decay, so dated memory notes older than ~45 days can never be found; from
#    2026.10.10 minScore is checked before the decay (openclaw/openclaw#168692) and the half-life only
#    sets the ranking (and with it which eligible hits fit into the returned maxResults, default 6).
#  - Telegram hotfix TG-20261023 (send-, fetch-*.mjs; on 2026.10.4 and 2026.11.4 also lifecycle-
#    and the notice chunk): long voice replies send their text first, voice/audio uploads on a fresh
#    connection without replay (2026.12.21 rewrote the media sending, openclaw/openclaw#230835; the
#    text-first patch is re-implemented on it, only for a single voice item with follow-up text;
#    2026.12.22 retries a voice message the recipient's privacy settings refuse as a file, except a
#    spoken reply, which keeps its text fallback, openclaw/openclaw#232343; the patch makes the same
#    edits on it; unchanged in 2026.12.24, 2026.12.25 and 2026.12.27).
#    The third part (no "couldn't confirm" notice while a reply is still being delivered) is fixed upstream from 2026.11.5 (openclaw/openclaw#154417, also in 2026.12.27):
#    oc-patches/2026.11.11, 2026.11.13, 2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14, 2026.12.16 to 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 and 2026.12.27 have no lifecycle or notice
#    patch. From 2026.11.13
#    OpenClaw itself retries a fresh-connection send whose connection was reset before the request
#    started (extensions/telegram/src/fetch.ts); with the patch that covers voice/audio uploads too.
#  - Telegram hotfix TG-20261112 (bot-message-*.mjs): voice/audio of the bot's own replied-to
#    messages is no longer merged into the user's turn media (the bot's other media and all user media
#    unchanged). Not fixed upstream in 2026.12.27.
#  - doctor-restore-env-refs-deferral (automatic-config-repair-*.mjs, from 2026.11.10): doctor's config
#    repair after its codex refresh restored the ${VAR} templates outside the plan's plugin deferral
#    scope and loaded codex's unprepared setup code ("Plugin codex Doctor source must be prepared
#    before loading", openclaw/openclaw#205695), so the update from 2026.11.4 stopped in doctor pass 1
#    and every retry failed the same way. The patch runs that restore in the same scope as the
#    preparation, migration and validation around it (oc-patches/2026.11.11 and 2026.11.13).
#    2026.12.3 fixes it itself (openclaw/openclaw#211459, 709753704e0: the same move of the restore
#    into withPluginContracts), so oc-patches/2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14, 2026.12.16 to 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 and 2026.12.27 have no doctor patch; 2026.12.2 still needed it.
# No backport of openclaw/openclaw#190863 (capability-scoped gateway paths with an ambiguous
# remainder, //, %2f or %5c): 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14, 2026.12.16 to 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 and 2026.12.27 carry it (d4c687ac8c97
# from 2026.11.10; the gateway answers 400). tests/oc_patches/gateway_capability_path_<version>.test.mjs
# (2026.11.11, 2026.11.13, 2026.12.3 to 2026.12.5, 2026.12.10, 2026.12.14, 2026.12.16 to 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25, 2026.12.27) check the stock function.
COPY oc_dist_patch.py /usr/local/lib/oc-addon/oc_dist_patch.py
COPY oc-patches/ /usr/local/lib/oc-addon/oc-patches/
RUN set -eu; \
    pkg="$(npm root -g)/openclaw"; \
    test -f "/usr/local/lib/oc-addon/oc-patches/${OPENCLAW_VERSION}/manifest.json" \
      || { echo "no dist patches for OpenClaw ${OPENCLAW_VERSION}: re-derive oc-patches/" >&2; exit 1; }; \
    python3 -I -B /usr/local/lib/oc-addon/oc_dist_patch.py \
      "$pkg" "/usr/local/lib/oc-addon/oc-patches/${OPENCLAW_VERSION}"

# Build-time record of what this OpenClaw dist does (oc_common.runtime_caps; read only for exactly this
# OpenClaw version). The migration gate decides by the version table in oc_common.RUNTIME_CAPS; this record
# can only switch a capability on, e.g. a doctor step backported to a release the table does not know.
# grep/find only: no OpenClaw code runs here.
#  - cron_refusal: cron agent turns without a recorded inference account stop at a stored-profile fallback
#    (openclaw/openclaw#192195, 2026.10.10)
#  - cron_doctor_migration: doctor records those accounts itself (#172792; backported into 2026.11.2,
#    on main from 2026.11.5-beta.1)
#  - retires_skill_proposals: doctor retires the Skill Workshop proposal tables (2026.10.10)
RUN set -eu; \
    pkg="$(npm root -g)/openclaw"; \
    has() { if grep -rqF -- "$1" "$pkg/dist"; then echo true; else echo false; fi; }; \
    sw=false; \
    if find "$pkg/dist" -maxdepth 1 -type f -name 'doctor-skill-workshop-retire-proposals-*.mjs' | grep -q .; then sw=true; fi; \
    jq -n --arg v "$(jq -r .version "$pkg/package.json")" \
      --argjson r "$(has 'Automation has no recorded inference account')" \
      --argjson m "$(has 'Inference account migration requires offline Doctor maintenance')" \
      --argjson s "$sw" \
      '{openclaw_version: $v, cron_refusal: $r, cron_doctor_migration: $m, retires_skill_proposals: $s}' \
      > /usr/local/lib/oc-addon/openclaw-features.json; \
    cat /usr/local/lib/oc-addon/openclaw-features.json

# ACP / ACPX harness: lets OpenClaw drive external coding agents (Codex, Claude Code)
# via the Agent Client Protocol. The agent authenticates Anthropic + OpenAI via OAuth
# (not API keys), so the harness must ship in the image. Codex is NOT bundled in
# OpenClaw (2026.7.35 to 2026.12.27): it is the external @openclaw/codex plugin, and
# Brave and acpx are external plugins too; plugins live in the persistent state
# (/config/.openclaw/npm/projects). acpx + the Claude Code CLI cover the
# OAuth/ACP path. acpx auto-downloads the codex-acp / claude-agent-acp adapters
# via npx on first use. OpenClaw's own ACP plugin (@openclaw/acpx) loads its own
# pinned acpx library (2026.10.4: 0.19.1, 2026.10.10 to 2026.11.4: 0.19.4, 2026.11.10 to
# 2026.12.14: 0.21.1, 2026.12.15 to 2026.12.23: 0.26.0, from 2026.12.24: 0.27.2), not this CLI; the CLI
# is aligned with it (0.27.2, published 2026-12-22, node >=22.13.0; 0.26.0 up to 0.5.99-full11; npm
# latest is 0.27.4). The Codex app-server and its ACP
# adapter come with @openclaw/codex (@openai/codex 0.180.0 from 2026.12.19, also 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 and 2026.12.27; 0.179.0 in 2026.12.16 to 2026.12.18, 0.178.0 in 2026.12.14)
# and @openclaw/acpx (@agentclientprotocol/codex-acp 2.3.0, claude-agent-acp 0.99.1), not with this
# image.
# Pinned (not floating) so an image rebuild cannot silently change the harness.
RUN npm install -g acpx@0.27.2 @anthropic-ai/claude-code@2.1.283

# Shell aliases and color options for interactive use
RUN tee -a /etc/bash.bashrc <<'EOF'

# Aliases
alias bat="batcat"
alias fd="fdfind"

# Enable colors
alias ls="ls --color=auto"
alias grep="grep --color=auto"
alias egrep="grep -E --color=auto"
alias fgrep="grep -F --color=auto"
alias diff="diff --color=auto"
alias ip="ip --color=auto"
if [ -z "${LS_COLORS+x}" ]; then
  export LS_COLORS="di=1;34:ln=1;36:so=1;pi=33:ex=1;32:bd=1;33:cd=1;33:su=1;31:sg=1;31:tw=1;34:ow=1;34"
fi
EOF
# Expose the add-on version to the runtime (Home Assistant's builder passes
# BUILD_VERSION); used by the optional Home Assistant health sensors.
ARG BUILD_VERSION
ENV ADDON_VERSION=${BUILD_VERSION}

COPY run.sh /run.sh
COPY oc_config_helper.py /oc_config_helper.py
COPY render_nginx.py /render_nginx.py
COPY oc-cleanup.sh /usr/local/bin/oc-cleanup
COPY oc-gateway /usr/local/bin/oc-gateway
COPY oc-health.sh /usr/local/bin/oc-health
COPY oc-config.sh /usr/local/bin/oc-config
COPY oc_upgrade.py /usr/local/bin/oc-upgrade
# Migration gate modules (imported by oc-upgrade from OC_ADDON_PYLIB).
COPY oc_common.py oc_migrate.py oc_gate.py oc_secret_ref.py /usr/local/lib/oc-addon/python/
COPY openclaw-wrapper.sh /usr/local/libexec/oc-addon/openclaw
COPY openclaw-proxy-shim.cjs /usr/local/lib/openclaw-proxy-shim.cjs
COPY nginx.conf.tpl /etc/nginx/nginx.conf.tpl
COPY landing.html.tpl /etc/nginx/landing.html.tpl
RUN chmod +x /run.sh /oc_config_helper.py /render_nginx.py /usr/local/bin/oc-cleanup /usr/local/bin/oc-gateway \
    /usr/local/bin/oc-health /usr/local/bin/oc-config /usr/local/bin/oc-upgrade \
    /usr/local/libexec/oc-addon/openclaw \
    && mkdir -p /run/nginx \
    && python3 -c "import sys;[compile(open(p,encoding='utf-8').read(),p,'exec') for p in sys.argv[1:]]" \
       /usr/local/bin/oc-upgrade /usr/local/lib/oc-addon/python/*.py \
    && PYTHONDONTWRITEBYTECODE=1 python3 -c "import sys;sys.path.insert(0,'/usr/local/lib/oc-addon/python');import oc_common,oc_migrate,oc_gate,oc_secret_ref" \
    && PYTHONDONTWRITEBYTECODE=1 /usr/local/bin/oc-upgrade --help >/dev/null \
    && test ! -e /usr/local/bin/__pycache__ && test ! -e /usr/local/lib/oc-addon/python/__pycache__

# Route every `openclaw` executable through the add-on wrapper (refuses
# `openclaw update` and a writing `openclaw doctor`, restricts commands while the
# add-on holds OpenClaw, independent of the caller's PATH order) and record the
# pinned package entry and version it runs, plus the Brave plugin version run.sh
# installs. The wrapper is also placed in every standard bin directory, so a
# later `npm install -g openclaw@...` (runtime npm prefix /usr/local) collides
# with it (EEXIST) instead of silently shadowing it. Then check the launcher's
# version, the doctor flags the migration gate relies on (in a throwaway HOME),
# and the wrapper's doctor rule. The image's Node (the one checked above) is
# recorded too: the wrapper and the migration gate run OpenClaw with it even when
# a Homebrew `node` comes first on PATH at runtime.
RUN set -eu; \
    W=/usr/local/libexec/oc-addon/openclaw; \
    pkg="$(npm root -g)/openclaw"; \
    test -f "$pkg/openclaw.mjs"; \
    node_bin="$(command -v node)"; \
    case "$node_bin" in *linuxbrew*|"") echo "unexpected node for OpenClaw: '$node_bin'" >&2; exit 1 ;; esac; \
    test -x "$node_bin"; \
    printf '%s\n' "$node_bin" > /usr/local/libexec/oc-addon/openclaw-node; \
    printf '%s\n' "$pkg/openclaw.mjs" > /usr/local/libexec/oc-addon/openclaw-entry; \
    jq -r .version "$pkg/package.json" > /usr/local/libexec/oc-addon/openclaw-pinned-version; \
    printf '%s\n' "${BRAVE_PLUGIN_VERSION}" > /usr/local/libexec/oc-addon/brave-plugin-version; \
    for bin in $(IFS=:; for d in $PATH; do [ -e "$d/openclaw" ] && echo "$d/openclaw"; done | sort -u); do \
      if [ "$(readlink -f "$bin")" != "$(readlink -f "$W")" ]; then ln -sf "$W" "$bin"; fi; \
    done; \
    for d in /usr/local/sbin /usr/local/bin /usr/sbin /usr/bin; do \
      mkdir -p "$d"; \
      if [ "$(readlink -f "$d/openclaw" 2>/dev/null || true)" != "$(readlink -f "$W")" ]; then ln -sf "$W" "$d/openclaw"; fi; \
    done; \
    test "$(readlink -f "$(command -v openclaw)")" = "$(readlink -f "$W")"; \
    openclaw --version; \
    test "$(openclaw --version | sed -n 's/^OpenClaw \([0-9][0-9.]*\).*/\1/p')" = "${OPENCLAW_VERSION}"; \
    if openclaw update --help >/dev/null 2>&1; then echo "wrapper does not block update" >&2; exit 1; fi; \
    h="$(mktemp -d)"; \
    HOME="$h" node "$pkg/openclaw.mjs" doctor --help > "$h/doctor-help.txt" 2>&1; \
    for flag in --fix --non-interactive --lint; do \
      grep -q -- "$flag" "$h/doctor-help.txt" || { echo "openclaw doctor --help lacks $flag" >&2; exit 1; }; \
    done; \
    rc=0; HOME="$h" openclaw doctor --fix >/dev/null 2>&1 || rc=$?; \
    if [ "$rc" -ne 2 ]; then echo "wrapper does not block a writing doctor (exit $rc)" >&2; exit 1; fi; \
    HOME="$h" openclaw doctor --lint --help >/dev/null; \
    rm -rf "$h"

CMD [ "/run.sh" ]
