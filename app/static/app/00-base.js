const EMOJIS = [
  "😀","😂","😍","😎","🤔","😅","😭","🤯",
  "👍","👎","👏","🙌","🔥","🎉","❤️","🚀",
  "👀","✅","❌","⚠️","💡","📌","📎","🎙️",
  "☕","🍺","🍕","💻","🐧","🐳","🔧","⚡"
];
const QUICK_REACTIONS = ["👍", "❤️", "😂", "🔥", "👀", "✅"];
const UI_ICONS = {
  lock: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>',
  lockMd: '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>',
  bellMd: '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
  bellOff: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"/><path d="M17 17H3s3-2 3-9a4.67 4.67 0 0 1 .3-1.7"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/><path d="m2 2 20 20"/></svg>',
  bellOffMd: '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"/><path d="M17 17H3s3-2 3-9a4.67 4.67 0 0 1 .3-1.7"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/><path d="m2 2 20 20"/></svg>',
  mic: '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2"/><path d="M12 19v3"/></svg>',
  micLg: '<svg class="w-6 h-6 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2"/><path d="M12 19v3"/></svg>',
  file: '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>',
  fileLg: '<svg class="w-6 h-6 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>',
  poll: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20h16"/><rect x="6" y="10" width="3" height="7" rx="1"/><rect x="11" y="5" width="3" height="12" rx="1"/><rect x="16" y="13" width="3" height="4" rx="1"/></svg>',
  pin: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16h14v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/></svg>',
  pinSm: '<svg class="w-3 h-3 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16h14v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/></svg>',
  reply: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 14-5-5 5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/></svg>',
  edit: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>',
  trash: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>',
  clock: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  extLink: '<svg class="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7"/><path d="M7 7h10v10"/></svg>',
};
const THEMES = [
  { id: "dark", label: "Sombre" },
  { id: "light", label: "Clair" },
];
const STATUS_META = {
  online:  { dot: "bg-emerald-500", label: "En ligne" },
  away:    { dot: "bg-amber-400",   label: "Absent" },
  busy:    { dot: "bg-rose-500",    label: "Occupé" },
  offline: { dot: "bg-zinc-500",    label: "Hors ligne" },
};
const AVATAR_COLORS = ["#0f766e", "#047857", "#15803d", "#0369a1", "#1d4ed8", "#4338ca", "#6d28d9", "#7e22ce", "#be123c", "#b45309"];

const state = {
  lastMessageId: 0,
  wsConnectedOnce: false,
  wsHeartbeatTimer: null,
  wsLastPong: 0,
  me: null,
  initialized: true,
  authMode: "login",
  spaces: [],
  currentSpaceId: null,
  channels: [],
  users: [],
  statuses: {},
  isAutoAway: false,
  inactivityTimer: null,
  currentChannel: null,
  hasMoreMessages: false,
  pinnedMessages: [],
  mentionCandidates: [],
  mentionIndex: 0,
  mentionStart: -1,
  replyTo: null,
  searchOffset: 0,
  searchScope: "all",
  searchAuthor: "",
  loadingMore: false,
  unread: {},
  ws: null,
  typingTimer: null,
  recorder: null,
  voiceChunks: [],
  voiceInterval: null,
  voiceSeconds: 0,
};

const $ = (id) => document.getElementById(id);
const escapeHtml = (str) =>
  String(str).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
const formatBytes = (b) => (b < 1024 ? `${b} o` : b < 1048576 ? `${(b / 1024).toFixed(1)} Ko` : `${(b / 1048576).toFixed(1)} Mo`);

function getInitials(name = "?") {
  const parts = name.trim().split(/[\s._-]+/).filter(Boolean);
  return (parts.length >= 2 ? parts[0][0] + parts[1][0] : name.slice(0, 2)).toUpperCase();
}
function getAvatarColor(name = "") {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
  return AVATAR_COLORS[Math.abs(hash) % AVATAR_COLORS.length];
}
function getEffectiveStatus(userId) {
  return state.statuses[String(userId)] || "offline";
}

// --- 2 Thèmes (Sombre / Clair) ---
function applyTheme(themeId) {
  const found = THEMES.find((t) => t.id === themeId) || THEMES[0];
  document.documentElement.setAttribute("data-theme", found.id);
  localStorage.setItem("conv_theme", found.id);
  if ($("theme-label")) $("theme-label").textContent = found.label;
}
applyTheme(localStorage.getItem("conv_theme") || "dark");
$("btn-theme").onclick = () => {
  const cur = document.documentElement.getAttribute("data-theme") || "dark";
  const idx = THEMES.findIndex((t) => t.id === cur);
  applyTheme(THEMES[(idx + 1) % THEMES.length].id);
};

// --- Notifications & Mode Occupé / VIP ---
function playBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = 660;
    gain.gain.value = 0.05;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.12);
  } catch {}
}

function maybeNotify(msg) {
  if (!state.me || msg.user_id === state.me.id) return;
  const myStatus = getEffectiveStatus(state.me.id);
  const vips = state.me.vip_user_ids || [];
  if (myStatus === "busy" && !vips.includes(msg.user_id)) return;

  playBeep();
  if ("Notification" in window && Notification.permission === "granted" && (document.hidden || state.currentChannel?.id !== msg.channel_id)) {
    new Notification(`${msg.username}`, { body: msg.content || "Nouveau média reçu" });
  }
}

// --- Absence automatique ---
function resetInactivityTimer() {
  clearTimeout(state.inactivityTimer);
  if (!state.me) return;

  if (state.isAutoAway) {
    state.isAutoAway = false;
    if (state.ws?.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify({ type: "activity", away: false }));
    }
  }

  const mins = Number(state.me.auto_away_minutes || 0);
  if (mins > 0 && state.me.status === "online") {
    state.inactivityTimer = setTimeout(() => {
      state.isAutoAway = true;
      if (state.ws?.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify({ type: "activity", away: true }));
      }
    }, mins * 60 * 1000);
  }
}

["mousemove", "keydown", "click", "scroll"].forEach((ev) =>
  window.addEventListener(ev, resetInactivityTimer, { passive: true })
);

function isMentionedIn(text) {
  if (!state.me?.username || !text) return false;
  const escapedUser = state.me.username.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?<![a-zA-Z0-9._-])@${escapedUser}(?![a-zA-Z0-9._-])`, "i").test(text);
}

window.copyCodeBlock = async (btn) => {
  const codeEl = btn.closest("div")?.parentElement?.querySelector("code");
  if (!codeEl) return;
  try {
    await navigator.clipboard.writeText(codeEl.textContent || "");
    const old = btn.textContent;
    btn.textContent = "Copié !";
    setTimeout(() => (btn.textContent = old), 1500);
  } catch {}
};

function formatMessageText(text) {
  const codeBlocks = [];
  const inlineCodes = [];

  // 1. Extraction des blocs ```code```
  let working = String(text).replace(/```(?:[a-zA-Z0-9_-]+)?\n?([\s\S]*?)```/g, (_, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(
      `<div class="my-1.5 rounded-xl bg-app/90 border border-theme overflow-hidden">` +
        `<div class="flex items-center justify-between px-3 py-1 bg-elevated/70 border-b border-theme text-[10px] text-muted">` +
        `<span>Code</span><button type="button" data-action="copy-code" class="hover:text-accent font-medium">Copier</button></div>` +
        `<pre class="p-2.5 text-xs font-mono overflow-x-auto leading-relaxed"><code>${escapeHtml(code.replace(/\n$/, ""))}</code></pre></div>`
    );
    return `\x00CB${idx}\x00`;
  });

  // 2. Extraction du code en ligne `cmd`
  working = working.replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = inlineCodes.length;
    inlineCodes.push(`<code class="px-1.5 py-0.5 rounded bg-input border border-theme font-mono text-xs">${escapeHtml(code)}</code>`);
    return `\x00IC${idx}\x00`;
  });

  // 3. Échappement HTML strict + liens + @mentions + **gras** + *italique*
  let html = escapeHtml(working).replace(/(https?:\/\/[^\s<]+)/g, (url) => {
    if (url.includes("/conv-")) {
      return `<a href="${url}" target="_blank" rel="noopener" class="inline-flex items-center gap-1.5 ml-1 px-3 py-0.5 btn-accent rounded-full text-xs font-medium"><span>Rejoindre la visio</span>${UI_ICONS.extLink}</a>`;
    }
    return `<a href="${url}" target="_blank" rel="noopener" class="text-accent underline hover:opacity-80">${url}</a>`;
  });

  const myUsername = (state.me?.username || "").toLowerCase();
  html = html.replace(/(^|[\s(>])@([a-zA-Z0-9._-]{3,24})/g, (match, prefix, handle) => {
    const isMe = handle.toLowerCase() === myUsername;
    const cls = isMe
      ? "bg-emerald-500/20 border border-emerald-500/40 font-semibold px-1.5 py-0.5 rounded-md"
      : "text-accent font-medium";
    return `${prefix}<span class="${cls}">@${handle}</span>`;
  });

  html = html.replace(/\*\*([^\s*][^*]*?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/(?<!\*)\*([^\s*][^*]*?)\*(?!\*)/g, "<em>$1</em>");

  html = html.replace(/\x00IC(\d+)\x00/g, (_, i) => inlineCodes[Number(i)] || "");
  html = html.replace(/\x00CB(\d+)\x00/g, (_, i) => codeBlocks[Number(i)] || "");
  return html;
}

async function api(path, options = {}) {
  const isForm = options.body instanceof FormData;
  const headers = isForm ? options.headers || {} : { "Content-Type": "application/json", ...(options.headers || {}) };
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Erreur serveur");
  return data;
}

// --- Démarrage ---
async function boot() {
  initEmojiPicker();
  const inviteParam = new URLSearchParams(window.location.search).get("invite");
  try {
    state.me = await api("/api/auth/me");
    showApp();
  } catch {
    const setup = await api("/api/setup-status");
    state.initialized = setup.initialized;
    showAuth(inviteParam);
  }
}
