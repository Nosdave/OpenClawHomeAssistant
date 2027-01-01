// Regression tests for the Telegram hotfix TG-20261112 (patch telegram-reply-self-audio in
// oc-patches/<OpenClaw version>/): when the user replies to (or quotes) one of the bot's own messages, the bot's
// voice or audio no longer becomes the user's turn media; the bot's other media (images, documents, stickers,
// video), every other sender's media and the reply text stay as in stock OpenClaw.
// They run the real statements of the installed bot-message chunk (buildTelegramInboundContextPayload, from
// `const replyHead =` up to `const telegramFrom =`, plus the chunk's own media-kind helpers) in a vm with synthetic
// reply chains (no bot token, no network, no gateway). No runtime dependencies; Node 22 or 24.
// In a container of the image (the version is read from the package):
//   node --test tests/oc_patches/telegram_reply_self_audio.test.mjs
// or against an unpacked package (2026.10.4, 2026.11.4, 2026.11.11, 2026.11.13, 2026.12.3, 2026.12.4, 2026.12.5, 2026.12.10, 2026.12.14, 2026.12.16, 2026.12.17, 2026.12.18, 2026.12.19, 2026.12.21, 2026.12.22, 2026.12.24, 2026.12.25 or 2026.12.27) patched by oc_dist_patch.py:
//   OC_DIST=<copy>/dist node --test tests/oc_patches/telegram_reply_self_audio.test.mjs
// Negative control: OC_DIST=<stock package>/dist makes the bot-audio cases fail (stock merges the bot's audio).
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

// Patched chunk per OpenClaw version (tests/test_dist_patch.py checks these names against the manifests).
const CHUNKS = {
  '2026.10.4': 'bot-message-CpKgMHf_.mjs',
  '2026.11.4': 'bot-message-CA5l5gzv.mjs',
  '2026.11.11': 'bot-message-BqhOsRzi.mjs',
  '2026.11.13': 'bot-message-CGdHkrBN.mjs',
  '2026.12.3': 'bot-message-Bx7B5lu9.mjs',
  '2026.12.4': 'bot-message--JLypLlf.mjs',
  '2026.12.5': 'bot-message-D9WiJxHM.mjs',
  '2026.12.10': 'bot-message-BdkkPmcK.mjs',
  '2026.12.14': 'bot-message-Cny63MPy.mjs',
  '2026.12.16': 'bot-message-DrEemrQc.mjs',
  '2026.12.17': 'bot-message-BwG1x7x1.mjs',
  '2026.12.18': 'bot-message-C3vA_6vw.mjs',
  '2026.12.19': 'bot-message-CiGYWLES.mjs',
  '2026.12.21': 'bot-message-Buk3OAif.mjs',
  '2026.12.22': 'bot-message-CqYbDQEx.mjs',
  '2026.12.24': 'bot-message-C2EwngnO.mjs',
  '2026.12.25': 'bot-message-BZ4PqJBc.mjs',
  '2026.12.27': 'bot-message-BKz4olhF.mjs',
};
// Where the sliced code is and what its names are. From 2026.11.10 the dist is minified: the locals of
// buildTelegramInboundContextPayload are single letters, and the media-kind set lives in another chunk (the
// message-cache-persistence.ts module of send-outbound-*.mjs).
const PLAIN = {
  helpers: [[null, 'const TELEGRAM_MEDIA_KINDS = ', 'async function buildTelegramInboundContextPayload(']],
  statements: ['\tconst replyHead = visibleReplyChain[0];\n', '\tconst telegramFrom = '],
  names: { primaryCtx: 'primaryCtx', visibleReplyChain: 'visibleReplyChain', visibleReplyTarget: 'visibleReplyTarget',
    replyMedia: 'replyMedia', allMedia: 'allMedia', audioTranscribedMediaIndex: 'audioTranscribedMediaIndex',
    replyMediaFacts: 'replyMediaFacts', replyBody: 'replyBody' },
};
const LAYOUT = {
  '2026.10.4': PLAIN,
  '2026.11.4': PLAIN,
  // From 2026.11.10: one line per module after a '//!<source path>' marker (no indentation; the session module runs over
  // lines 19-23 because template literals hold literal newlines). The anchors are minified code, each once per chunk.
  '2026.11.11': {
    helpers: [['send-outbound-BxF-4FEx.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const $=J[0];', 'const ke='],
    names: { primaryCtx: 'n', visibleReplyChain: 'J', visibleReplyTarget: 'G', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'ee', replyMediaFacts: 'Ee', replyBody: 'Oe' },
  },
  // 2026.11.13: a new local (dmThreadHasOwnSession) shifts the minified names of the reply chain, target and facts.
  '2026.11.13': {
    helpers: [['send-outbound-DPGAu76i.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const $=Y[0];', 'const Ae='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'q', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'ee', replyMediaFacts: 'De', replyBody: 'ke' },
  },
  // 2026.12.3 (as the never shipped 2026.12.2): bot-message-context.session.ts is unchanged; the bundler renamed the
  // chain, the target and the transcribed-media index (against 2026.11.13) because the rest of the chunk changed.
  '2026.12.3': {
    helpers: [['send-outbound-BJNStKSX.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const $=q[0];', 'const Ae='],
    names: { primaryCtx: 'n', visibleReplyChain: 'q', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'te', replyMediaFacts: 'De', replyBody: 'ke' },
  },
  // 2026.12.4: bot-message-context.session.ts unchanged; the same minified names as 2026.12.3.
  '2026.12.4': {
    helpers: [['send-outbound-DmzfRLjb.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const $=q[0];', 'const Ae='],
    names: { primaryCtx: 'n', visibleReplyChain: 'q', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'te', replyMediaFacts: 'De', replyBody: 'ke' },
  },
  // 2026.12.5: the session module is byte-identical to 2026.12.4 (only chunk names changed).
  '2026.12.5': {
    helpers: [['send-outbound-cz2TQxRn.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const $=q[0];', 'const Ae='],
    names: { primaryCtx: 'n', visibleReplyChain: 'q', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'te', replyMediaFacts: 'De', replyBody: 'ke' },
  },
  // 2026.12.10 (as 2026.12.6 to 2026.12.8, never shipped): the reply-chain media are de-duplicated by path (a Set) and the bundler renamed the locals;
  // replyBody now follows the reply-target media fact, so the slice ends before the next statement. 2026.12.10 has the locals of 2026.12.8.
  '2026.12.10': {
    helpers: [['send-outbound-CD3qx-7r.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const De=Y[0];', 'const Ne='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'L', replyMediaFacts: 'Ae', replyBody: 'Me' },
  },
  // 2026.12.14 (2026.12.11 was prepared and never shipped): the module and its locals are unchanged from 2026.12.10 (only chunk names differ).
  '2026.12.14': {
    helpers: [['send-outbound-Dp_-R8j4.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const De=Y[0];', 'const Ne='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'L', replyMediaFacts: 'Ae', replyBody: 'Me' },
  },
  // 2026.12.16 (2026.12.15 skipped): the module and its locals are unchanged from 2026.12.14 (only chunk names differ).
  '2026.12.16': {
    helpers: [['send-outbound-CkKMntlN.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const De=Y[0];', 'const Ne='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'L', replyMediaFacts: 'Ae', replyBody: 'Me' },
  },
  // 2026.12.17: the module and its locals are unchanged from 2026.12.16 (only chunk names differ).
  '2026.12.17': {
    helpers: [['send-outbound-CusmkRSQ.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const De=Y[0];', 'const Ne='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'K', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'L', replyMediaFacts: 'Ae', replyBody: 'Me' },
  },
  // 2026.12.18: the reply-chain code is unchanged, but the bundler renamed the locals (a new command-interpretation field
  // in the same function shifted them).
  '2026.12.18': {
    helpers: [['send-outbound-wUfybR2R.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const Oe=X[0];', 'const Pe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'X', visibleReplyTarget: 'q', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'je', replyBody: 'Ne' },
  },
  // 2026.12.19: the module and its locals are unchanged from 2026.12.18 (only chunk names differ).
  '2026.12.19': {
    helpers: [['send-outbound-B_cM_tbw.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const Oe=X[0];', 'const Pe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'X', visibleReplyTarget: 'q', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'je', replyBody: 'Ne' },
  },
  // 2026.12.21 (2026.12.20 skipped): the reply-chain code is unchanged, the bundler renamed its locals again.
  '2026.12.21': {
    helpers: [['send-outbound-Dx2ykTPL.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const ke=Y[0];', 'const Fe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'J', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'Me', replyBody: 'Pe' },
  },
  // 2026.12.22: the sliced statements and helpers are byte-identical to 2026.12.21 (same minified names); only the
  // helpers chunk has a new name.
  '2026.12.22': {
    helpers: [['send-outbound-CP_0Wy6d.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const ke=Y[0];', 'const Fe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'J', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'Me', replyBody: 'Pe' },
  },
  // 2026.12.24 (2026.12.23 skipped): the module and the helpers chunk are byte-identical to 2026.12.22 apart from chunk
  // names (same minified names).
  '2026.12.24': {
    helpers: [['send-outbound-BN9u0s18.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const ke=Y[0];', 'const Fe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'J', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'Me', replyBody: 'Pe' },
  },
  // 2026.12.25: unchanged from 2026.12.24 apart from chunk names (same minified names).
  '2026.12.25': {
    helpers: [['send-outbound-CyE4yRQ-.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const ke=Y[0];', 'const Fe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'J', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'Me', replyBody: 'Pe' },
  },
  // 2026.12.27: the sliced code is unchanged from 2026.12.25 (same minified names).
  '2026.12.27': {
    helpers: [['send-outbound-DyF62qgR.mjs', 'const TELEGRAM_MEDIA_KINDS=', 'function parseStickerMetadata('],
      [null, 'function resolveReplyChainMediaType(', 'async function buildTelegramInboundContextPayload(']],
    statements: ['const ke=Y[0];', 'const Fe='],
    names: { primaryCtx: 'n', visibleReplyChain: 'Y', visibleReplyTarget: 'J', replyMedia: 'a', allMedia: 'i',
      audioTranscribedMediaIndex: 'V', replyMediaFacts: 'Me', replyBody: 'Pe' },
  },
};

// OC_DIST: the dist to test (default: the image's $(npm root -g)/openclaw/dist).
const distDir = process.env.OC_DIST || path.join(execFileSync('npm', ['root', '-g'], { encoding: 'utf8' }).trim(), 'openclaw', 'dist');
const version = JSON.parse(fs.readFileSync(path.join(distDir, '..', 'package.json'), 'utf8')).version;
assert.ok(CHUNKS[version] && LAYOUT[version], `no telegram-reply-self-audio chunk known for OpenClaw ${version}`);
const { helpers: helperSpec, statements: statementSpec, names: N } = LAYOUT[version];

const once = (file, from, to) => {
  const name = file ?? CHUNKS[version];
  const chunk = fs.readFileSync(path.join(distDir, name), 'utf8');
  const start = chunk.indexOf(from);
  assert.ok(start >= 0 && chunk.indexOf(from, start + 1) < 0, `${from.trim()} is not in ${name} exactly once`);
  const end = chunk.indexOf(to, start + from.length);
  assert.ok(end > start, `${to.trim()} does not follow ${from.trim()}`);
  return chunk.slice(start, end);
};
// TELEGRAM_MEDIA_KINDS with isTelegramMediaKind (2026.10.4) and resolveReplyChainMediaType (2026.10.10 and later)
const helpers = helperSpec.map(([file, from, to]) => once(file, from, to)).join('\n');
// replyHead, toInboundMedia, currentMediaFacts, toReplyChainMediaFact, (patch,) replyMediaFacts, replyTargetMedia, replyBody
const statements = once(null, ...statementSpec);
const script = new vm.Script(`${helpers}\n${statements}\nglobalThis.result = { media: ${N.replyMediaFacts}, replyBody: ${N.replyBody} };`);

const BOT_ID = 7000001; // ctx.me.id is a number; reply-chain sender ids are strings
function build(opts) {
  const { chain = [], target, replyMedia = [] } = opts;
  // primaryCtx / me may be passed as undefined on purpose (no default then)
  const primaryCtx = 'primaryCtx' in opts ? opts.primaryCtx : { me: 'me' in opts ? opts.me : { id: BOT_ID } };
  const context = vm.createContext({
    [N.primaryCtx]: primaryCtx, [N.visibleReplyChain]: chain, [N.visibleReplyTarget]: target, [N.replyMedia]: replyMedia,
    [N.allMedia]: [], [N.audioTranscribedMediaIndex]: undefined,
    formatMediaPlaceholderText: (media) => media.map((m) => `<media:${m.kind ?? m.contentType}>`).join(' '),
  });
  script.runInContext(context);
  return JSON.parse(JSON.stringify(context.result));
}
const paths = (r) => r.media.map((m) => m.path ?? `(no file: ${m.kind ?? m.contentType})`);

// Reply-chain entries as the Telegram runtime builds them (toReplyChainEntry: a downloaded file sets mediaPath,
// mediaKind = the saved kind, mediaType = its content type; a message that was not downloaded keeps its Telegram
// kind in mediaType). Sender "Assistant (you)" with the bot's id = the bot's own messages.
const bot = (id, extra) => ({ messageId: id, sender: 'Assistant (you)', senderId: String(BOT_ID), ...extra });
const alice = (id, extra) => ({ messageId: id, sender: 'Alice', senderId: '4242', ...extra });
const BOT_VOICE = bot('502', { mediaPath: '/m/bot-voice.ogg', mediaKind: 'audio', mediaType: 'audio/ogg' });
const BOT_VOICE_NOT_DOWNLOADED = bot('503', { mediaType: 'audio', mediaRef: 'telegram:file/BOT_VOICE' });
const BOT_AUDIO_FILE = bot('504', { mediaPath: '/m/bot-song.mp3', mediaKind: 'audio', mediaType: 'audio/mpeg' });
const BOT_AUDIO_TYPE_ONLY = bot('505', { mediaPath: '/m/bot-x.oga', mediaType: 'Audio/OGG; codecs=opus' });
const BOT_IMAGE = bot('510', { mediaPath: '/m/bot.jpg', mediaKind: 'image', mediaType: 'image/jpeg' });
const BOT_DOCUMENT = bot('511', { mediaPath: '/m/bot.pdf', mediaKind: 'document', mediaType: 'application/pdf' });
const BOT_STICKER = bot('512', { mediaPath: '/m/bot.webp', mediaKind: 'sticker', mediaType: 'image/webp' });
const BOT_VIDEO = bot('513', { mediaPath: '/m/bot.mp4', mediaKind: 'video', mediaType: 'video/mp4' });
const BOT_IMAGE_NOT_DOWNLOADED = bot('514', { mediaType: 'image', mediaRef: 'telegram:file/BOT_IMAGE' });
const ALICE_VOICE = alice('300', { mediaPath: '/m/alice-voice.ogg', mediaKind: 'audio', mediaType: 'audio/ogg' });
const ALICE_IMAGE = alice('301', { mediaPath: '/m/alice.jpg', mediaKind: 'image', mediaType: 'image/jpeg' });

test(`${version}: the bot's own voice in the reply chain is not the user's media; the reply still names it`, () => {
  const r = build({ chain: [BOT_VOICE] });
  assert.deepEqual(r.media, []);
  assert.equal(r.replyBody, '<media:audio>'); // the quote text (and the reply chain) still show the bot's voice
  assert.deepEqual(build({ chain: [BOT_VOICE_NOT_DOWNLOADED] }).media, []);
});

test(`${version}: the bot's audio files count as audio too (kind audio, or an audio content type)`, () => {
  assert.deepEqual(build({ chain: [BOT_AUDIO_FILE] }).media, []);
  assert.deepEqual(build({ chain: [BOT_AUDIO_TYPE_ONLY] }).media, []);
});

test(`${version}: the bot's images, documents, stickers and video stay quote media as in stock`, () => {
  const r = build({ chain: [BOT_IMAGE, BOT_DOCUMENT, BOT_STICKER, BOT_VIDEO, BOT_IMAGE_NOT_DOWNLOADED] });
  assert.deepEqual(r.media.map((m) => [m.path, m.kind, m.contentType]), [
    ['/m/bot.jpg', 'image', 'image/jpeg'],
    ['/m/bot.pdf', 'document', 'application/pdf'],
    ['/m/bot.webp', 'sticker', 'image/webp'],
    ['/m/bot.mp4', 'video', 'video/mp4'],
    [undefined, 'image', undefined],
  ]);
});

test(`${version}: the user's own voice stays the user's; a mixed chain loses only the bot's audio`, () => {
  assert.deepEqual(build({ chain: [ALICE_VOICE] }).media, [
    { path: '/m/alice-voice.ogg', url: '/m/alice-voice.ogg', kind: 'audio', contentType: 'audio/ogg' },
  ]);
  const mixed = build({ chain: [BOT_VOICE, ALICE_VOICE, BOT_IMAGE, BOT_AUDIO_FILE] });
  assert.deepEqual(paths(mixed), ['/m/alice-voice.ogg', '/m/bot.jpg']);
  assert.equal(mixed.replyBody, '<media:audio>'); // the quote still shows the bot's voice at the head of the chain
});

test(`${version}: reply target without a visible chain - the same rule`, () => {
  const botTarget = { id: '502', sender: 'Assistant (you)', senderId: String(BOT_ID), mediaType: 'audio' };
  assert.deepEqual(build({ target: botTarget, replyMedia: [{ path: '/m/bot-voice.ogg', kind: 'audio', contentType: 'audio/ogg' }] }).media, []);
  assert.deepEqual(build({ target: botTarget }).media, []);
  const botPhoto = { ...botTarget, id: '510', mediaType: 'image' };
  assert.deepEqual(paths(build({ target: botPhoto, replyMedia: [{ path: '/m/bot.jpg', kind: 'image', contentType: 'image/jpeg' }] })), ['/m/bot.jpg']);
  assert.deepEqual(paths(build({ target: botPhoto })), ['(no file: image)']);
  const aliceTarget = { id: '300', sender: 'Alice', senderId: '4242', mediaType: 'audio' };
  assert.deepEqual(paths(build({ target: aliceTarget, replyMedia: [{ path: '/m/alice-voice.ogg', kind: 'audio', contentType: 'audio/ogg' }] })), ['/m/alice-voice.ogg']);
});

test(`${version}: without the bot's id on the update nothing is dropped (stock behaviour), no exception`, () => {
  for (const ctx of [{ me: null }, { me: undefined }, { primaryCtx: {} }, { primaryCtx: undefined }, { me: {} }]) {
    assert.deepEqual(paths(build({ ...ctx, chain: [BOT_VOICE, ALICE_VOICE] })), ['/m/bot-voice.ogg', '/m/alice-voice.ogg'], JSON.stringify(ctx));
  }
});

test(`${version}: replies that involve no bot message are unchanged`, () => {
  assert.deepEqual(build({ chain: [ALICE_VOICE, ALICE_IMAGE] }).media, [
    { path: '/m/alice-voice.ogg', url: '/m/alice-voice.ogg', kind: 'audio', contentType: 'audio/ogg' },
    { path: '/m/alice.jpg', url: '/m/alice.jpg', kind: 'image', contentType: 'image/jpeg' },
  ]);
  assert.deepEqual(build({}).media, []);
  // another bot's voice (a different sender id) is not this bot's own
  assert.deepEqual(paths(build({ chain: [{ ...BOT_VOICE, sender: 'Other bot', senderId: '7000002' }] })), ['/m/bot-voice.ogg']);
});
