#!/usr/bin/env node
/**
 * Sanad Lightweight Direct-Protocol WhatsApp Bridge (Baileys v7).
 *
 * - Runs on 127.0.0.1 only, authenticated by X-Bridge-Secret header.
 * - Persists multi-file auth state in SANAD_WA_AUTH_DIR (e.g. /data/whatsapp_auth).
 * - Persists lightweight chat & contact index (supporting both @s.whatsapp.net and @lid).
 * - Exposes JSON REST endpoints:
 *     GET  /health
 *     GET  /status
 *     POST /connect
 *     POST /disconnect
 *     POST /logout
 *     GET  /chats
 *     GET  /messages?jid=...&query=...&limit=25
 *     POST /send   { recipient, text }
 * - Optionally forwards incoming messages to SANAD_WA_WEBHOOK_URL so Sanad's inbox stays live.
 * - Supports `--self-test` for build-time verification inside Docker (amd64 & arm64).
 */

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { URL } from 'node:url';
import makeWASocket, {
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  fetchLatestWaWebVersion,
  makeCacheableSignalKeyStore,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';
import QRCode from 'qrcode';

if (process.argv.includes('--self-test')) {
  if (typeof makeWASocket !== 'function' || typeof useMultiFileAuthState !== 'function') {
    console.error('Baileys exports invalid');
    process.exit(1);
  }
  const png = await QRCode.toDataURL('sanad-self-test', { width: 128 });
  if (!png.startsWith('data:image/png;base64,')) {
    console.error('QRCode self-test failed');
    process.exit(1);
  }
  console.log('Sanad WhatsApp Bridge self-test OK (Node ' + process.version + ')');
  process.exit(0);
}

const HOST = process.env.SANAD_WA_HOST || '127.0.0.1';
const PORT = Number(process.env.SANAD_WA_PORT || '8787');
const BRIDGE_SECRET = process.env.SANAD_WA_SECRET || '';
const AUTH_DIR = process.env.SANAD_WA_AUTH_DIR || path.resolve('./auth_state');
const STORE_FILE = path.join(AUTH_DIR, 'sanad_chats_cache.json');
const WEBHOOK_URL = process.env.SANAD_WA_WEBHOOK_URL || '';

const logger = pino({ level: 'silent' });

/** @type {any} */
let sock = null;
let connectionState = 'disconnected'; // disconnected | connecting | qr_ready | connected | logged_out
let latestQrDataUrl = null;
let latestQrUpdatedAt = null;
let lastError = null;
let selfInfo = null; // { id, lid, name, phone }
let reconnectTimer = null;
let intentionalDisconnect = false;
let startPromise = null;

// Persistent lightweight store: chats, contacts, messages
const store = {
  /** @type {Record<string, { jid: string, lid?: string, phone?: string, name: string, unreadCount: number, lastMessageText: string, lastMessageTs: number, isGroup: boolean }>} */
  chats: {},
  /** @type {Record<string, Array<{ id: string, jid: string, senderName: string, fromMe: boolean, text: string, ts: number }>>} */
  messages: {},
  /** @type {Record<string, string>} */
  lidToPhone: {},
};

let persistTimer = null;

function loadStore() {
  try {
    if (fs.existsSync(STORE_FILE)) {
      const raw = JSON.parse(fs.readFileSync(STORE_FILE, 'utf8'));
      if (raw && typeof raw === 'object') {
        if (raw.chats) store.chats = raw.chats;
        if (raw.messages) store.messages = raw.messages;
        if (raw.lidToPhone) store.lidToPhone = raw.lidToPhone;
      }
    }
  } catch {
    // Ignore corrupt cache; fresh cache rebuilds automatically
  }
}

function schedulePersistStore() {
  if (persistTimer) return;
  persistTimer = setTimeout(() => {
    persistTimer = null;
    try {
      fs.mkdirSync(AUTH_DIR, { recursive: true });
      // Keep top 150 chats and last 40 messages per chat to stay tiny in RAM and disk
      const sortedChatKeys = Object.keys(store.chats)
        .sort((a, b) => (store.chats[b]?.lastMessageTs || 0) - (store.chats[a]?.lastMessageTs || 0))
        .slice(0, 150);
      const trimmedChats = {};
      const trimmedMessages = {};
      for (const k of sortedChatKeys) {
        trimmedChats[k] = store.chats[k];
        if (store.messages[k]) {
          trimmedMessages[k] = store.messages[k].slice(-40);
        }
      }
      fs.writeFileSync(
        STORE_FILE,
        JSON.stringify({ chats: trimmedChats, messages: trimmedMessages, lidToPhone: store.lidToPhone }),
        'utf8'
      );
    } catch {
      // Non-fatal
    }
  }, 1500);
}

function normalizePhone(input) {
  let digits = String(input || '').replace(/[^\d+]/g, '');
  if (digits.startsWith('+')) digits = digits.slice(1);
  if (digits.startsWith('00')) digits = digits.slice(2);
  // Common Saudi local format 05xxxxxxxx -> 9665xxxxxxxx
  if (digits.length === 10 && digits.startsWith('05')) {
    digits = '966' + digits.slice(1);
  }
  return digits;
}

function extractPhoneFromJid(jid) {
  if (!jid || typeof jid !== 'string') return '';
  if (jid.endsWith('@g.us') || jid === 'status@broadcast') return '';
  const local = jid.split('@')[0].split(':')[0];
  if (jid.endsWith('@lid')) {
    return store.lidToPhone[jid] || '';
  }
  return local.replace(/\D/g, '');
}

function extractMessageText(msg) {
  const m = msg?.message;
  if (!m) return '';
  if (m.conversation) return m.conversation;
  if (m.extendedTextMessage?.text) return m.extendedTextMessage.text;
  if (m.imageMessage?.caption) return `[صورة] ${m.imageMessage.caption}`;
  if (m.imageMessage) return '[صورة]';
  if (m.videoMessage?.caption) return `[فيديو] ${m.videoMessage.caption}`;
  if (m.videoMessage) return '[فيديو]';
  if (m.documentMessage?.caption) return `[مستند: ${m.documentMessage.fileName || ''}] ${m.documentMessage.caption}`;
  if (m.documentMessage) return `[مستند: ${m.documentMessage.fileName || 'ملف'}]`;
  if (m.audioMessage) return '[رسالة صوتية]';
  if (m.stickerMessage) return '[ملصق]';
  if (m.locationMessage) return '[موقع جغرافي]';
  if (m.contactMessage) return `[جهة اتصال: ${m.contactMessage.displayName || ''}]`;
  if (m.ephemeralMessage?.message) return extractMessageText({ message: m.ephemeralMessage.message });
  if (m.viewOnceMessage?.message) return extractMessageText({ message: m.viewOnceMessage.message });
  if (m.viewOnceMessageV2?.message) return extractMessageText({ message: m.viewOnceMessageV2.message });
  return '';
}

function upsertContact(c) {
  if (!c || !c.id) return;
  const jid = c.id;
  if (jid === 'status@broadcast') return;
  const phone = c.phoneNumber ? normalizePhone(c.phoneNumber) : extractPhoneFromJid(jid);
  if (c.lid && phone) {
    store.lidToPhone[c.lid] = phone;
  }
  const displayName = c.name || c.verifiedName || c.notify || store.chats[jid]?.name || phone || jid;
  if (!store.chats[jid]) {
    store.chats[jid] = {
      jid,
      lid: c.lid || undefined,
      phone: phone || undefined,
      name: displayName,
      unreadCount: 0,
      lastMessageText: '',
      lastMessageTs: 0,
      isGroup: jid.endsWith('@g.us'),
    };
  } else {
    if (c.name || c.verifiedName || c.notify) {
      store.chats[jid].name = c.name || c.verifiedName || c.notify;
    }
    if (phone) store.chats[jid].phone = phone;
    if (c.lid) store.chats[jid].lid = c.lid;
  }
}

function recordMessage(msg, isLiveNotify = false) {
  const jid = msg?.key?.remoteJid;
  if (!jid || jid === 'status@broadcast') return null;
  const text = extractMessageText(msg).trim();
  if (!text) return null;

  const fromMe = Boolean(msg.key?.fromMe);
  const tsRaw = Number(msg.messageTimestamp || Math.floor(Date.now() / 1000));
  const ts = tsRaw > 1e12 ? Math.floor(tsRaw / 1000) : tsRaw;
  const id = String(msg.key?.id || `${ts}_${Math.random().toString(36).slice(2, 8)}`);
  const phone = extractPhoneFromJid(jid);
  const pushName = msg.pushName || '';
  const existing = store.chats[jid];
  const chatName =
    existing?.name && existing.name !== jid && existing.name !== phone
      ? existing.name
      : (!fromMe && pushName) || existing?.name || phone || jid;

  if (!store.chats[jid]) {
    store.chats[jid] = {
      jid,
      phone: phone || undefined,
      name: chatName,
      unreadCount: fromMe ? 0 : isLiveNotify ? 1 : 0,
      lastMessageText: text.slice(0, 240),
      lastMessageTs: ts,
      isGroup: jid.endsWith('@g.us'),
    };
  } else {
    if (!fromMe && pushName && (existing.name === jid || existing.name === phone)) {
      existing.name = pushName;
    }
    if (phone && !existing.phone) existing.phone = phone;
    if (ts >= (existing.lastMessageTs || 0)) {
      existing.lastMessageText = text.slice(0, 240);
      existing.lastMessageTs = ts;
    }
    if (isLiveNotify && !fromMe) {
      existing.unreadCount = (existing.unreadCount || 0) + 1;
    }
  }

  const list = (store.messages[jid] = store.messages[jid] || []);
  if (!list.some((x) => x.id === id)) {
    const entry = {
      id,
      jid,
      senderName: fromMe ? 'أنت' : pushName || store.chats[jid].name || phone || jid,
      fromMe,
      text,
      ts,
    };
    list.push(entry);
    list.sort((a, b) => a.ts - b.ts);
    if (list.length > 60) list.splice(0, list.length - 60);
    schedulePersistStore();
    return entry;
  }
  return null;
}

async function forwardIncomingToSanad(entry, chatMeta) {
  if (!WEBHOOK_URL || !entry || entry.fromMe) return;
  try {
    await fetch(WEBHOOK_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(BRIDGE_SECRET ? { 'X-Bridge-Secret': BRIDGE_SECRET } : {}),
      },
      body: JSON.stringify({
        id: entry.id,
        jid: entry.jid,
        phone: chatMeta?.phone || extractPhoneFromJid(entry.jid),
        sender_name: entry.senderName,
        chat_name: chatMeta?.name || entry.senderName,
        is_group: Boolean(chatMeta?.isGroup),
        text: entry.text,
        ts: entry.ts,
      }),
    });
  } catch {
    // Non-fatal webhook delivery failure
  }
}

function clearReconnect() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

async function resolveWaVersion() {
  try {
    const live = await fetchLatestWaWebVersion({});
    if (live?.version) return live.version;
  } catch {
    // Fallback to bundled Baileys version
  }
  try {
    const fallback = await fetchLatestBaileysVersion();
    if (fallback?.version) return fallback.version;
  } catch {
    // Use library default
  }
  return undefined;
}

async function startSocket() {
  if (startPromise) return startPromise;
  startPromise = _startSocketImpl().finally(() => {
    startPromise = null;
  });
  return startPromise;
}

async function _startSocketImpl() {
  clearReconnect();
  intentionalDisconnect = false;
  lastError = null;
  fs.mkdirSync(AUTH_DIR, { recursive: true });
  loadStore();

  if (sock) {
    try {
      sock.end(undefined);
    } catch {
      // ignore
    }
    sock = null;
  }

  connectionState = 'connecting';
  latestQrDataUrl = null;

  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const version = await resolveWaVersion();

  const socketConfig = {
    auth: {
      creds: state.creds,
      keys: makeCacheableSignalKeyStore(state.keys, logger),
    },
    logger,
    browser: Browsers.macOS('Chrome'),
    markOnlineOnConnect: false,
    syncFullHistory: false,
    generateHighQualityLinkPreview: false,
  };
  if (version) socketConfig.version = version;

  sock = makeWASocket(socketConfig);

  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', async (update) => {
    const { connection, lastDisconnect, qr } = update;

    if (qr) {
      try {
        latestQrDataUrl = await QRCode.toDataURL(qr, { width: 300, margin: 2 });
        latestQrUpdatedAt = new Date().toISOString();
        connectionState = 'qr_ready';
        lastError = null;
      } catch (e) {
        lastError = String(e?.message || e);
      }
    }

    if (connection === 'open') {
      connectionState = 'connected';
      latestQrDataUrl = null;
      lastError = null;
      const u = sock?.user;
      if (u) {
        selfInfo = {
          id: u.id || '',
          lid: u.lid || '',
          name: u.name || '',
          phone: extractPhoneFromJid(u.id || ''),
        };
      }
    } else if (connection === 'close') {
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const reasonMsg = lastDisconnect?.error?.message || `status_${statusCode || 'unknown'}`;

      if (intentionalDisconnect) {
        connectionState = 'disconnected';
        return;
      }

      if (statusCode === DisconnectReason.loggedOut || statusCode === 401) {
        connectionState = 'logged_out';
        latestQrDataUrl = null;
        selfInfo = null;
        lastError = 'تم تسجيل الخروج من واتساب. امسح رمز QR من جديد لإعادة الربط.';
        return;
      }

      connectionState = 'connecting';
      lastError = reasonMsg;
      clearReconnect();
      reconnectTimer = setTimeout(() => {
        if (!intentionalDisconnect) {
          startSocket().catch((err) => {
            lastError = String(err?.message || err);
            connectionState = 'disconnected';
          });
        }
      }, 3500);
    }
  });

  sock.ev.on('messaging-history.set', ({ chats, contacts, messages }) => {
    for (const c of contacts || []) upsertContact(c);
    for (const ch of chats || []) {
      if (!ch?.id || ch.id === 'status@broadcast') continue;
      const phone = extractPhoneFromJid(ch.id);
      const prev = store.chats[ch.id];
      store.chats[ch.id] = {
        jid: ch.id,
        phone: prev?.phone || phone || undefined,
        name: ch.name || prev?.name || phone || ch.id,
        unreadCount: Number(ch.unreadCount || prev?.unreadCount || 0),
        lastMessageText: prev?.lastMessageText || '',
        lastMessageTs: Number(ch.conversationTimestamp || prev?.lastMessageTs || 0),
        isGroup: ch.id.endsWith('@g.us'),
      };
    }
    for (const m of messages || []) recordMessage(m, false);
    schedulePersistStore();
  });

  sock.ev.on('contacts.upsert', (contacts) => {
    for (const c of contacts || []) upsertContact(c);
    schedulePersistStore();
  });

  sock.ev.on('contacts.update', (contacts) => {
    for (const c of contacts || []) upsertContact(c);
    schedulePersistStore();
  });

  sock.ev.on('chats.upsert', (chats) => {
    for (const ch of chats || []) {
      if (!ch?.id || ch.id === 'status@broadcast') continue;
      const phone = extractPhoneFromJid(ch.id);
      const prev = store.chats[ch.id];
      store.chats[ch.id] = {
        jid: ch.id,
        phone: prev?.phone || phone || undefined,
        name: ch.name || prev?.name || phone || ch.id,
        unreadCount: Number(ch.unreadCount ?? prev?.unreadCount ?? 0),
        lastMessageText: prev?.lastMessageText || '',
        lastMessageTs: Number(ch.conversationTimestamp || prev?.lastMessageTs || 0),
        isGroup: ch.id.endsWith('@g.us'),
      };
    }
    schedulePersistStore();
  });

  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    const isLive = type === 'notify';
    for (const msg of messages || []) {
      const entry = recordMessage(msg, isLive);
      if (isLive && entry && !entry.fromMe) {
        await forwardIncomingToSanad(entry, store.chats[entry.jid]);
      }
    }
  });
}

async function resolveRecipientJid(recipient) {
  const raw = String(recipient || '').trim();
  if (!raw) throw new Error('لم يُحدد المستلم');

  if (raw.includes('@s.whatsapp.net') || raw.includes('@lid') || raw.includes('@g.us')) {
    return { jid: raw, displayName: store.chats[raw]?.name || raw };
  }

  // 1. Exact or fuzzy match against known chats/contacts by name or phone
  const qLower = raw.toLowerCase();
  const qDigits = normalizePhone(raw);
  const chatList = Object.values(store.chats);

  // Prefer exact name match, then substring name match, then phone match
  const exactName = chatList.find((c) => (c.name || '').trim().toLowerCase() === qLower);
  if (exactName) return { jid: exactName.jid, displayName: exactName.name };

  if (qDigits.length >= 7) {
    const byPhone = chatList.find((c) => c.phone && c.phone.endsWith(qDigits.slice(-9)));
    if (byPhone) return { jid: byPhone.jid, displayName: byPhone.name };
  }

  const partialName = chatList.find((c) => (c.name || '').toLowerCase().includes(qLower));
  if (partialName) return { jid: partialName.jid, displayName: partialName.name };

  // 2. If recipient looks like a phone number, verify via WhatsApp onWhatsApp() or build @s.whatsapp.net
  if (qDigits.length >= 8) {
    if (sock && typeof sock.onWhatsApp === 'function') {
      try {
        const check = await sock.onWhatsApp(qDigits);
        if (Array.isArray(check) && check[0]?.exists && check[0]?.jid) {
          return { jid: check[0].jid, displayName: raw };
        }
      } catch {
        // Fallback to standard JID
      }
    }
    return { jid: `${qDigits}@s.whatsapp.net`, displayName: raw };
  }

  throw new Error(
    `لم يتم العثور على جهة اتصال باسم «${raw}» في محادثات واتساب المتزامنة. اذكر رقم الجوال بصيغة دولية (مثل 9665...) أو الاسم كما يظهر في واتساب.`
  );
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > 1024 * 1024) {
        reject(new Error('Payload too large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8').trim();
      if (!raw) return resolve({});
      try {
        resolve(JSON.parse(raw));
      } catch (e) {
        reject(new Error('Invalid JSON body'));
      }
    });
    req.on('error', reject);
  });
}

function sendJson(res, statusCode, data) {
  const payload = JSON.stringify(data);
  res.writeHead(statusCode, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(payload),
  });
  res.end(payload);
}

const server = http.createServer(async (req, res) => {
  try {
    const parsedUrl = new URL(req.url || '/', `http://${HOST}:${PORT}`);
    const pathname = parsedUrl.pathname;

    if (pathname === '/health') {
      return sendJson(res, 200, { ok: true, state: connectionState });
    }

    if (BRIDGE_SECRET && req.headers['x-bridge-secret'] !== BRIDGE_SECRET) {
      return sendJson(res, 401, { ok: false, error: 'Unauthorized' });
    }

    if (req.method === 'GET' && pathname === '/status') {
      return sendJson(res, 200, {
        ok: true,
        state: connectionState,
        connected: connectionState === 'connected',
        qr_data_url: latestQrDataUrl,
        qr_updated_at: latestQrUpdatedAt,
        self: selfInfo,
        chats_count: Object.keys(store.chats).length,
        last_error: lastError,
      });
    }

    if (req.method === 'POST' && pathname === '/connect') {
      if (connectionState === 'connected') {
        return sendJson(res, 200, { ok: true, state: connectionState, self: selfInfo });
      }
      // If previously logged out, wipe stale credentials so a fresh QR generates immediately
      if (connectionState === 'logged_out') {
        try {
          for (const f of fs.readdirSync(AUTH_DIR)) {
            if (f !== path.basename(STORE_FILE)) {
              fs.rmSync(path.join(AUTH_DIR, f), { recursive: true, force: true });
            }
          }
        } catch {
          // ignore
        }
      }
      startSocket().catch((err) => {
        lastError = String(err?.message || err);
        connectionState = 'disconnected';
      });
      return sendJson(res, 200, { ok: true, state: 'connecting' });
    }

    if (req.method === 'POST' && pathname === '/disconnect') {
      intentionalDisconnect = true;
      clearReconnect();
      if (sock) {
        try {
          sock.end(undefined);
        } catch {
          // ignore
        }
        sock = null;
      }
      connectionState = 'disconnected';
      latestQrDataUrl = null;
      return sendJson(res, 200, { ok: true, state: connectionState });
    }

    if (req.method === 'POST' && pathname === '/logout') {
      intentionalDisconnect = true;
      clearReconnect();
      if (sock) {
        try {
          await sock.logout();
        } catch {
          try {
            sock.end(undefined);
          } catch {
            // ignore
          }
        }
        sock = null;
      }
      try {
        fs.rmSync(AUTH_DIR, { recursive: true, force: true });
      } catch {
        // ignore
      }
      store.chats = {};
      store.messages = {};
      store.lidToPhone = {};
      selfInfo = null;
      latestQrDataUrl = null;
      connectionState = 'disconnected';
      lastError = null;
      return sendJson(res, 200, { ok: true, state: connectionState });
    }

    if (req.method === 'GET' && pathname === '/chats') {
      const limit = Math.min(Number(parsedUrl.searchParams.get('limit') || '25'), 100);
      const query = (parsedUrl.searchParams.get('query') || '').trim().toLowerCase();
      let list = Object.values(store.chats).sort(
        (a, b) => (b.lastMessageTs || 0) - (a.lastMessageTs || 0)
      );
      if (query) {
        list = list.filter(
          (c) =>
            (c.name || '').toLowerCase().includes(query) ||
            (c.phone || '').includes(query) ||
            (c.lastMessageText || '').toLowerCase().includes(query)
        );
      }
      return sendJson(res, 200, {
        ok: true,
        connected: connectionState === 'connected',
        chats: list.slice(0, limit),
      });
    }

    if (req.method === 'GET' && pathname === '/messages') {
      const target = (parsedUrl.searchParams.get('jid') || parsedUrl.searchParams.get('recipient') || '').trim();
      const limit = Math.min(Number(parsedUrl.searchParams.get('limit') || '20'), 60);
      if (!target) {
        // Return latest messages across all chats
        const all = Object.values(store.messages)
          .flat()
          .sort((a, b) => b.ts - a.ts)
          .slice(0, limit);
        return sendJson(res, 200, { ok: true, messages: all });
      }
      let resolvedJid = target;
      if (!store.messages[resolvedJid]) {
        try {
          const r = await resolveRecipientJid(target);
          resolvedJid = r.jid;
        } catch {
          return sendJson(res, 200, { ok: true, jid: target, messages: [] });
        }
      }
      const msgs = (store.messages[resolvedJid] || []).slice(-limit);
      return sendJson(res, 200, {
        ok: true,
        jid: resolvedJid,
        chat: store.chats[resolvedJid] || null,
        messages: msgs,
      });
    }

    if (req.method === 'POST' && pathname === '/send') {
      if (connectionState !== 'connected' || !sock) {
        return sendJson(res, 503, {
          ok: false,
          error: 'جسر واتساب غير متصل حالياً. امسح رمز QR من صفحة الحسابات والخدمات أولاً.',
        });
      }
      const body = await readJsonBody(req);
      const recipient = String(body.recipient || '').trim();
      const text = String(body.text || '').trim();
      if (!recipient || !text) {
        return sendJson(res, 400, { ok: false, error: 'يجب تحديد المستلم ونص الرسالة' });
      }
      const resolved = await resolveRecipientJid(recipient);
      const sent = await sock.sendMessage(resolved.jid, { text });
      if (sent) {
        recordMessage(sent, false);
      }
      return sendJson(res, 200, {
        ok: true,
        jid: resolved.jid,
        recipient_name: resolved.displayName,
        message_id: sent?.key?.id || null,
      });
    }

    return sendJson(res, 404, { ok: false, error: 'Not found' });
  } catch (err) {
    return sendJson(res, 500, { ok: false, error: String(err?.message || err) });
  }
});

// Auto-connect on boot if credentials already exist in AUTH_DIR
loadStore();
server.listen(PORT, HOST, () => {
  console.log(`Sanad WhatsApp Bridge listening on http://${HOST}:${PORT}`);
  if (fs.existsSync(path.join(AUTH_DIR, 'creds.json'))) {
    startSocket().catch((err) => {
      lastError = String(err?.message || err);
      connectionState = 'disconnected';
    });
  }
});

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    intentionalDisconnect = true;
    clearReconnect();
    try {
      sock?.end(undefined);
    } catch {
      // ignore
    }
    server.close(() => process.exit(0));
  });
}
