// Regression tests for the Telegram hotfix TG-20261023 on OpenClaw 2026.12.27 (oc-patches/2026.12.27:
// telegram-voice-text-first, telegram-fetch-fresh-audio).
// 2026.12.27 against 2026.12.25: send-message.ts is unchanged; fetch-transport.ts gains a polling retry after a TLS record
// error (openclaw/openclaw#222233), outside the patched region, and its export letters moved.
// 2026.12.25 against 2026.12.24: the same three modules are byte-identical apart from chunk names.
// 2026.12.24 against 2026.12.22 (2026.12.23 was skipped): send-message.ts, send-prepared.ts and fetch-transport.ts are
// byte-identical apart from chunk names, so the cases, slice anchors and minified names below are those of 2026.12.22;
// only SEND and FETCH name the 2026.12.27 chunks.
// 2026.12.22 against 2026.12.21 (openclaw/openclaw#232343): sendMedia (send-prepared.ts) retries a voice message the
// recipient's privacy settings refuse as a document, and sendMediaBatch passes no document sender for a spoken reply
// (opts.isSpeech), which keeps the voice-privacy text fallback. sendMediaBatch is otherwise unchanged from 2026.12.21,
// the minified names below are the same, and resolvedFetch is byte-identical.
// What moved in 2026.12.20 (2026.12.21 is the same here apart from chunk names; openclaw/openclaw#230835):
//  - the media loop of sendMessageTelegram is deliverTelegramMediaBatches (outbound-media-batches.ts): a rejected
//    file (isTelegramFileRejection) is reported through onRejected and ends in MediaRejectedError, an album over the
//    photo limit is split (beforeSplit sets the split flag v; a pending follow-up text y is then sent by afterBatch
//    after the batch that carried it), and the old in-place album retry of sendMediaBatch is gone.
//  - sendMediaBatch's catch no longer invalidates the prompt-context cursor itself (the outer catch does), and the
//    upstream voice-privacy fallback (VOICE_MESSAGES_FORBIDDEN on the first item with text: send the text instead)
//    now also relabels the item and drops a pending follow-up text.
//  - the bundler renamed the locals: mediaUrls b (h -> b), sent labels _ (new), finalMediaBatch g, split flag v,
//    pending follow-up y, replyMarkup S, singleUseReplyTo C, sender k, sendChunkedText j, followUpText x, the accepted
//    media result A, the last media message id N and its chat P.
// The reduced patch keeps only what upstream does not do: the text-first order for a single long voice reply, the
// guard that keeps the confirmed text on a network or voice-privacy failure of the audio (instead of the upstream
// fallback sending the text a second time, or a partial-delivery failure), and the text+voice receipt. Everything
// else in sendMediaBatch is upstream code, checked below against the stock module where OC_STOCK_DIST is set.
// The dist is minified and each module is one line; the vm contexts provide the minified outer names (LOCALS),
// the slice anchors are checked to occur exactly once, so a re-packed chunk fails loudly.
// Run in a container of the image built with OPENCLAW_VERSION=2026.12.27:
//   node --test tests/oc_patches/telegram_hotfix_2026.12.27.test.mjs
// or against an installed package patched by oc_dist_patch.py whose runtime dependencies resolve:
//   OC_DIST=<copy>/dist OC_STOCK_DIST=<stock copy>/dist node --test tests/oc_patches/telegram_hotfix_2026.12.27.test.mjs
// With OC_DIST pointing at a stock dist, the text-first cases fail (that is the negative control of the whole file).
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const OPENCLAW_VERSION = '2026.12.27';
// Patched chunks (tests/test_dist_patch.py checks these names against oc-patches/2026.12.27/manifest.json).
const SEND = 'send-Dajg1GdX.mjs';
const FETCH = 'fetch-transport-6k5SSLaF.mjs';
// Minified outer locals the sliced code reads (send: sendMessageTelegram; fetch: resolveTelegramTransport).
const LOCALS = {
  send: { text: 't', opts: 'n', mediaUrls: 'b', sentLabels: '_', finalMediaBatch: 'g', splitFlag: 'v', pendingFollowUp: 'y',
    replyMarkup: 'S', singleUseReplyTo: 'C', sender: 'k', chatId: 'd', cfg: 'i', account: 'a', ownerAgentId: 's', api: 'o',
    sendChunkedText: 'j' },
  fetch: { closed: 'S', sourceFetch: 'd', stickyAttemptIndex: 'v', transportAttempts: '_', primaryProbeDue: 'b', captureRuntime: 'n' },
};

const distDir = process.env.OC_DIST || path.join(execFileSync('npm', ['root', '-g'], { encoding: 'utf8' }).trim(), 'openclaw', 'dist');
const stockDir = process.env.OC_STOCK_DIST || '';
const pkgJson = path.join(distDir, '..', 'package.json');
if (fs.existsSync(pkgJson)) {
  const version = JSON.parse(fs.readFileSync(pkgJson, 'utf8')).version;
  assert.equal(version, OPENCLAW_VERSION, `these tests are for OpenClaw ${OPENCLAW_VERSION}; OC_DIST belongs to ${version}`);
}
const read = name => fs.readFileSync(path.join(distDir, name), 'utf8');
const send = read(SEND);
const fetchSource = read(FETCH);
const stockSend = stockDir ? fs.readFileSync(path.join(stockDir, SEND), 'utf8') : '';
// minified static imports, all on the chunk's first line: import{a as b,c as d}from"./x-HASH.mjs";
const importOf = (source, local) => {
  for (const m of source.split('\n', 1)[0].matchAll(/import\{([^}]*)\}from"\.\/([^"]+)";/g)) {
    for (const spec of m[1].split(',')) {
      const [name, alias] = spec.trim().split(/\s+as\s+/);
      if ((alias ?? name) === local) return { file: m[2], name };
    }
  }
  assert.fail(`${SEND} does not import ${local}`);
};
const load = async ({ file, name }) => (await import(pathToFileURL(path.join(distDir, file)).href))[name];
const netImport = importOf(send, 'isRecoverableTelegramNetworkError');
const safeImport = importOf(send, 'isSafeToRetrySendError');
assert.equal(netImport.file, FETCH);
assert.equal(safeImport.file, FETCH);
const realNetworkError = await load(netImport);
const realSafeRetry = await load(safeImport);
const realReceipt = await load(importOf(send, 'createMessageReceiptFromOutboundResults'));
const sliceOnce = (s, a, b) => {
  const start = s.indexOf(a); assert(start >= 0 && s.indexOf(a, start + 1) < 0, `not exactly once: ${a}`);
  const end = s.indexOf(b, start + a.length); assert(end >= 0, b); return s.slice(start, end);
};
const named = (map, values) => Object.fromEntries(Object.entries(values).map(([k, v]) => [map[k] ?? assert.fail(`no local for ${k}`), v]));

// sendMediaBatch is one statement of the one-line send-message module; the slice ends with its ';'.
const mediaStart = 'const sendMediaBatch=async e=>{', mediaEnd = 'if(b.length>0){';
// The opening of sendMediaBatch with the minified names LOCALS relies on (fails if the build renames them).
const mediaShape = 'const r=e[0];const{media:c,mediaPlan:l,mediaSender:u,documentSender:f}=r;const p=r.index===0?S:void 0;' +
  'if(v){y??=l.followUpText;l.followUpText=void 0}g=!y&&_.length+e.length===b.length;';
const EFFECT = { message_effect_id: 'synthetic-effect' };
const KEYBOARD = { inline_keyboard: [[{ text: 'synthetic', callback_data: 'x' }]] };
const LONG = 'x'.repeat(1500), SHORT = 'short reply';
const networkFailure = () => Object.assign(new Error('socket reset'), { code: 'ECONNRESET' });
const forbidden = () => Object.assign(new Error('Bad Request: VOICE_MESSAGES_FORBIDDEN'), { forbidden: true });

// One sendMediaBatch call. kind: voice | audio | photo; count: number of media URLs of the reply; album: send the first
// two as one photo batch. The fake text sender (j) and media sender (k) record every Telegram call in `events`, with the
// finalMediaBatch flag g at that moment (prompt-context finality) and the request params.
function mediaHarness({ long = true, kind = 'voice', count = 1, album = false, failure, signalAborted = false, textFailure,
  replyMarkup, isSpeech, source = send } = {}) {
  const events = [], calls = [], parts = []; let id = 100;
  const text = long ? LONG : SHORT;
  const scope = vm.createContext({
    ...named(LOCALS.send, {
      finalMediaBatch: true, mediaUrls: Array.from({ length: count }, (_, i) => `synthetic-media-${i}`), sentLabels: [],
      splitFlag: false, pendingFollowUp: undefined, replyMarkup, singleUseReplyTo: true,
      text, chatId: 'synthetic', cfg: {}, ownerAgentId: 'test', account: { accountId: 'synthetic' },
      opts: { signal: { aborted: signalAborted }, promptContextProjectionPlan: { cursor: { invalidate: () => events.push('invalidate') } },
        ...(isSpeech === undefined ? {} : { isSpeech }) },
      api: {},
      sendChunkedText: async (body, label, options) => {
        events.push('text'); calls.push({ op: 'text', label, length: body.length, final: scope.g, options: { ...options, beforeFirstAccepted: undefined } });
        if (textFailure) throw textFailure;
        await options?.beforeFirstAccepted?.();
        const messageId = ++id; parts.push({ messageId, result: { message_id: messageId, chat: { id: 'synthetic' } } });
        return { messageId: String(messageId), chatId: 'synthetic', receipt: realReceipt({ results: [{ messageId: String(messageId), chatId: 'synthetic' }], kind: 'text' }) };
      },
      sender: {
        parts,
        sendMedia: async ({ sender, documentSender, requestParams, plainCaption }) => {
          events.push('media');
          calls.push({ op: sender.operation, documentSender: documentSender?.operation ?? null, final: scope.g, requestParams, plainCaption });
          if (failure) throw failure;
          const messageId = ++id;
          return { result: { message_id: messageId, chat: { id: 'synthetic' } }, messageId, acceptedParams: requestParams, plainText: plainCaption ?? '', hasInlineKeyboard: Boolean(requestParams.reply_markup), sender };
        },
        sendPhotoAlbum: async ({ files, requestParams, plainCaption }) => {
          events.push('album'); calls.push({ op: 'sendMediaGroup', files: files.length, final: scope.g, requestParams, plainCaption });
          if (failure) throw failure;
          return { parts: files.map((_, i) => { const messageId = ++id; return { result: { message_id: messageId, chat: { id: 'synthetic' } }, messageId, acceptedParams: i === 0 ? requestParams : {}, plainText: i === 0 ? plainCaption ?? '' : '', hasInlineKeyboard: false }; }) };
        },
        acceptMany: async (ps, observe) => { parts.push(...ps); for (const p of ps) await observe(p); },
        fail: e => { throw e; },
      },
    }),
    // send-message.ts: one effect per delivery, only until Telegram accepts the first message
    pendingMessageEffectParams: () => (parts.length === 0 ? EFFECT : undefined),
    buildThreadParams: include => ({ reply: include }), probeVideoDimensions: async () => undefined,
    isTelegramVoiceMessagesForbiddenError: e => e?.forbidden === true,
    isRecoverableTelegramNetworkError: realNetworkError, findTelegramRequestAuthorityError: e => e?.authority ? e : undefined,
    sendLogger: { warn: () => events.push('audio-warning') }, logVerbose: () => {},
    mediaLabel: e => e.mediaPlan.fileName || 'Attachment',
    resolveAcceptedReplyToMessageId: p => p?.reply ? 99 : undefined, toAcceptedThreadScopedParams: x => x,
    recordDeliveredPromptContext: async (message, final) => { events.push(final ? 'context-final' : 'context'); },
    recordSentMessage: async () => {},
    reportDelivery: async ({ messageId, fallbackChatId, meta, kind, onPrepared }) => onPrepared?.({ messageId: String(messageId), chatId: fallbackChatId, meta, receipt: realReceipt({ results: [{ messageId: String(messageId), chatId: fallbackChatId }], kind }) }),
    telegramCaptionDeliveryMetadata: new WeakSet(), recordActivity: () => {},
    resolveTelegramMessageIdOrThrow: r => r.message_id, buildMediaReceipt: () => ({ parts: [] }),
    createMessageReceiptFromOutboundResults: realReceipt,
    // read only when the follow-up text fails in the stock order (media first); no test takes that path, so a test
    // that does fails here by name instead of with a ReferenceError
    ...Object.fromEntries(['isChannelPartialDeliveryError', 'isTelegramEmptyContentError', 'createChannelPartialDeliveryError']
      .map(name => [name, () => { throw new Error(`harness: ${name} is not provided`); }])),
  });
  const code = sliceOnce(source, mediaStart, mediaEnd);
  assert(code.includes(mediaShape), `${SEND}: sendMediaBatch no longer has the expected minified names`);
  vm.runInContext(code + '\nglobalThis.run = sendMediaBatch;', scope);
  const label = { voice: 'voice', audio: 'audio', photo: 'photo' }[kind];
  const operation = { voice: 'sendVoice', audio: 'sendAudio', photo: 'sendPhoto' }[kind];
  const plan = () => ({ htmlCaption: long ? undefined : SHORT, plainCaption: long ? undefined : SHORT, followUpText: long ? LONG : undefined,
    deliveryKind: kind === 'photo' ? 'image' : 'audio', fileName: `${kind}.bin`, file: {} });
  const item = index => ({ mediaUrl: `synthetic-media-${index}`, index, media: { buffer: new Uint8Array() }, mediaPlan: index === 0 ? plan() : { deliveryKind: 'image', fileName: 'p.jpg', file: {} },
    mediaSender: { label, operation }, documentSender: { label: 'document', operation: 'sendDocument' } });
  const batch = album ? [item(0), item(1)] : [item(0)];
  return { scope, events, calls, run: () => scope.run(batch) };
}
// Everything observable of one run: calls in order (with params), events, the result or the error message.
async function trace(options) {
  const h = mediaHarness(options);
  let result, error;
  try { result = await h.run(); } catch (e) { error = e.message; }
  // plain data of this realm (the vm objects have other prototypes); receipts carry a wall-clock sentAt, dropped so
  // that two runs compare
  return JSON.parse(JSON.stringify({ events: h.events, calls: h.calls, result: result ?? null, error, final: h.scope.g },
    (k, v) => (k === 'sentAt' ? undefined : v)));
}

// A test, not a load-time check, so that a stock dist (OC_DIST=<stock>/dist) fails case by case.
test('the patch imports findTelegramRequestAuthorityError from the fetch-transport chunk (that function, not another export)', async () => {
  const authority = importOf(send, 'findTelegramRequestAuthorityError'); // added by the patch
  assert.equal(authority.file, FETCH);
  assert.equal((await load(authority)).name, 'findTelegramRequestAuthorityError');
});
test('long voice: the text is sent and confirmed first, then the voice without caption; receipt has both in that order', async () => {
  const h = mediaHarness(); const r = await h.run();
  assert.deepEqual(h.events, ['text', 'media', 'context-final']);
  assert.equal(h.calls[0].label, 'voice text-first send'); assert.equal(h.calls[0].length, LONG.length);
  assert.equal(h.calls[1].op, 'sendVoice'); assert.equal(h.calls[1].requestParams.caption, undefined); assert.equal(h.calls[1].plainCaption, undefined);
  assert.equal(r.messageId, '101');
  assert.deepEqual(Array.from(r.receipt.parts, p => p.kind), ['text', 'media']);
});
test('long voice: the text is not the final prompt-context part, the voice is (flag restored)', async () => {
  const h = mediaHarness(); await h.run();
  assert.equal(h.calls[0].final, false); assert.equal(h.calls[1].final, true); assert.equal(h.scope.g, true);
});
test('long voice: the message effect, the inline keyboard and the single-use reply go with the text; the voice carries none', async () => {
  const h = mediaHarness({ replyMarkup: KEYBOARD }); await h.run(); assert.deepEqual(h.events.filter(e => e === 'text' || e === 'media'), ['text', 'media']);
  const voice = h.calls[1].requestParams;
  assert.equal(voice.message_effect_id, undefined); assert.equal(voice.reply_markup, undefined); assert.equal(voice.reply, false);
  // the text sender applies keyboard, reply and effect itself (createTelegramTextSender): called without replyToAlreadyUsed
  assert.equal(h.calls[0].options?.replyToAlreadyUsed, undefined);
});
test('network failure of the voice after the confirmed text keeps the text; no second text, no audio retry', async () => {
  const t = await trace({ failure: networkFailure() });
  assert.equal(t.error, undefined); assert.equal(t.result.messageId, '101');
  assert.deepEqual(t.events, ['text', 'media', 'invalidate', 'audio-warning']);
});
test('voice-privacy rejection after the confirmed text: the upstream fallback does not send the text a second time', async () => {
  const t = await trace({ failure: forbidden() });
  assert.equal(t.error, undefined); assert.equal(t.result.messageId, '101');
  assert.deepEqual(t.events, ['text', 'media', 'invalidate', 'audio-warning']);
  assert.equal(t.calls.filter(c => c.op === 'text').length, 1);
});
test('text rejection stops before the optional voice; no hidden partial text replay', async () => {
  const h = mediaHarness({ textFailure: new Error('text failed') }); await assert.rejects(h.run(), /text failed/);
  assert.deepEqual(h.events, ['text']); assert.equal(h.scope.g, true);
});
test('cancellation, request-authority and non-network failures after the text are never swallowed', async () => {
  for (const options of [{ failure: networkFailure(), signalAborted: true }, { failure: Object.assign(networkFailure(), { authority: true }) },
    { failure: new Error('permission failure') }]) {
    const h = mediaHarness(options); await assert.rejects(h.run()); assert(!h.events.includes('audio-warning'));
    assert.deepEqual(h.events, ['text', 'media']);
  }
});
test('short voice keeps the caption path (caption, keyboard, effect, reply on the voice)', async () => {
  const h = mediaHarness({ long: false, replyMarkup: KEYBOARD }); await h.run();
  assert.deepEqual(h.events, ['media', 'context-final']);
  const p = h.calls[0].requestParams;
  assert.equal(p.caption, SHORT); assert.deepEqual(p.reply_markup, KEYBOARD); assert.equal(p.message_effect_id, EFFECT.message_effect_id); assert.equal(p.reply, true);
});
test('short voice: the upstream voice-privacy fallback still sends the text once', async () => {
  const t = await trace({ long: false, failure: forbidden() });
  assert.equal(t.error, undefined); assert.deepEqual(t.events, ['media', 'text']);
  assert.equal(t.calls[1].label, 'voice fallback text send'); assert.equal(t.calls[1].length, SHORT.length);
});
test('short voice network failure stays a failure (ambiguous, not silently accepted)', async () => {
  const t = await trace({ long: false, failure: networkFailure() }); assert.match(t.error, /socket reset/); assert.deepEqual(t.events, ['media']);
});
test('long audio (not voice) keeps the upstream order: media first, text follow-up', async () => {
  const t = await trace({ kind: 'audio' }); assert.deepEqual(t.events.filter(e => e === 'text' || e === 'media'), ['media', 'text']);
  assert.equal(t.calls[1].label, 'text follow-up send');
});
test('long voice in a multi-attachment reply keeps the upstream order: media first, text follow-up', async () => {
  const t = await trace({ count: 2 }); assert.deepEqual(t.events.filter(e => e === 'text' || e === 'media'), ['media', 'text']);
  assert.equal(t.calls[1].label, 'text follow-up send');
});
// 2026.12.22 (#232343): which sends get the document sender for a refused voice message (the fake sendMedia only
// records it; the retry itself is in sendMedia, send-prepared.ts, outside the patched module).
test('since 2026.12.22: a spoken voice reply gets no document fallback, in the text-first order too', async () => {
  for (const long of [true, false]) {
    const h = mediaHarness({ long, isSpeech: true }); await h.run();
    const voice = h.calls.find(c => c.op === 'sendVoice');
    assert.equal(voice.documentSender, null, `long=${long}`);
  }
});
test('since 2026.12.22: a voice file that is not speech, audio and photos keep the document fallback', async () => {
  for (const options of [{}, { isSpeech: false }, { long: false }, { kind: 'audio', isSpeech: true }, { kind: 'photo', isSpeech: true }]) {
    const h = mediaHarness(options); await h.run();
    assert.equal(h.calls.find(c => c.op !== 'text').documentSender, 'sendDocument', JSON.stringify(options));
  }
});
test('photo album with a short caption is unchanged', async () => {
  const t = await trace({ kind: 'photo', count: 2, album: true, long: false }); assert.deepEqual(t.events.filter(e => e !== 'context' && e !== 'context-final'), ['album']);
  assert.equal(t.calls[0].requestParams.caption, SHORT);
});
// Upstream behaviour outside the hotfix: the patched sendMediaBatch must behave exactly like the stock one.
const unchangedScenarios = {
  'short voice': { long: false, replyMarkup: KEYBOARD },
  'short voice, privacy rejection': { long: false, failure: forbidden() },
  'short spoken voice, privacy rejection': { long: false, isSpeech: true, failure: forbidden() },
  'short voice, network failure': { long: false, failure: networkFailure() },
  'long audio': { kind: 'audio', replyMarkup: KEYBOARD },
  'long audio, network failure': { kind: 'audio', failure: networkFailure() },
  'long voice of two attachments': { count: 2, replyMarkup: KEYBOARD },
  'long voice of two attachments, privacy rejection': { count: 2, failure: forbidden() },
  'long photo': { kind: 'photo', replyMarkup: KEYBOARD },
  'photo album, long text': { kind: 'photo', count: 2, album: true },
  'photo album, short caption': { kind: 'photo', count: 3, album: true, long: false, replyMarkup: KEYBOARD },
};
for (const [name, options] of Object.entries(unchangedScenarios)) {
  test(`unchanged from stock: ${name}`, { skip: !stockDir && 'set OC_STOCK_DIST' }, async () => {
    assert.deepEqual(await trace(options), await trace({ ...options, source: stockSend }));
  });
}
test('negative control: stock sends the long voice first and the text after it', { skip: !stockDir && 'set OC_STOCK_DIST' }, async () => {
  const t = await trace({ source: stockSend }); assert.deepEqual(t.events.filter(e => e === 'text' || e === 'media'), ['media', 'text']);
});
test('negative control: stock loses the long text when the voice fails on the network', { skip: !stockDir && 'set OC_STOCK_DIST' }, async () => {
  const t = await trace({ source: stockSend, failure: networkFailure() }); assert.match(t.error, /socket reset/); assert.deepEqual(t.events, ['media']);
});

// resolvedFetch is one statement of the one-line fetch-transport module; the slice ends with its ';'.
const transportStart = 'const resolvedFetch=(async(e,t)=>{', transportEnd = 'return{fetch:resolvedFetch,';
// direct: the attempts use a direct dispatcher (dispatcherPolicy.mode "direct"), for which OpenClaw (from 2026.11.13) wraps the
// dispatcher of a fresh-connection request (fetch.ts:631-669) to see whether undici started the request; the fake
// dispatcher's compose() hands the wrapped handler to sourceFetch, which reports the reset before or after
// onRequestStart (started).
async function transportHarness(method, error, source = fetchSource, { direct = false, started = true } = {}) {
  const flags = []; let calls = 0, composed = 0;
  class NotStarted extends Error {}
  const directDispatcher = () => ({ compose(wrap) { composed++; return { dispatch: wrap((_options, handler) => handler) }; } });
  const scope = vm.createContext({
    ...named(LOCALS.fetch, {
      closed: false, stickyAttemptIndex: 0, primaryProbeDue: false, captureRuntime: null,
      sourceFetch: async (_input, _init, dispatcher) => {
        calls++;
        if (calls === 1 && error) {
          if (dispatcher?.dispatch) {
            const handler = dispatcher.dispatch({}, {});
            if (started) handler.onRequestStart({}, {});
            handler.onResponseError({}, error);
          }
          throw error;
        }
        return new Response('{}');
      },
      transportAttempts: [0, 1].map(() => ({ exportAttempt: direct ? { dispatcherPolicy: { mode: 'direct' } } : {},
        createDispatcher: f => { flags.push(f); return direct ? directDispatcher() : {}; } })),
    }),
    Request, extractTelegramApiMethod: () => method,
    shouldRetryTelegramTransportFallback: () => true, isSafeToRetrySendError: realSafeRetry,
    bindTelegramTransportAuthority: source => source, getTelegramRequestAuthority: () => null,
    getAttemptCooldownError: () => null,
    expectDefined: x => x, promoteStickyAttempt: () => {}, recordAttemptFailure: () => {}, recordSuccessfulAttempt: () => {}, describeProxyTunnelFailure: () => null,
    captureHttpExchangeAsync: async () => {}, resolveRequestUrl: () => 'https://synthetic.invalid', randomUUID: () => 'synthetic',
    TelegramRequestNotStartedError: NotStarted, collectErrorCodes: e => new Set(e?.code ? [e.code] : []),
    isTelegramDownloadConnectionReset: () => false, // 2026.12.12: getFile-only retry; no case here is a getFile
  });
  vm.runInContext(sliceOnce(source, transportStart, transportEnd) + '\nglobalThis.run=resolvedFetch;', scope);
  let failed = false, notStarted = false;
  try { await scope.run('https://synthetic.invalid', {}); } catch (e) { failed = true; notStarted = e instanceof NotStarted; }
  return { calls, flags, failed, composed, notStarted };
}
test('voice reset after possible acceptance is not replayed; fresh connection requested', async () => {
  const r = await transportHarness('sendvoice', networkFailure()); assert.equal(r.calls, 1); assert.equal(r.failed, true); assert.deepEqual(r.flags, [true]);
});
test('proven pre-connect voice failure permits bounded fallback', async () => {
  const r = await transportHarness('sendvoice', Object.assign(new Error('connect refused'), { code: 'ECONNREFUSED' })); assert.equal(r.calls, 2); assert.equal(r.failed, false);
});
// From 2026.11.13 (fetch.ts:631-669): on a fresh connection with a direct dispatcher, a reset before undici started the
// request is thrown as TelegramRequestNotStartedError (safe to retry for the caller); the patch makes voice and audio
// uploads fresh-connection requests, so they get the same rule. A reset after the request started stays ambiguous.
test('since 2026.11.13: voice reset before the request started is reported as not started', async () => {
  const reset = Object.assign(new Error('socket reset'), { code: 'ECONNRESET' });
  const r = await transportHarness('sendvoice', reset, fetchSource, { direct: true, started: false });
  assert.equal(r.calls, 1); assert.equal(r.failed, true); assert.equal(r.notStarted, true);
  assert.equal(r.composed, 1); assert.deepEqual(r.flags, [true]);
});
test('since 2026.11.13: voice reset after the request started stays ambiguous and is not replayed', async () => {
  const reset = Object.assign(new Error('socket reset'), { code: 'ECONNRESET' });
  const r = await transportHarness('sendvoice', reset, fetchSource, { direct: true, started: true });
  assert.equal(r.calls, 1); assert.equal(r.failed, true); assert.equal(r.notStarted, false); assert.equal(r.composed, 1);
});
test('since 2026.11.13: control methods on a direct dispatcher keep the pooled, unwrapped dispatcher', async () => {
  const r = await transportHarness('sendchataction', undefined, fetchSource, { direct: true });
  assert.equal(r.composed, 0); assert.deepEqual(r.flags, [false]);
});
test('audio hardened; control methods retain pooled behavior', async () => {
  assert.deepEqual((await transportHarness('sendaudio')).flags, [true]);
  assert.deepEqual((await transportHarness('sendchataction')).flags, [false]);
  assert.deepEqual((await transportHarness('sendmessage')).flags, [true]);
});
test('negative control: unpatched transport replays ambiguous voice after socket reset', { skip: !stockDir && 'set OC_STOCK_DIST' }, async () => {
  const stock = fs.readFileSync(path.join(stockDir, FETCH), 'utf8');
  const r = await transportHarness('sendvoice', networkFailure(), stock);
  assert.equal(r.calls, 2); assert.equal(r.failed, false); assert.deepEqual(r.flags, [false, false]);
});
test('negative control: the unpatched transport does not wrap a voice upload on a direct dispatcher', { skip: !stockDir && 'set OC_STOCK_DIST' }, async () => {
  const stock = fs.readFileSync(path.join(stockDir, FETCH), 'utf8');
  const reset = Object.assign(new Error('socket reset'), { code: 'ECONNRESET' });
  const r = await transportHarness('sendvoice', reset, stock, { direct: true, started: false });
  assert.equal(r.composed, 0); assert.equal(r.notStarted, false); assert.equal(r.calls, 2); assert.deepEqual(r.flags, [false, false]);
});
