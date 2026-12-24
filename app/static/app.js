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

// --- Authentification ---
function showAuth(inviteCode = null) {
  $("app-view").classList.add("hidden");
  $("auth-view").classList.remove("hidden");
  if (!state.initialized) {
    state.authMode = "register";
    $("auth-tabs").classList.add("hidden");
    $("auth-subtitle").textContent = "Première configuration : crée le compte administrateur.";
    $("invite-field").classList.add("hidden");
    $("auth-submit").textContent = "Créer le compte admin";
  } else if (inviteCode) {
    switchAuthMode("register");
    $("auth-invite").value = inviteCode;
  } else {
    switchAuthMode("login");
  }
}

function switchAuthMode(mode) {
  state.authMode = mode;
  $("auth-error").classList.add("hidden");
  const isReg = mode === "register";
  $("tab-login").className = `flex-1 py-1.5 text-sm rounded-lg transition ${!isReg ? "bg-elevated font-medium" : "text-muted"}`;
  $("tab-register").className = `flex-1 py-1.5 text-sm rounded-lg transition ${isReg ? "bg-elevated font-medium" : "text-muted"}`;
  $("invite-field").classList.toggle("hidden", !isReg || !state.initialized);
  $("auth-submit").textContent = isReg ? "Créer mon compte" : "Se connecter";
}

$("tab-login").onclick = () => switchAuthMode("login");
$("tab-register").onclick = () => switchAuthMode("register");

$("auth-form").onsubmit = async (e) => {
  e.preventDefault();
  $("auth-error").classList.add("hidden");
  const endpoint = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  try {
    const res = await api(endpoint, {
      method: "POST",
      body: JSON.stringify({
        username: $("auth-username").value,
        password: $("auth-password").value,
        invite_code: $("auth-invite").value || null,
        totp_code: $("auth-totp")?.value || null,
      }),
    });
    if (res.requires_2fa) {
      $("totp-field").classList.remove("hidden");
      $("auth-submit").textContent = "Vérifier le code 2FA";
      $("auth-totp").focus();
      return;
    }
    state.me = res;
    history.replaceState({}, "", "/");
    showApp();
  } catch (err) {
    $("auth-error").textContent = err.message;
    $("auth-error").classList.remove("hidden");
  }
};

$("btn-logout").onclick = async () => {
  await api("/api/auth/logout", { method: "POST" });
  if (state.ws) state.ws.close();
  location.reload();
};

// --- Application principale ---
function renderAvatarBox(el, label, avatarUrl) {
  if (!el) return;
  if (avatarUrl) {
    el.innerHTML = `<img src="${escapeHtml(avatarUrl)}" alt="" class="w-full h-full object-cover" />`;
    el.style.backgroundColor = "transparent";
  } else {
    el.textContent = getInitials(label);
    el.style.backgroundColor = getAvatarColor(label);
  }
}

function renderMeFooter() {
  const label = state.me.display_name || state.me.username;
  const eff = getEffectiveStatus(state.me.id) || state.me.status || "online";
  const meta = STATUS_META[eff] || STATUS_META.online;
  const roleLabel = state.me.role === "admin" ? "Administrateur" : "Membre";
  $("me-username").textContent = label;
  $("me-role").textContent = state.me.bio ? `${roleLabel} • ${state.me.bio}` : roleLabel;
  $("me-role").title = `${roleLabel} • ${meta.label}`;
  renderAvatarBox($("me-avatar"), label, state.me.avatar_url);
  renderAvatarBox($("prof-avatar-preview"), label, state.me.avatar_url);
  if ($("btn-avatar-delete")) $("btn-avatar-delete").classList.toggle("hidden", !state.me.avatar_url);
  $("me-status-dot").className = `absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full border-2 border-[var(--bg-sidebar)] ${meta.dot}`;
  $("me-status-dot").title = meta.label;
}

async function showApp() {
  $("auth-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  if ("Notification" in window && Notification.permission === "default") {
    Notification.requestPermission().catch(() => {});
  }
  renderMeFooter();
  if (state.me.role === "admin") $("btn-admin").classList.remove("hidden");

  await refreshData();
  const firstPublic = state.channels.find((c) => c.type !== "dm");
  if (firstPublic) await selectChannel(firstPublic);
  connectWS();
  resetInactivityTimer();
}

async function refreshData() {
  const spaces = await api("/api/spaces");
  state.spaces = spaces;
  if (!state.currentSpaceId || !spaces.find((s) => s.id === state.currentSpaceId)) {
    state.currentSpaceId = spaces[0]?.id || 1;
  }
  const sid = state.currentSpaceId;
  const [channels, users] = await Promise.all([
    api(`/api/channels?space_id=${sid}`),
    api(`/api/users?space_id=${sid}`),
  ]);
  state.channels = channels;
  state.users = users;
  users.forEach((u) => (state.statuses[String(u.id)] = u.effective_status || "offline"));
  const meUser = users.find((u) => u.id === state.me.id);
  if (meUser) state.me.avatar_url = meUser.avatar_url || "";
  channels.forEach((c) => {
    if (state.currentChannel?.id === c.id) {
      state.unread[c.id] = 0;
    } else {
      state.unread[c.id] = c.unread_count || 0;
    }
  });
  renderSpacesRail();
  renderSidebar();
  renderMeFooter();
  if (state.currentChannel && !channels.find((c) => c.id === state.currentChannel.id)) {
    const fallback = channels.find((c) => c.type !== "dm");
    if (fallback) await selectChannel(fallback);
  }
}

function renderSidebar() {
  const chanList = $("channels-list");
  chanList.innerHTML = "";
  state.channels
    .filter((c) => c.type !== "dm")
    .forEach((c) => {
      const active = state.currentChannel?.id === c.id;
      const unread = state.unread[c.id] || 0;
      const li = document.createElement("li");
      li.innerHTML = `
        <button class="w-full flex items-center justify-between px-3 py-2 rounded-xl text-sm border border-transparent transition ${
          active ? "item-active font-medium" : "text-muted item-hover"
        }">
          <span class="flex items-center gap-1.5 min-w-0"><span class="opacity-60 shrink-0 inline-flex items-center justify-center w-3.5">${c.type === "private" ? UI_ICONS.lock : "#"}</span><span class="truncate">${escapeHtml(c.name)}</span>${c.muted ? `<span class="opacity-60 shrink-0 inline-flex items-center" aria-label="En sourdine" title="Canal en sourdine">${UI_ICONS.bellOff}</span>` : ""}</span>
          ${unread ? `<span class="${c.muted ? "bg-elevated text-muted" : "btn-accent"} text-[11px] px-2 py-0.2 rounded-full font-semibold">${unread}</span>` : ""}
        </button>`;
      li.querySelector("button").onclick = () => selectChannel(c);
      chanList.appendChild(li);
    });

  const userList = $("users-list");
  userList.innerHTML = "";
  const meEntry = state.users.find((u) => u.id === state.me.id);
  const others = state.users.filter((u) => u.id !== state.me.id);
  const orderedUsers = meEntry ? [meEntry, ...others] : others;
  orderedUsers.forEach((u) => {
      const isSelf = u.id === state.me.id;
      const dmChan = state.channels.find((c) => c.type === "dm" && c.dm_user_id === u.id);
      const active = dmChan && state.currentChannel?.id === dmChan.id;
      const unread = dmChan ? state.unread[dmChan.id] || 0 : 0;
      const eff = getEffectiveStatus(u.id);
      const meta = STATUS_META[eff] || STATUS_META.offline;
      const label = u.display_name || u.username;
      const tipPrefix = isSelf ? "Notes personnelles • " : (u.bio ? u.bio + " • " : "");
      const avatarInner = u.avatar_url
        ? `<img src="${escapeHtml(u.avatar_url)}" alt="" class="w-7 h-7 rounded-xl object-cover" />`
        : `<span class="w-7 h-7 rounded-xl flex items-center justify-center text-[11px] font-bold text-white" style="background:${getAvatarColor(label)}">${getInitials(label)}</span>`;
      const li = document.createElement("li");
      li.innerHTML = `
        <button title="${escapeHtml(tipPrefix + meta.label)}" class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-xl text-sm border border-transparent transition ${
          active ? "item-active font-medium" : "text-muted item-hover"
        }">
          <span class="flex items-center gap-2.5 truncate">
            <span class="relative shrink-0">
              ${avatarInner}
              <span class="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border-2 border-[var(--bg-sidebar)] ${meta.dot}"></span>
            </span>
            <span class="truncate">${escapeHtml(label)}${isSelf ? ' <span class="text-[11px] text-muted">(moi)</span>' : ""}</span>
          </span>
          ${unread ? `<span class="btn-accent text-[11px] px-2 rounded-full font-semibold">${unread}</span>` : ""}
        </button>`;
      li.querySelector("button").onclick = async () => {
        const ch = await api(`/api/dm/${u.id}?space_id=${state.currentSpaceId || 1}`, { method: "POST" });
        if (!state.channels.find((c) => c.id === ch.id)) state.channels.push(ch);
        await selectChannel(ch);
      };
      userList.appendChild(li);
    });
}

async function fetchChannelMessages(channelId, beforeId = null) {
  const qs = beforeId ? `?limit=50&before_id=${beforeId}` : "?limit=50";
  const res = await fetch(`/api/channels/${channelId}/messages${qs}`);
  const data = await res.json().catch(() => []);
  if (!res.ok) throw new Error(data.detail || "Erreur de chargement");
  return {
    messages: data,
    hasMore: res.headers.get("X-Has-More") === "true",
  };
}

function renderLoadMoreHeader(box) {
  let wrap = $("load-more-wrap");
  if (!state.hasMoreMessages) {
    if (wrap) wrap.remove();
    return;
  }
  if (!wrap) {
    wrap = document.createElement("div");
    wrap.id = "load-more-wrap";
    wrap.className = "flex justify-center pb-2";
    wrap.innerHTML = `<button type="button" id="btn-load-more" class="px-3.5 py-1.5 bg-elevated hover:opacity-85 border border-theme rounded-full text-xs font-medium transition">Charger les messages plus anciens</button>`;
    wrap.querySelector("button").onclick = loadOlderMessages;
    box.prepend(wrap);
  }
}

async function loadOlderMessages() {
  if (!state.currentChannel || !state.hasMoreMessages || state.loadingMore) return;
  const box = $("messages-box");
  const firstMsgEl = box.querySelector("[data-msg-id]");
  const oldestId = firstMsgEl ? Number(firstMsgEl.dataset.msgId) : null;
  if (!oldestId) return;

  state.loadingMore = true;
  const btn = $("btn-load-more");
  if (btn) btn.textContent = "Chargement...";
  const prevHeight = box.scrollHeight;
  try {
    const { messages, hasMore } = await fetchChannelMessages(state.currentChannel.id, oldestId);
    state.hasMoreMessages = hasMore;
    renderLoadMoreHeader(box);
    const anchor = $("load-more-wrap")?.nextSibling || box.firstChild;
    messages.forEach((m) => {
      box.insertBefore(buildMessageElement(m), anchor);
    });
    box.scrollTop = box.scrollHeight - prevHeight;
  } finally {
    state.loadingMore = false;
    if ($("btn-load-more")) $("btn-load-more").textContent = "Charger les messages plus anciens";
  }
}

window.replyToMessage = (msgId, username, preview) => {
  state.replyTo = { id: msgId, username, content: preview || "Pièce jointe" };
  $("reply-target-author").textContent = username;
  $("reply-target-text").textContent = state.replyTo.content.replace(/\s+/g, " ").slice(0, 90);
  $("reply-banner").classList.remove("hidden");
  $("message-input").value = loadChannelDraft(channel.id);
  if (window.innerWidth >= 768) $("message-input").focus();
};

function clearReplyTarget() {
  state.replyTo = null;
  if ($("reply-banner")) $("reply-banner").classList.add("hidden");
}
if ($("btn-cancel-reply")) $("btn-cancel-reply").onclick = clearReplyTarget;

function getDraftStorageKey(channelId) {
  return `conv_draft_${channelId}`;
}

function saveChannelDraft(channelId, value) {
  if (!channelId) return;
  try {
    const key = getDraftStorageKey(channelId);
    if (value && value.trim()) {
      localStorage.setItem(key, value);
    } else {
      localStorage.removeItem(key);
    }
  } catch {}
}

function loadChannelDraft(channelId) {
  if (!channelId) return "";
  try {
    return localStorage.getItem(getDraftStorageKey(channelId)) || "";
  } catch {
    return "";
  }
}

function clearChannelDraft(channelId) {
  if (!channelId) return;
  try {
    localStorage.removeItem(getDraftStorageKey(channelId));
  } catch {}
}

async function selectChannel(channel) {
  if (typeof closeMobileSidebar === "function") {
    closeMobileSidebar(false);
  }
  if (state.currentChannel && $("message-input")) {
    saveChannelDraft(state.currentChannel.id, $("message-input").value);
  }
  clearReplyTarget();
  state.currentChannel = channel;
  state.unread[channel.id] = 0;
  $("current-channel-prefix").innerHTML = channel.type === "dm" ? "@" : channel.type === "private" ? UI_ICONS.lockMd : "#";
  $("current-channel-name").textContent = channel.name;
  $("typing-indicator").textContent = "";

  renderSidebar();
  await loadPinnedMessages(channel.id);

  const { messages, hasMore } = await fetchChannelMessages(channel.id);
  state.hasMoreMessages = hasMore;
  const box = $("messages-box");
  box.innerHTML = "";
  renderLoadMoreHeader(box);
  messages.forEach(appendMessage);
  box.scrollTop = box.scrollHeight;
  $("message-input").focus();
}

function renderAttachments(attachments = []) {
  if (!attachments.length) return "";
  return `<div class="mt-2 space-y-1.5">${attachments
    .map((a) => {
      const url = `/api/files/${a.id}`;
      if (a.is_voice || a.mime_type.startsWith("audio/")) {
        return `<div class="inline-flex items-center gap-2 max-w-full bg-input border border-theme rounded-2xl p-2"><span class="text-muted pl-1 shrink-0 inline-flex items-center">${UI_ICONS.mic}</span><audio controls src="${url}" class="h-8 min-w-0 max-w-[11rem] sm:max-w-xs"></audio><button type="button" data-action="toggle-audio-speed" aria-label="Vitesse de lecture vocale" title="Changer la vitesse de lecture (1x / 1.5x / 2x)" class="px-2 py-1 rounded-lg bg-elevated border border-theme text-[11px] font-mono font-semibold text-accent hover:opacity-85 shrink-0">1x</button></div>`;
      }
      if (a.mime_type.startsWith("image/")) {
        return `<div><button type="button" data-action="open-lightbox" data-src="${url}" data-filename="${escapeHtml(a.filename)}" aria-label="Agrandir l'image ${escapeHtml(a.filename)}" class="group/img relative block text-left focus:outline-none focus:ring-2 focus:ring-emerald-500 rounded-2xl"><img src="${url}" alt="${escapeHtml(a.filename)}" class="max-h-64 rounded-2xl border border-theme shadow-sm cursor-zoom-in transition group-hover/img:opacity-95" /></button></div>`;
      }
      return `<div><a href="${url}" download="${escapeHtml(a.filename)}" class="inline-flex items-center gap-2 bg-input hover:opacity-85 border border-theme rounded-xl px-3.5 py-2 text-xs text-accent"><span class="inline-flex items-center gap-1.5">${UI_ICONS.file}<span>${escapeHtml(a.filename)}</span></span><span class="text-muted">(${formatBytes(a.size)})</span></a></div>`;
    })
    .join("")}</div>`;
}

function renderPollHtml(poll) {
  if (!poll) return "";
  const totalVotes = (poll.options || []).reduce((acc, o) => acc + (Number(o.votes) || 0), 0);
  const canClose = !poll.closed && (poll.created_by === state.me?.id || state.me?.role === "admin");
  const modeLabel = poll.multiple ? "Choix multiple" : "Choix unique";
  const optionsHtml = (poll.options || [])
    .map((opt) => {
      const voters = opt.voter_ids || [];
      const voted = voters.includes(state.me?.id);
      const count = Number(opt.votes) || 0;
      const pct = totalVotes > 0 ? Math.round((count / totalVotes) * 100) : 0;
      return `<button type="button" data-action="vote-poll" data-poll-id="${poll.id}" data-option-id="${opt.id}" aria-pressed="${voted}" ${poll.closed ? "disabled" : ""} class="relative w-full text-left overflow-hidden rounded-xl border px-3 py-2 text-xs transition ${
        voted ? "border-emerald-500/70 bg-emerald-500/10 font-medium" : "border-theme bg-surface/80 hover:opacity-90"
      } ${poll.closed ? "cursor-default opacity-90" : ""}">
        <div class="absolute inset-y-0 left-0 bg-emerald-500/15 pointer-events-none transition-all" style="width:${pct}%"></div>
        <div class="relative flex items-center justify-between gap-2">
          <span class="truncate">${voted ? "✓ " : ""}${escapeHtml(opt.label)}</span>
          <span class="text-[11px] font-mono text-muted shrink-0">${count} (${pct}%)</span>
        </div>
      </button>`;
    })
    .join("");

  return `<div class="mt-2 w-full max-w-md bg-input border border-theme rounded-2xl p-3.5 space-y-2.5">
    <div class="flex items-center justify-between gap-2 text-[11px] text-muted">
      <span class="inline-flex items-center gap-1.5">${UI_ICONS.poll}<span>Sondage • ${modeLabel}${poll.closed ? " • Clôturé" : ""}</span></span>
      ${canClose ? `<button type="button" data-action="close-poll" data-poll-id="${poll.id}" class="text-rose-400 hover:underline font-medium">Clôturer</button>` : ""}
    </div>
    <div class="text-sm font-semibold">${escapeHtml(poll.question)}</div>
    <div class="space-y-1.5">${optionsHtml}</div>
    <div class="text-[11px] text-muted">${poll.total_voters} participant${poll.total_voters > 1 ? "s" : ""}</div>
  </div>`;
}

function renderReactionsHtml(msgId, reactions = {}) {
  const entries = Object.entries(reactions);
  if (!entries.length) return "";
  return entries
    .map(([emoji, users]) => {
      const mine = users.some((u) => u.user_id === state.me.id);
      const title = users.map((u) => u.username).join(", ");
      return `<button type="button" data-action="toggle-reaction" data-msg-id="${Number(msgId)}" data-emoji="${escapeHtml(emoji)}" title="${escapeHtml(title)}" class="px-2.5 py-0.5 rounded-full text-xs border transition ${mine ? "item-active font-medium" : "bg-input border-theme text-muted"}">${escapeHtml(emoji)} <span class="ml-0.5 text-[11px]">${users.length}</span></button>`;
    })
    .join("");
}

window.toggleReaction = async (msgId, emoji) => { await api(`/api/messages/${msgId}/reactions`, { method: "POST", body: JSON.stringify({ emoji }) }); };
window.deleteMessage = async (msgId) => { if (!confirm("Supprimer ce message ?")) return; await api(`/api/messages/${msgId}`, { method: "DELETE" }); };

window.togglePin = async (msgId) => {
  try {
    await api(`/api/messages/${msgId}/pin`, { method: "POST" });
  } catch (err) {
    alert(err.message);
  }
};

window.scrollToMessage = (msgId) => {
  const el = $(`msg-${msgId}`);
  if (!el) return;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add("ring-2", "ring-amber-400/60");
  setTimeout(() => el.classList.remove("ring-2", "ring-amber-400/60"), 1600);
};

async function loadPinnedMessages(channelId) {
  try {
    state.pinnedMessages = await api(`/api/channels/${channelId}/pins`);
  } catch {
    state.pinnedMessages = [];
  }
  renderPinnedBar();
}

function renderPinnedBar() {
  const bar = $("pinned-bar");
  if (!bar) return;
  if (!state.pinnedMessages.length) {
    bar.classList.add("hidden");
    bar.innerHTML = "";
    return;
  }
  bar.classList.remove("hidden");
  bar.innerHTML = `
    <div class="flex items-center justify-between gap-2 mb-1">
      <span class="inline-flex items-center gap-1.5 font-semibold text-amber-400">${UI_ICONS.pin}<span>${state.pinnedMessages.length} message${state.pinnedMessages.length > 1 ? "s" : ""} épinglé${state.pinnedMessages.length > 1 ? "s" : ""}</span></span>
    </div>
    <div class="max-h-24 overflow-y-auto space-y-1">
      ${state.pinnedMessages
        .map((m) => {
          const preview = (m.content || "Pièce jointe").replace(/\s+/g, " ").slice(0, 110);
          return `<div class="flex items-center justify-between gap-2 bg-input/80 border border-theme rounded-xl px-2.5 py-1">
            <button type="button" data-action="scroll-msg" data-target-id="${m.id}" class="flex-1 text-left truncate hover:opacity-80">
              <strong class="text-accent">${escapeHtml(m.username)}</strong> : <span class="text-muted">${escapeHtml(preview)}</span>
            </button>
            <button type="button" data-action="toggle-pin" data-msg-id="${m.id}" aria-label="Désépingler" title="Désépingler" class="text-muted hover:text-rose-400 px-1">✕</button>
          </div>`;
        })
        .join("")}
    </div>`;
}

window.editMessage = async (msgId) => {
  const el = $(`msg-${msgId}`);
  if (!el) return;
  const current = el.dataset.rawContent || "";
  const updated = prompt("Modifier le message :", current);
  if (updated === null) return;
  const trimmed = updated.trim();
  if (!trimmed || trimmed === current) return;
  try {
    await api(`/api/messages/${msgId}`, {
      method: "PATCH",
      body: JSON.stringify({ content: trimmed }),
    });
  } catch (err) {
    alert(err.message);
  }
};

function buildMessageElement(msg) {
  const time = new Date(msg.created_at + "Z").toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const canEdit = !msg.is_webhook && msg.user_id === state.me.id;
  const canDelete = msg.user_id === state.me.id || state.me.role === "admin";
  const mentioned = isMentionedIn(msg.content);
  const div = document.createElement("div");
  div.id = `msg-${msg.id}`;
  div.dataset.msgId = String(msg.id);
  div.dataset.username = msg.username || "";
  div.dataset.rawContent = msg.content || "";
  div.className = `group relative flex items-start gap-3 px-3 py-2 rounded-2xl transition ${
    mentioned ? "bg-emerald-500/10 border border-emerald-500/30" : "item-hover"
  }`;
  div.innerHTML = `
    <div class="flex opacity-0 pointer-events-none group-hover:opacity-100 group-hover:pointer-events-auto focus-within:opacity-100 focus-within:pointer-events-auto transition-opacity absolute right-3 -top-3 bg-surface border border-theme rounded-full px-1.5 py-0.5 gap-0.5 shadow-lg">
      ${QUICK_REACTIONS.map((e) => `<button type="button" data-action="toggle-reaction" data-msg-id="${msg.id}" data-emoji="${e}" aria-label="Réagir avec ${e}" title="Réagir avec ${e}" class="item-hover rounded-full px-1.5 py-0.5 text-xs">${e}</button>`).join("")}
      <button type="button" data-action="reply-msg" data-msg-id="${msg.id}" aria-label="Répondre au message" class="item-hover rounded-full p-1 inline-flex items-center justify-center text-muted hover:text-accent" title="Répondre">${UI_ICONS.reply}</button>
      <button type="button" data-action="toggle-pin" data-msg-id="${msg.id}" aria-label="${msg.pinned ? "Désépingler le message" : "Épingler le message"}" class="msg-pin-btn item-hover rounded-full p-1 inline-flex items-center justify-center ${msg.pinned ? "text-amber-400" : "text-muted hover:text-accent"}" title="${msg.pinned ? "Désépingler" : "Épingler"}">${UI_ICONS.pin}</button>
      ${canEdit ? `<button type="button" data-action="edit-msg" data-msg-id="${msg.id}" aria-label="Modifier le message" class="item-hover rounded-full p-1 inline-flex items-center justify-center text-muted hover:text-accent" title="Modifier">${UI_ICONS.edit}</button>` : ""}
      ${canDelete ? `<button type="button" data-action="delete-msg" data-msg-id="${msg.id}" aria-label="Supprimer le message" class="hover:bg-rose-500/20 hover:text-rose-400 text-muted rounded-full p-1 inline-flex items-center justify-center" title="Supprimer">${UI_ICONS.trash}</button>` : ""}
    </div>
    ${msg.avatar_url
      ? `<img src="${escapeHtml(msg.avatar_url)}" alt="" class="w-9 h-9 rounded-xl object-cover shrink-0 mt-0.5 border border-theme" />`
      : `<div class="w-9 h-9 rounded-xl flex items-center justify-center text-xs font-bold text-white shrink-0 mt-0.5" style="background:${msg.is_webhook ? "#b45309" : getAvatarColor(msg.username)}">${getInitials(msg.username)}</div>`}
    <div class="flex-1 min-w-0">
      <div class="flex items-baseline gap-2">
        <span class="font-semibold text-sm ${msg.is_webhook ? "text-amber-400" : "text-accent"}">${escapeHtml(msg.username)}</span>
        ${msg.is_webhook ? `<span class="text-[10px] px-1.5 py-0.2 bg-amber-500/20 text-amber-400 border border-amber-500/40 rounded-full font-semibold">BOT</span>` : ""}
        <span class="text-[11px] text-muted">${time}</span>
        <span class="msg-edited text-[10px] text-muted italic ${msg.edited_at ? "" : "hidden"}">(modifié)</span>
        <span class="msg-pin-badge text-[10px] text-amber-400 font-medium ${msg.pinned ? "" : "hidden"}"><span class="inline-flex items-center gap-1">${UI_ICONS.pinSm}<span>Épinglé</span></span></span>
      </div>
      ${msg.reply_to
        ? msg.reply_to.deleted
          ? `<div class="border-l-2 border-theme bg-input/50 rounded-r-xl px-2.5 py-1 my-1 text-xs italic text-muted"><span class="inline-flex items-center gap-1">${UI_ICONS.reply}<span>Message supprimé</span></span></div>`
          : `<button type="button" data-action="scroll-msg" data-target-id="${msg.reply_to.id}" data-reply-to-id="${msg.reply_to.id}" class="block w-full text-left border-l-2 border-emerald-500/70 bg-input/70 hover:opacity-85 rounded-r-xl px-2.5 py-1 my-1 text-xs truncate"><span class="inline-flex items-center gap-1 align-middle font-semibold text-accent">${UI_ICONS.reply}<span>${escapeHtml(msg.reply_to.username)}</span></span> : <span class="text-muted">${escapeHtml((msg.reply_to.content || "Pièce jointe").replace(/\s+/g, " ").slice(0, 100))}</span></button>`
        : ""}
      ${msg.content && !msg.poll ? `<div class="msg-content text-sm leading-relaxed whitespace-pre-wrap break-words mt-0.5">${formatMessageText(msg.content)}</div>` : ""}
      <div class="poll-container">${msg.poll ? renderPollHtml(msg.poll) : ""}</div>
      ${renderAttachments(msg.attachments)}
      <div class="reactions-bar flex flex-wrap gap-1.5 mt-1.5">${renderReactionsHtml(msg.id, msg.reactions)}</div>
    </div>`;
  return div;
}

function trackMessageId(id) {
  const num = Number(id) || 0;
  if (num > (state.lastMessageId || 0)) {
    state.lastMessageId = num;
  }
}

function appendMessage(msg) {
  trackMessageId(msg.id);
  if (document.getElementById(`msg-${msg.id}`)) return;
  const box = $("messages-box");
  box.appendChild(buildMessageElement(msg));
  box.scrollTop = box.scrollHeight;
}

// --- WebSocket résilient (Heartbeat + Resync reconnexion) ---
async function syncMissedMessages() {
  try {
    if (!state.lastMessageId) {
      const initSync = await api("/api/sync?after_id=0");
      trackMessageId(initSync.latest_id);
      if (initSync.statuses) {
        state.statuses = initSync.statuses;
        renderSidebar();
        renderMeFooter();
      }
      return;
    }

    let hasMore = true;
    let pages = 0;
    let sidebarDirty = false;
    while (hasMore && pages < 5) {
      pages += 1;
      const syncData = await api(`/api/sync?after_id=${state.lastMessageId}&limit=200`);
      if (syncData.statuses) {
        state.statuses = syncData.statuses;
        sidebarDirty = true;
      }
      const missed = syncData.messages || [];
      for (const m of missed) {
        const alreadyKnown = m.id <= state.lastMessageId || Boolean(document.getElementById(`msg-${m.id}`));
        trackMessageId(m.id);
        if (state.currentChannel?.id === m.channel_id) {
          appendMessage(m);
          if (m.user_id !== state.me.id) {
            api(`/api/channels/${m.channel_id}/read`, {
              method: "POST",
              body: JSON.stringify({ last_read_msg_id: m.id }),
            }).catch(() => {});
          }
        } else if (!alreadyKnown && m.user_id !== state.me.id) {
          state.unread[m.channel_id] = (state.unread[m.channel_id] || 0) + 1;
          sidebarDirty = true;
        }
      }
      hasMore = Boolean(syncData.has_more) && missed.length > 0;
    }
    if (sidebarDirty) {
      renderSidebar();
      renderMeFooter();
    }
  } catch {
    // Reprise silencieuse au prochain cycle si le réseau vacille encore
  }
}

function connectWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  state.ws = ws;

  ws.onopen = async () => {
    $("ws-status").className = "w-2.5 h-2.5 rounded-full bg-emerald-500";
    state.wsLastPong = Date.now();
    if (state.wsHeartbeatTimer) clearInterval(state.wsHeartbeatTimer);
    state.wsHeartbeatTimer = setInterval(() => {
      if (ws.readyState !== WebSocket.OPEN) {
        clearInterval(state.wsHeartbeatTimer);
        return;
      }
      if (Date.now() - state.wsLastPong > 65000) {
        ws.close();
        return;
      }
      try {
        ws.send(JSON.stringify({ type: "ping", ts: Date.now() }));
      } catch {
        ws.close();
      }
    }, 25000);

    const isReconnect = state.wsConnectedOnce;
    state.wsConnectedOnce = true;
    await syncMissedMessages();
    flushOfflineOutbox();
    if (isReconnect && state.currentChannel) {
      loadPinnedMessages(state.currentChannel.id).catch(() => {});
    }
  };

  ws.onclose = () => {
    if (state.wsHeartbeatTimer) {
      clearInterval(state.wsHeartbeatTimer);
      state.wsHeartbeatTimer = null;
    }
    $("ws-status").className = "w-2.5 h-2.5 rounded-full bg-amber-500";
    setTimeout(connectWS, 2000);
  };

  ws.onmessage = async (event) => {
    state.wsLastPong = Date.now();
    const data = JSON.parse(event.data);
    if (data.type === "pong") {
      return;
    } else if (data.type === "presence") {
      state.statuses = data.statuses || {};
      renderSidebar();
      renderMeFooter();
    } else if (data.type === "message") {
      const m = data.message;
      trackMessageId(m.id);
      maybeNotify(m);
      if (state.currentChannel?.id === m.channel_id) {
        appendMessage(m);
        if (m.user_id !== state.me.id) {
          api(`/api/channels/${m.channel_id}/read`, {
            method: "POST",
            body: JSON.stringify({ last_read_msg_id: m.id }),
          }).catch(() => {});
        }
      } else {
        state.unread[m.channel_id] = (state.unread[m.channel_id] || 0) + 1;
        renderSidebar();
      }
    } else if (data.type === "message_edited") {
      const el = $(`msg-${data.message_id}`);
      if (el) {
        el.dataset.rawContent = data.content || "";
        const contentEl = el.querySelector(".msg-content");
        if (contentEl) contentEl.innerHTML = formatMessageText(data.content || "");
        const editedEl = el.querySelector(".msg-edited");
        if (editedEl) editedEl.classList.remove("hidden");
        const mentioned = isMentionedIn(data.content || "");
        el.className = `group relative flex items-start gap-3 px-3 py-2 rounded-2xl transition ${
          mentioned ? "bg-emerald-500/10 border border-emerald-500/30" : "item-hover"
        }`;
      }
    } else if (data.type === "pin_update") {
      const el = $(`msg-${data.message_id}`);
      if (el) {
        const badge = el.querySelector(".msg-pin-badge");
        if (badge) badge.classList.toggle("hidden", !data.pinned);
        const btn = el.querySelector(".msg-pin-btn");
        if (btn) {
          btn.classList.toggle("text-amber-400", Boolean(data.pinned));
          btn.title = data.pinned ? "Désépingler" : "Épingler";
          btn.setAttribute("aria-label", data.pinned ? "Désépingler le message" : "Épingler le message");
        }
      }
      if (state.currentChannel?.id === data.channel_id) {
        await loadPinnedMessages(data.channel_id);
      }
    } else if (data.type === "message_deleted") {
      const el = $(`msg-${data.message_id}`);
      if (el) el.remove();
      document.querySelectorAll(`[data-reply-to-id="${data.message_id}"]`).forEach((qEl) => {
        const deletedDiv = document.createElement("div");
        deletedDiv.className = "border-l-2 border-theme bg-input/50 rounded-r-xl px-2.5 py-1 my-1 text-xs italic text-muted";
        deletedDiv.innerHTML = `<span class="inline-flex items-center gap-1">${UI_ICONS.reply}<span>Message supprimé</span></span>`;
        qEl.replaceWith(deletedDiv);
      });
      if (state.currentChannel?.id === data.channel_id && state.pinnedMessages.some((m) => m.id === data.message_id)) {
        await loadPinnedMessages(data.channel_id);
      }
    } else if (data.type === "reaction_update") {
      const el = document.querySelector(`#msg-${data.message_id} .reactions-bar`);
      if (el) el.innerHTML = renderReactionsHtml(data.message_id, data.reactions);
    } else if (data.type === "poll_update") {
      const el = document.querySelector(`#msg-${data.message_id} .poll-container`);
      if (el) el.innerHTML = renderPollHtml(data.poll);
    } else if (data.type === "typing") {
      if (state.currentChannel?.id === data.channel_id && data.username !== (state.me.display_name || state.me.username)) {
        $("typing-indicator").textContent = `${data.username} est en train d'écrire...`;
        clearTimeout(state.typingTimer);
        state.typingTimer = setTimeout(() => ($("typing-indicator").textContent = ""), 2500);
      }
    } else if (data.type === "channel_created" || data.type === "channels_refresh") {
      await refreshData();
    }
  };
}

// --- Jitsi, Export & Suppression Canal ---
$("btn-jitsi").onclick = async () => { if (!state.currentChannel) return; const res = await api(`/api/channels/${state.currentChannel.id}/jitsi`, { method: "POST" }); window.open(res.url, "_blank", "noopener"); };

// --- File d'attente hors-ligne (Outbox) & Envoi ---
const OUTBOX_STORAGE_KEY = "conv_offline_outbox_v1";

function readOutbox() {
  try {
    const raw = localStorage.getItem(OUTBOX_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeOutbox(items) {
  try {
    localStorage.setItem(OUTBOX_STORAGE_KEY, JSON.stringify(items.slice(0, 50)));
  } catch {}
  renderOutboxBanner();
}

function renderOutboxBanner() {
  const banner = $("outbox-banner");
  const label = $("outbox-status-text");
  if (!banner || !label) return;
  const items = readOutbox();
  if (!items.length) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  label.innerHTML = `<span class="inline-flex items-center gap-1.5">${UI_ICONS.clock}<span>${items.length} message${items.length > 1 ? "s" : ""} en file d'attente hors-ligne (envoi automatique à la reconnexion)</span></span>`;
}

function flushOfflineOutbox() {
  if (state.ws?.readyState !== WebSocket.OPEN) return;
  const items = readOutbox();
  if (!items.length) return;
  const remaining = [];
  for (const item of items) {
    try {
      const payload = { type: "message", channel_id: item.channel_id, content: item.content };
      if (item.reply_to_id) payload.reply_to_id = item.reply_to_id;
      state.ws.send(JSON.stringify(payload));
    } catch {
      remaining.push(item);
    }
  }
  writeOutbox(remaining);
}

$("message-form").onsubmit = (e) => {
  e.preventDefault();
  const content = $("message-input").value.trim();
  if (!content || !state.currentChannel) return;
  const payload = { type: "message", channel_id: state.currentChannel.id, content };
  if (state.replyTo) payload.reply_to_id = state.replyTo.id;

  if (state.ws?.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify(payload));
  } else {
    const queue = readOutbox();
    queue.push({ ...payload, queued_at: Date.now() });
    writeOutbox(queue);
  }
  $("message-input").value = "";
  clearChannelDraft(state.currentChannel.id);
  clearReplyTarget();
};

async function uploadFile(file, isVoice = false) {
  if (!state.currentChannel || !file) return;
  const form = new FormData();
  form.append("file", file, file.name || (isVoice ? "vocal.webm" : "fichier"));
  form.append("content", isVoice ? "" : $("message-input").value.trim());
  form.append("is_voice", isVoice ? "true" : "false");
  try {
    await api(`/api/channels/${state.currentChannel.id}/upload`, { method: "POST", body: form });
    if (!isVoice) { $("message-input").value = ""; clearChannelDraft(state.currentChannel.id); }
  } catch (err) { alert(err.message); }
}

$("btn-attach").onclick = () => $("file-input").click();
$("file-input").onchange = (e) => { if (e.target.files[0]) uploadFile(e.target.files[0], false); e.target.value = ""; };
$("message-input").addEventListener("paste", (e) => { const f = Array.from(e.clipboardData?.files || [])[0]; if (f) { e.preventDefault(); uploadFile(f, false); } });
$("drop-zone").addEventListener("dragover", (e) => e.preventDefault());
$("drop-zone").addEventListener("drop", (e) => { e.preventDefault(); const f = e.dataTransfer?.files?.[0]; if (f) uploadFile(f, false); });

function stopVoiceUI() { clearInterval(state.voiceInterval); $("voice-bar").classList.add("hidden"); state.voiceSeconds = 0; $("voice-timer").textContent = "00:00"; }
$("btn-voice").onclick = async () => {
  if (!state.currentChannel || state.recorder) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.voiceChunks = [];
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
    const recorder = new MediaRecorder(stream, { mimeType: mime });
    state.recorder = recorder;
    recorder.ondataavailable = (e) => e.data.size && state.voiceChunks.push(e.data);
    recorder.start();
    $("voice-bar").classList.remove("hidden");
    state.voiceInterval = setInterval(() => {
      state.voiceSeconds++;
      $("voice-timer").textContent = `${String(Math.floor(state.voiceSeconds / 60)).padStart(2, "0")}:${String(state.voiceSeconds % 60).padStart(2, "0")}`;
    }, 1000);
  } catch { alert("Accès au microphone refusé (HTTPS ou localhost requis)."); }
};
$("btn-voice-cancel").onclick = () => { if (!state.recorder) return; state.recorder.stream.getTracks().forEach((t) => t.stop()); state.recorder = null; stopVoiceUI(); };
$("btn-voice-send").onclick = () => {
  if (!state.recorder) return;
  const rec = state.recorder;
  rec.onstop = async () => {
    const blob = new Blob(state.voiceChunks, { type: rec.mimeType || "audio/webm" });
    rec.stream.getTracks().forEach((t) => t.stop());
    state.recorder = null;
    stopVoiceUI();
    await uploadFile(new File([blob], `vocal-${Date.now()}.webm`, { type: blob.type }), true);
  };
  rec.stop();
};

// --- Emojis & Recherche ---
function initEmojiPicker() {
  const picker = $("emoji-picker");
  picker.innerHTML = EMOJIS.map((e) => `<button type="button" class="item-hover rounded-xl p-1.5 text-lg">${e}</button>`).join("");
  picker.querySelectorAll("button").forEach((btn) => {
    btn.onclick = () => { $("message-input").value += btn.textContent; $("message-input").focus(); picker.classList.add("hidden"); };
  });
}
$("btn-emoji").onclick = () => $("emoji-picker").classList.toggle("hidden");

let searchTimer = null;
function highlightSearchTerms(rawText, query) {
  let html = escapeHtml(rawText || "");
  const terms = String(query || "")
    .trim()
    .split(/\s+/)
    .map((t) => t.replace(/["'*\\^$.|+?()[\]{}]/g, ""))
    .filter((t) => t.length >= 2);
  if (!terms.length) return html;
  const rx = new RegExp(`(${terms.join("|")})`, "gi");
  return html.replace(rx, '<mark class="bg-emerald-500/30 text-inherit rounded px-0.5">$1</mark>');
}

async function runSearch(append = false) {
  const q = $("search-input").value.trim();
  const box = $("search-results");
  if (!q) {
    box.classList.add("hidden");
    return;
  }
  if (!append) state.searchOffset = 0;
  const params = new URLSearchParams({ q, limit: "15", offset: String(state.searchOffset) });
  if (state.searchScope === "current" && state.currentChannel) {
    params.set("channel_id", String(state.currentChannel.id));
  }
  if (state.searchAuthor) {
    params.set("author", state.searchAuthor);
  }
  const res = await fetch(`/api/search?${params.toString()}`);
  const results = await res.json().catch(() => []);
  const hasMore = res.headers.get("X-Has-More") === "true";

  const authorOpts = ['<option value="">Tous les auteurs</option>']
    .concat(
      state.users.map(
        (u) => `<option value="${escapeHtml(u.username)}" ${state.searchAuthor === u.username ? "selected" : ""}>${escapeHtml(u.display_name || u.username)}</option>`
      )
    )
    .join("");

  box.classList.remove("hidden");
  if (!append) {
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-1.5 px-2 py-1.5 border-b border-theme text-[11px]">
        <div class="flex gap-1">
          <button type="button" data-scope="all" class="search-scope-btn px-2 py-0.5 rounded-lg ${state.searchScope === "all" ? "item-active font-medium" : "text-muted"}">Tous</button>
          <button type="button" data-scope="current" class="search-scope-btn px-2 py-0.5 rounded-lg ${state.searchScope === "current" ? "item-active font-medium" : "text-muted"}">Ce canal</button>
        </div>
        <select id="search-author-filter" aria-label="Filtrer par auteur" class="bg-input border border-theme rounded-lg px-2 py-0.5 text-[11px] max-w-[140px]">${authorOpts}</select>
      </div>
      <div id="search-items-list" class="space-y-1 pt-1"></div>`;
    box.querySelectorAll(".search-scope-btn").forEach((b) => {
      b.onclick = () => {
        state.searchScope = b.dataset.scope;
        runSearch(false);
      };
    });
    const authSel = $("search-author-filter");
    if (authSel) {
      authSel.onchange = () => {
        state.searchAuthor = authSel.value;
        runSearch(false);
      };
    }
  }

  const list = $("search-items-list");
  const oldMore = $("btn-search-more");
  if (oldMore) oldMore.remove();

  if (!append && !results.length) {
    list.innerHTML = `<p class="text-xs text-muted p-2">Aucun résultat.</p>`;
    return;
  }

  results.forEach((r) => {
    const btn = document.createElement("button");
    btn.className = "w-full text-left p-2.5 item-hover rounded-xl transition";
    btn.innerHTML = `<div class="flex justify-between text-[11px] text-muted"><span class="font-medium text-accent">${escapeHtml(r.username)} • #${escapeHtml(r.channel_name)}</span><span>${new Date(r.created_at + "Z").toLocaleDateString("fr-FR")}</span></div><p class="text-xs truncate mt-0.5">${highlightSearchTerms(r.content, q)}</p>`;
    btn.onclick = async () => {
      const ch = state.channels.find((c) => c.id === r.channel_id);
      if (ch) await selectChannel(ch);
      scrollToMessage(r.id);
      box.classList.add("hidden");
    };
    list.appendChild(btn);
  });

  state.searchOffset += results.length;
  if (hasMore) {
    const moreBtn = document.createElement("button");
    moreBtn.id = "btn-search-more";
    moreBtn.type = "button";
    moreBtn.className = "w-full py-1.5 text-xs text-accent font-medium bg-elevated/70 hover:opacity-85 rounded-xl mt-1";
    moreBtn.textContent = "Voir plus de résultats";
    moreBtn.onclick = () => runSearch(true);
    list.appendChild(moreBtn);
  }
}

$("search-input").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => runSearch(false), 250);
};

let lastTyping = 0;
$("message-input").oninput = () => {
  const now = Date.now();
  if (now - lastTyping > 2000 && state.currentChannel && state.ws?.readyState === WebSocket.OPEN) {
    lastTyping = now;
    state.ws.send(JSON.stringify({ type: "typing", channel_id: state.currentChannel.id }));
  }
};

// --- Modal Canal ---
$("btn-new-channel").onclick = () => {
  $("modal-channel").classList.remove("hidden");
  $("chan-members-list").innerHTML = state.users
    .filter((u) => u.id !== state.me.id)
    .map((u) => `<label class="flex items-center gap-2"><input type="checkbox" value="${u.id}" /> ${escapeHtml(u.display_name || u.username)}</label>`)
    .join("");
};
$("close-channel-modal").onclick = () => $("modal-channel").classList.add("hidden");
$("chan-type").onchange = (e) => $("chan-members-box").classList.toggle("hidden", e.target.value !== "private");
$("channel-form").onsubmit = async (e) => {
  e.preventDefault();
  const member_ids = Array.from($("chan-members-list").querySelectorAll("input:checked")).map((i) => Number(i.value));
  const ch = await api("/api/channels", { method: "POST", body: JSON.stringify({ name: $("chan-name").value, type: $("chan-type").value, member_ids, space_id: state.currentSpaceId || 1 }) });
  $("chan-name").value = "";
  $("modal-channel").classList.add("hidden");
  await refreshData();
  await selectChannel(ch);
};

// --- Modal Profil ---
$("btn-profile").onclick = () => {
  $("prof-display").value = state.me.display_name || "";
  $("prof-bio").value = state.me.bio || "";
  $("prof-status").value = state.me.status || "online";
  $("prof-auto-away").value = String(state.me.auto_away_minutes ?? 10);
  $("prof-cur-pwd").value = "";
  $("prof-new-pwd").value = "";
  $("prof-msg").classList.add("hidden");
  const curLabel = state.me.display_name || state.me.username;
  renderAvatarBox($("prof-avatar-preview"), curLabel, state.me.avatar_url);
  $("btn-avatar-delete").classList.toggle("hidden", !state.me.avatar_url);

  const vips = new Set(state.me.vip_user_ids || []);
  const others = state.users.filter((u) => u.id !== state.me.id);
  $("prof-vip-list").innerHTML = others.length
    ? others
        .map((u) => `<label class="flex items-center gap-2 py-0.5"><input type="checkbox" value="${u.id}" ${vips.has(u.id) ? "checked" : ""} /> <span>${escapeHtml(u.display_name || u.username)}</span></label>`)
        .join("")
    : `<p class="text-muted text-[11px]">Aucun autre membre pour le moment.</p>`;

  refreshProfile2FAUI();
  $("modal-profile").classList.remove("hidden");
};

function refreshProfile2FAUI() {
  const enabled = Boolean(state.me?.totp_enabled);
  const badge = $("prof-2fa-badge");
  if (!badge) return;
  badge.textContent = enabled ? "Activé" : "Désactivé";
  badge.className = enabled
    ? "text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-accent font-medium"
    : "text-[11px] px-2 py-0.5 rounded-full bg-elevated text-muted";
  $("prof-2fa-off-box").classList.toggle("hidden", enabled);
  $("prof-2fa-on-box").classList.toggle("hidden", !enabled);
  $("prof-2fa-setup-area").classList.add("hidden");
  $("prof-2fa-backup-box").classList.add("hidden");
  $("prof-2fa-code").value = "";
  $("prof-2fa-pwd").value = "";
  $("prof-2fa-disable-pwd").value = "";
}

$("btn-2fa-setup").onclick = async () => {
  const msg = $("prof-msg");
  try {
    const data = await api("/api/profile/2fa/setup", { method: "POST" });
    $("prof-2fa-qr").innerHTML = data.qr_svg;
    $("prof-2fa-secret").textContent = data.secret;
    $("prof-2fa-setup-area").classList.remove("hidden");
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};

$("btn-2fa-verify").onclick = async () => {
  const msg = $("prof-msg");
  try {
    const data = await api("/api/profile/2fa/verify", {
      method: "POST",
      body: JSON.stringify({ code: $("prof-2fa-code").value, password: $("prof-2fa-pwd").value }),
    });
    state.me.totp_enabled = true;
    refreshProfile2FAUI();
    $("prof-2fa-backup-list").textContent = (data.backup_codes || []).join("\n");
    $("prof-2fa-backup-box").classList.remove("hidden");
    msg.textContent = "Authentification 2FA activée.";
    msg.className = "text-xs text-accent";
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};

$("btn-2fa-disable").onclick = async () => {
  const msg = $("prof-msg");
  try {
    await api("/api/profile/2fa/disable", {
      method: "POST",
      body: JSON.stringify({ password: $("prof-2fa-disable-pwd").value }),
    });
    state.me.totp_enabled = false;
    refreshProfile2FAUI();
    msg.textContent = "Authentification 2FA désactivée.";
    msg.className = "text-xs text-accent";
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};
$("close-profile-modal").onclick = () => $("modal-profile").classList.add("hidden");

$("btn-avatar-upload").onclick = () => $("prof-avatar-input").click();
$("prof-avatar-input").onchange = async (e) => {
  const file = e.target.files?.[0];
  e.target.value = "";
  if (!file) return;
  const msg = $("prof-msg");
  const form = new FormData();
  form.append("file", file, file.name || "avatar.png");
  try {
    const res = await fetch("/api/profile/avatar", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Erreur d'envoi");
    state.me = data;
    renderMeFooter();
    await refreshData();
    msg.textContent = "Photo de profil mise à jour.";
    msg.className = "text-xs text-accent";
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};

$("btn-avatar-delete").onclick = async () => {
  const msg = $("prof-msg");
  try {
    state.me = await api("/api/profile/avatar", { method: "DELETE" });
    renderMeFooter();
    await refreshData();
    msg.textContent = "Photo de profil supprimée.";
    msg.className = "text-xs text-accent";
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};


$("profile-form").onsubmit = async (e) => {
  e.preventDefault();
  const msg = $("prof-msg");
  const vip_user_ids = Array.from($("prof-vip-list").querySelectorAll("input:checked")).map((i) => Number(i.value));
  try {
    state.me = await api("/api/profile", {
      method: "PATCH",
      body: JSON.stringify({
        display_name: $("prof-display").value,
        bio: $("prof-bio").value,
        status: $("prof-status").value,
        auto_away_minutes: Number($("prof-auto-away").value),
        vip_user_ids,
        current_password: $("prof-cur-pwd").value || null,
        new_password: $("prof-new-pwd").value || null,
      }),
    });
    renderMeFooter();
    resetInactivityTimer();
    msg.textContent = "Profil et préférences enregistrés.";
    msg.className = "text-xs text-accent";
  } catch (err) {
    msg.textContent = err.message;
    msg.className = "text-xs text-rose-400";
  }
};

// --- Modal Admin ---
function switchAdminTab(tab) {
  document.querySelectorAll(".admin-tab").forEach((b) => {
    const active = b.dataset.tab === tab;
    b.className = `admin-tab flex-1 py-1.5 rounded-lg transition ${active ? "bg-elevated font-medium" : "text-muted"}`;
  });
  document.querySelectorAll(".admin-panel").forEach((p) => p.classList.add("hidden"));
  $(`admin-panel-${tab}`).classList.remove("hidden");
}
document.querySelectorAll(".admin-tab").forEach((b) => (b.onclick = () => switchAdminTab(b.dataset.tab)));

function populateWebhookChannels() {
  const chans = state.channels.filter((c) => c.type !== "dm");
  $("wh-in-channel").innerHTML = chans.map((c) => `<option value="${c.id}">#${escapeHtml(c.name)}</option>`).join("");
  $("wh-out-channel").innerHTML = `<option value="">Tous les canaux publics</option>` + chans.map((c) => `<option value="${c.id}">#${escapeHtml(c.name)}</option>`).join("");
}

async function loadAdminData() {
  await refreshData();
  populateWebhookChannels();
  const [users, invites, settings, whIn, whOut] = await Promise.all([
    api("/api/users"), api("/api/invites"), api("/api/settings"),
    api("/api/admin/webhooks/incoming"), api("/api/admin/webhooks/outgoing"),
  ]);

  const chanList = $("admin-channels-list");
  if (chanList) {
    chanList.innerHTML = "";
    state.channels
      .filter((c) => c.type !== "dm")
      .forEach((c) => {
        const isGeneral = c.name === "général" && c.type === "public";
        const div = document.createElement("div");
        div.className = "flex items-center justify-between gap-2 bg-input border border-theme rounded-xl p-3";
        div.innerHTML = `<div class="truncate"><div class="text-xs font-medium">#${escapeHtml(c.name)}</div><div class="text-[11px] text-muted">${c.type === "private" ? "Canal privé" : "Canal public"}</div></div>${isGeneral ? `<span class="text-[11px] text-muted">Protégé</span>` : `<button class="del-chan-btn px-2.5 py-1 text-xs bg-rose-500/15 text-rose-400 hover:bg-rose-500/25 rounded-lg">Supprimer</button>`}`;
        if (!isGeneral) {
          div.querySelector(".del-chan-btn").onclick = async () => {
            if (!confirm(`Supprimer définitivement le canal #${c.name} et tout son historique ?`)) return;
            await api(`/api/channels/${c.id}`, { method: "DELETE" });
            await loadAdminData();
          };
        }
        chanList.appendChild(div);
      });
  }

  const memList = $("admin-members-list");
  memList.innerHTML = "";
  users.forEach((u) => {
    const isMe = u.id === state.me.id;
    const div = document.createElement("div");
    div.className = "flex items-center justify-between gap-2 bg-input border border-theme rounded-xl p-3";
    const badge2fa = u.totp_enabled ? `<span class="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-500/20 text-accent font-semibold">2FA</span>` : "";
    const reset2faBtn = !isMe && u.totp_enabled ? `<button class="reset-2fa-btn px-2.5 py-1 text-xs bg-amber-500/15 text-amber-400 rounded-lg" title="Réinitialiser le 2FA">Reset 2FA</button>` : "";
    div.innerHTML = `<div class="truncate"><div class="text-xs font-medium">${escapeHtml(u.display_name || u.username)} <span class="text-muted">(@${escapeHtml(u.username)})</span>${badge2fa}</div><div class="text-[11px] text-muted">${u.role === "admin" ? "Administrateur" : "Membre"}</div></div>${isMe ? `<span class="text-[11px] text-muted">Toi</span>` : `<div class="flex gap-1.5 shrink-0">${reset2faBtn}<button class="role-btn px-2.5 py-1 text-xs bg-elevated rounded-lg">${u.role === "admin" ? "Rétrograder" : "Passer admin"}</button><button class="del-btn px-2.5 py-1 text-xs bg-rose-500/15 text-rose-400 rounded-lg">Suppr.</button></div>`}`;
    if (!isMe) {
      const r2fa = div.querySelector(".reset-2fa-btn");
      if (r2fa) {
        r2fa.onclick = async () => {
          if (!confirm(`Réinitialiser le 2FA de ${u.username} ?`)) return;
          await api(`/api/admin/users/${u.id}/2fa`, { method: "DELETE" });
          loadAdminData();
        };
      }
      div.querySelector(".role-btn").onclick = async () => { await api(`/api/admin/users/${u.id}/role`, { method: "PATCH", body: JSON.stringify({ role: u.role === "admin" ? "member" : "admin" }) }); loadAdminData(); };
      div.querySelector(".del-btn").onclick = async () => { if (!confirm(`Supprimer le compte ${u.username} ?`)) return; await api(`/api/admin/users/${u.id}`, { method: "DELETE" }); loadAdminData(); };
    }
    memList.appendChild(div);
  });

  const invSpaceSel = $("inv-space");
  if (invSpaceSel) {
    const prevVal = invSpaceSel.value || String(state.currentSpaceId || 1);
    invSpaceSel.innerHTML = state.spaces
      .map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`)
      .join("");
    if (state.spaces.some((s) => String(s.id) === prevVal)) {
      invSpaceSel.value = prevVal;
    } else if (state.currentSpaceId) {
      invSpaceSel.value = String(state.currentSpaceId);
    }
  }

  const spaceNames = Object.fromEntries(state.spaces.map((s) => [s.id, s.name]));
  const invList = $("invites-list");
  invList.innerHTML = invites.length ? "" : `<p class="text-muted text-xs">Aucune invitation active.</p>`;
  invites.forEach((inv) => {
    const url = `${location.origin}/?invite=${inv.code}`;
    const spLabel = spaceNames[inv.space_id || 1] || `Espace #${inv.space_id || 1}`;
    const div = document.createElement("div");
    div.className = "flex items-center justify-between gap-2 bg-input border border-theme rounded-xl p-3";
    div.innerHTML = `<div class="truncate"><div class="font-mono text-xs text-accent truncate">${url}</div><div class="text-[11px] text-muted">Espace : <strong>${escapeHtml(spLabel)}</strong> • Utilisations : ${inv.uses}/${inv.max_uses || "∞"}</div></div><div class="flex gap-1.5 shrink-0"><button class="copy-btn px-2.5 py-1 text-xs bg-elevated rounded-lg">Copier</button><button class="del-btn px-2.5 py-1 text-xs bg-rose-500/15 text-rose-400 rounded-lg">Suppr.</button></div>`;
    div.querySelector(".copy-btn").onclick = () => navigator.clipboard.writeText(url);
    div.querySelector(".del-btn").onclick = async () => { await api(`/api/invites/${inv.code}`, { method: "DELETE" }); loadAdminData(); };
    invList.appendChild(div);
  });

  $("jitsi-url-input").value = settings.jitsi_url || "https://meet.jit.si";

  const inList = $("wh-in-list");
  inList.innerHTML = whIn.length ? "" : `<p class="text-muted text-xs">Aucun webhook entrant.</p>`;
  whIn.forEach((w) => {
    const url = `${location.origin}/api/webhooks/in/${w.token}`;
    const div = document.createElement("div");
    div.className = "flex items-center justify-between gap-2 bg-input border border-theme rounded-xl p-3";
    const avatarHtml = w.avatar_url
      ? `<img src="${escapeHtml(w.avatar_url)}" alt="" class="w-9 h-9 rounded-xl object-cover shrink-0 border border-theme" />`
      : `<div class="w-9 h-9 rounded-xl flex items-center justify-center text-xs font-bold text-white shrink-0" style="background:#b45309">${getInitials(w.name)}</div>`;
    div.innerHTML = `
      <div class="flex items-center gap-2.5 min-w-0">
        ${avatarHtml}
        <div class="truncate">
          <div class="text-xs font-medium">${escapeHtml(w.name)} <span class="text-muted">→ #${escapeHtml(w.channel_name)}</span></div>
          <div class="font-mono text-[11px] text-accent truncate">${url}</div>
        </div>
      </div>
      <div class="flex items-center gap-1.5 shrink-0">
        <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" class="hidden wh-icon-input" />
        <button type="button" class="icon-btn px-2.5 py-1 text-xs bg-elevated rounded-lg" aria-label="Définir une icône pour ${escapeHtml(w.name)}" title="Définir une icône (PNG, JPG, WebP, GIF)">Icône</button>
        ${w.avatar_url ? `<button type="button" class="rm-icon-btn px-2 py-1 text-xs bg-elevated text-muted rounded-lg" aria-label="Retirer l'icône de ${escapeHtml(w.name)}" title="Retirer l'icône">✕</button>` : ""}
        <button type="button" class="copy-btn px-2.5 py-1 text-xs bg-elevated rounded-lg">Copier URL</button>
        <button type="button" class="del-btn px-2.5 py-1 text-xs bg-rose-500/15 text-rose-400 rounded-lg">Suppr.</button>
      </div>`;
    const fileInput = div.querySelector(".wh-icon-input");
    div.querySelector(".icon-btn").onclick = () => fileInput.click();
    fileInput.onchange = async () => {
      const f = fileInput.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      const res = await fetch(`/api/admin/webhooks/incoming/${w.id}/avatar`, { method: "POST", body: fd });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        alert(err.detail || "Impossible d'enregistrer l'icône.");
        fileInput.value = "";
        return;
      }
      await loadAdminData();
      if (state.currentChannelId === w.channel_id) selectChannel(w.channel_id);
    };
    const rmIconBtn = div.querySelector(".rm-icon-btn");
    if (rmIconBtn) {
      rmIconBtn.onclick = async () => {
        await api(`/api/admin/webhooks/incoming/${w.id}/avatar`, { method: "DELETE" });
        await loadAdminData();
        if (state.currentChannelId === w.channel_id) selectChannel(w.channel_id);
      };
    }
    div.querySelector(".copy-btn").onclick = () => navigator.clipboard.writeText(url);
    div.querySelector(".del-btn").onclick = async () => { await api(`/api/admin/webhooks/incoming/${w.id}`, { method: "DELETE" }); loadAdminData(); };
    inList.appendChild(div);
  });

  const outList = $("wh-out-list");
  outList.innerHTML = whOut.length ? "" : `<p class="text-muted text-xs">Aucun webhook sortant.</p>`;
  whOut.forEach((w) => {
    const div = document.createElement("div");
    div.className = "flex items-center justify-between gap-2 bg-input border border-theme rounded-xl p-3";
    div.innerHTML = `<div class="truncate"><div class="text-xs font-medium">${escapeHtml(w.name)} <span class="text-muted">(${escapeHtml(w.channel_name)}${w.trigger_word ? ` • mot: ${escapeHtml(w.trigger_word)}` : ""})</span></div><div class="font-mono text-[11px] text-muted truncate">${escapeHtml(w.target_url)}</div></div><button class="del-btn px-2.5 py-1 text-xs bg-rose-500/15 text-rose-400 rounded-lg shrink-0">Suppr.</button>`;
    div.querySelector(".del-btn").onclick = async () => { await api(`/api/admin/webhooks/outgoing/${w.id}`, { method: "DELETE" }); loadAdminData(); };
    outList.appendChild(div);
  });
}

$("btn-admin").onclick = () => { $("modal-admin").classList.remove("hidden"); loadAdminData(); };
$("close-admin-modal").onclick = () => $("modal-admin").classList.add("hidden");
$("invite-form").onsubmit = async (e) => { e.preventDefault(); await api("/api/invites", { method: "POST", body: JSON.stringify({ space_id: Number($("inv-space")?.value || state.currentSpaceId || 1), max_uses: Number($("inv-uses").value), expires_hours: Number($("inv-hours").value) }) }); loadAdminData(); };
$("jitsi-form").onsubmit = async (e) => { e.preventDefault(); await api("/api/admin/settings", { method: "PUT", body: JSON.stringify({ jitsi_url: $("jitsi-url-input").value }) }); $("jitsi-saved").classList.remove("hidden"); setTimeout(() => $("jitsi-saved").classList.add("hidden"), 2000); };
$("wh-in-form").onsubmit = async (e) => { e.preventDefault(); await api("/api/admin/webhooks/incoming", { method: "POST", body: JSON.stringify({ name: $("wh-in-name").value, channel_id: Number($("wh-in-channel").value) }) }); $("wh-in-name").value = ""; loadAdminData(); };
$("wh-out-form").onsubmit = async (e) => {
  e.preventDefault();
  const chanVal = $("wh-out-channel").value;
  await api("/api/admin/webhooks/outgoing", { method: "POST", body: JSON.stringify({ name: $("wh-out-name").value, channel_id: chanVal ? Number(chanVal) : null, target_url: $("wh-out-url").value, trigger_word: $("wh-out-trigger").value, secret: $("wh-out-secret").value }) });
  $("wh-out-name").value = ""; $("wh-out-url").value = ""; $("wh-out-trigger").value = ""; $("wh-out-secret").value = "";
  loadAdminData();
};


// --- PWA & Web Push (VAPID) ---
function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  return Uint8Array.from([...rawData].map((c) => c.charCodeAt(0)));
}

async function initPushUI() {
  const label = $("push-label");
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    if (label) label.textContent = "Non supporté";
    return;
  }
  try {
    const reg = await navigator.serviceWorker.register("/sw.js");
    const sub = await reg.pushManager.getSubscription();
    if (label) {
      label.textContent = sub ? "Actif" : "Inactif";
      label.className = sub ? "text-accent" : "text-muted";
    }
  } catch {
    if (label) label.textContent = "HTTPS requis";
  }
}

$("btn-push").onclick = async () => {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    alert("Web Push non supporté par ce navigateur (HTTPS requis).");
    return;
  }
  const reg = await navigator.serviceWorker.ready;
  const existing = await reg.pushManager.getSubscription();
  if (existing) {
    await api("/api/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: existing.endpoint }) });
    await existing.unsubscribe();
    initPushUI();
    return;
  }
  const perm = await Notification.requestPermission();
  if (perm !== "granted") {
    alert("Autorisation de notification refusée.");
    return;
  }
  const { public_key } = await api("/api/push/vapid-public-key");
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(public_key),
  });
  const json = sub.toJSON();
  await api("/api/push/subscribe", {
    method: "POST",
    body: JSON.stringify({ endpoint: json.endpoint, p256dh: json.keys.p256dh, auth: json.keys.auth }),
  });
  initPushUI();
};

initPushUI();

boot();

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  ["modal-channel", "modal-profile", "modal-admin"].forEach((id) => {
    const el = $(id);
    if (el && !el.classList.contains("hidden")) el.classList.add("hidden");
  });
  const picker = $("emoji-picker");
  if (picker && !picker.classList.contains("hidden")) picker.classList.add("hidden");
  hideMentionPicker();
  clearReplyTarget();
});

function hideMentionPicker() {
  state.mentionCandidates = [];
  state.mentionIndex = 0;
  state.mentionStart = -1;
  const box = $("mention-picker");
  if (box) {
    box.classList.add("hidden");
    box.innerHTML = "";
  }
}

function renderMentionPicker() {
  const box = $("mention-picker");
  if (!box) return;
  if (!state.mentionCandidates.length) {
    hideMentionPicker();
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = state.mentionCandidates
    .map((u, idx) => {
      const label = u.display_name || u.username;
      const active = idx === state.mentionIndex;
      const avatar = u.avatar_url
        ? `<img src="${escapeHtml(u.avatar_url)}" alt="" class="w-6 h-6 rounded-lg object-cover shrink-0" />`
        : `<span class="w-6 h-6 rounded-lg flex items-center justify-center text-[10px] font-bold text-white shrink-0" style="background:${getAvatarColor(label)}">${getInitials(label)}</span>`;
      return `<button type="button" role="option" aria-selected="${active}" data-idx="${idx}" class="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-xl text-left text-xs transition ${active ? "item-active font-medium" : "item-hover"}">
        <span class="flex items-center gap-2 truncate">${avatar}<span class="truncate">${escapeHtml(label)}</span></span>
        <span class="text-[11px] text-muted shrink-0">@${escapeHtml(u.username)}</span>
      </button>`;
    })
    .join("");
  box.querySelectorAll("button[data-idx]").forEach((btn) => {
    btn.onmousedown = (ev) => {
      ev.preventDefault();
      const chosen = state.mentionCandidates[Number(btn.dataset.idx)];
      if (chosen) applyMention(chosen);
    };
  });
}

function applyMention(user) {
  const input = $("message-input");
  if (!input || state.mentionStart < 0) return;
  const val = input.value;
  const cursor = input.selectionStart ?? val.length;
  const prefix = val.slice(0, state.mentionStart);
  const suffix = val.slice(cursor);
  const inserted = `@${user.username} `;
  input.value = prefix + inserted + suffix;
  const newPos = prefix.length + inserted.length;
  input.setSelectionRange(newPos, newPos);
  hideMentionPicker();
  input.focus();
}

function updateMentionPicker() {
  const input = $("message-input");
  if (!input) return;
  const cursor = input.selectionStart ?? input.value.length;
  const before = input.value.slice(0, cursor);
  const match = before.match(/(?:^|[\s(>])@([a-zA-Z0-9._-]{0,24})$/);
  if (!match) {
    hideMentionPicker();
    return;
  }
  const query = match[1].toLowerCase();
  state.mentionStart = cursor - match[1].length - 1;
  const others = state.users.filter((u) => u.id !== state.me?.id);
  const selfUser = state.users.filter((u) => u.id === state.me?.id);
  const pool = [...others, ...selfUser];
  state.mentionCandidates = pool
    .filter(
      (u) =>
        u.username.toLowerCase().includes(query) ||
        (u.display_name || "").toLowerCase().includes(query)
    )
    .slice(0, 8);
  state.mentionIndex = 0;
  renderMentionPicker();
}

$("message-input").addEventListener("input", updateMentionPicker);
$("message-input").addEventListener("keydown", (e) => {
  if (!state.mentionCandidates.length) return;
  if (e.key === "ArrowDown") {
    e.preventDefault();
    state.mentionIndex = (state.mentionIndex + 1) % state.mentionCandidates.length;
    renderMentionPicker();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    state.mentionIndex = (state.mentionIndex - 1 + state.mentionCandidates.length) % state.mentionCandidates.length;
    renderMentionPicker();
  } else if (e.key === "Enter" || e.key === "Tab") {
    e.preventDefault();
    applyMention(state.mentionCandidates[state.mentionIndex]);
  } else if (e.key === "Escape") {
    e.preventDefault();
    hideMentionPicker();
  }
});

// --- Accessibilité clavier : Focus Trap modales + aria-current ---
(function initA11yHelpers() {
  const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  const modalOpeners = new WeakMap();
  let activeModal = null;

  function visibleFocusables(root) {
    return Array.from(root.querySelectorAll(FOCUSABLE)).filter(
      (el) => !el.closest(".hidden") && el.offsetParent !== null
    );
  }

  document.querySelectorAll('[role="dialog"][aria-modal="true"]').forEach((modal) => {
    const obs = new MutationObserver(() => {
      const isOpen = !modal.classList.contains("hidden");
      if (isOpen && activeModal !== modal) {
        modalOpeners.set(modal, document.activeElement);
        activeModal = modal;
        requestAnimationFrame(() => {
          const items = visibleFocusables(modal);
          if (items.length) items[0].focus();
        });
      } else if (!isOpen && activeModal === modal) {
        activeModal = null;
        const opener = modalOpeners.get(modal);
        if (opener && typeof opener.focus === "function") opener.focus();
      }
    });
    obs.observe(modal, { attributes: true, attributeFilter: ["class"] });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || !activeModal || activeModal.classList.contains("hidden")) return;
    const items = visibleFocusables(activeModal);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });

  const syncAriaCurrent = () => {
    document.querySelectorAll("#channels-list button, #users-list button").forEach((btn) => {
      if (btn.classList.contains("item-active")) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    });
  };
  ["channels-list", "users-list"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) new MutationObserver(syncAriaCurrent).observe(el, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
  });
})();

// --- Souveraineté : suppression de compte self-service & maintenance admin ---
(function initSovereigntyHandlers() {
  const modalProf = document.getElementById("modal-profile");
  const totpBox = document.getElementById("prof-delete-totp-box");
  if (modalProf && totpBox) {
    new MutationObserver(() => {
      totpBox.classList.toggle("hidden", !Boolean(state.me?.totp_enabled));
    }).observe(modalProf, { attributes: true, attributeFilter: ["class"] });
  }

  const delForm = document.getElementById("self-delete-form");
  if (delForm) {
    delForm.onsubmit = async (e) => {
      e.preventDefault();
      if (!confirm("Confirmer la suppression définitive de ton compte et de tes données ?")) return;
      const msg = document.getElementById("prof-delete-msg");
      try {
        await api("/api/profile/delete", {
          method: "POST",
          body: JSON.stringify({
            password: document.getElementById("prof-delete-pwd").value,
            totp_code: document.getElementById("prof-delete-totp")?.value || "",
          }),
        });
        location.reload();
      } catch (err) {
        msg.textContent = err.message;
        msg.className = "text-xs text-rose-400";
      }
    };
  }

  const maintBtn = document.getElementById("btn-admin-maintenance");
  if (maintBtn) {
    maintBtn.onclick = async () => {
      const msg = document.getElementById("admin-maintenance-msg");
      maintBtn.disabled = true;
      try {
        const res = await api("/api/admin/maintenance", { method: "POST" });
        const sizeKb = Math.round((res.db_size_bytes || 0) / 1024);
        msg.textContent = `Maintenance OK — ${res.deleted_messages} message(s) purgé(s), ${res.deleted_orphan_files} fichier(s) orphelin(s) supprimé(s), BDD : ${sizeKb} Ko.`;
        msg.className = "text-xs text-accent mt-1";
      } catch (err) {
        msg.textContent = err.message;
        msg.className = "text-xs text-rose-400 mt-1";
      } finally {
        maintBtn.disabled = false;
      }
    };
  }
})();

// --- Délégation d'événements sans onclick inline (CSP script-src 'self') ---
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-action]");
  if (!btn) return;
  const action = btn.dataset.action;
  if (action === "copy-code") {
    copyCodeBlock(btn);
  } else if (action === "toggle-reaction") {
    toggleReaction(Number(btn.dataset.msgId), btn.dataset.emoji);
  } else if (action === "scroll-msg") {
    scrollToMessage(Number(btn.dataset.targetId));
  } else if (action === "toggle-pin") {
    togglePin(Number(btn.dataset.msgId));
  } else if (action === "reply-msg") {
    const msgId = Number(btn.dataset.msgId);
    const msgEl = document.getElementById(`msg-${msgId}`);
    replyToMessage(msgId, msgEl?.dataset.username || "", msgEl?.dataset.rawContent || "");
  } else if (action === "edit-msg") {
    editMessage(Number(btn.dataset.msgId));
  } else if (action === "delete-msg") {
    deleteMessage(Number(btn.dataset.msgId));
  } else if (action === "vote-poll") {
    api(`/api/polls/${Number(btn.dataset.pollId)}/vote`, {
      method: "POST",
      body: JSON.stringify({ option_id: Number(btn.dataset.optionId) }),
    }).catch((err) => alert(err.message));
  } else if (action === "close-poll") {
    if (!confirm("Clôturer ce sondage ? Les votes ne seront plus modifiables.")) return;
    api(`/api/polls/${Number(btn.dataset.pollId)}/close`, { method: "POST" }).catch((err) => alert(err.message));
  } else if (action === "toggle-audio-speed") {
    const audio = btn.parentElement?.querySelector("audio");
    if (!audio) return;
    const speeds = [1, 1.5, 2];
    const currentIdx = speeds.findIndex((s) => Math.abs((audio.playbackRate || 1) - s) < 0.05);
    const next = speeds[(currentIdx + 1) % speeds.length];
    audio.playbackRate = next;
    btn.textContent = `${next}x`;
  } else if (action === "open-lightbox") {
    openLightbox(btn.dataset.src, btn.dataset.filename, btn);
  }
});

// --- Sondages, Lightbox clavier & persistance brouillons ---
let _lightboxLastTrigger = null;

function openLightbox(src, filename, triggerEl = null) {
  const modal = document.getElementById("modal-lightbox");
  const img = document.getElementById("lightbox-img");
  const title = document.getElementById("lightbox-title");
  const dl = document.getElementById("lightbox-download");
  const closeBtn = document.getElementById("close-lightbox-modal");
  if (!modal || !img) return;
  _lightboxLastTrigger = triggerEl || document.activeElement;
  img.src = src;
  img.alt = filename || "Aperçu image";
  if (title) title.textContent = filename || "Aperçu image";
  if (dl) {
    dl.href = src;
    dl.setAttribute("download", filename || "image");
  }
  modal.classList.remove("hidden");
  if (closeBtn) closeBtn.focus();
}

function closeLightbox() {
  const modal = document.getElementById("modal-lightbox");
  const img = document.getElementById("lightbox-img");
  if (!modal || modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  if (img) img.src = "";
  if (_lightboxLastTrigger && typeof _lightboxLastTrigger.focus === "function") {
    _lightboxLastTrigger.focus();
  }
  _lightboxLastTrigger = null;
}

(function initDiscussionEnhancements() {
  // Sauvegarde automatique du brouillon lors de la frappe
  const msgInput = document.getElementById("message-input");
  if (msgInput) {
    msgInput.addEventListener("input", () => {
      if (state.currentChannel) {
        saveChannelDraft(state.currentChannel.id, msgInput.value);
      }
    });
  }

  // Fermeture Lightbox (bouton, clic fond, touche Échap)
  const closeLb = document.getElementById("close-lightbox-modal");
  const modalLb = document.getElementById("modal-lightbox");
  if (closeLb) closeLb.onclick = closeLightbox;
  if (modalLb) {
    modalLb.addEventListener("click", (e) => {
      if (e.target === modalLb) closeLightbox();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeLightbox();
      const pollModal = document.getElementById("modal-poll");
      if (pollModal && !pollModal.classList.contains("hidden")) {
        pollModal.classList.add("hidden");
      }
    }
  });

  // Modale création de sondage
  const pollBtn = document.getElementById("btn-poll");
  const pollModal = document.getElementById("modal-poll");
  const closePollBtn = document.getElementById("close-poll-modal");
  const addOptBtn = document.getElementById("btn-add-poll-option");
  const optList = document.getElementById("poll-options-list");
  const pollForm = document.getElementById("poll-form");

  function renderPollOptionInputs(values = ["", ""]) {
    if (!optList) return;
    optList.innerHTML = values
      .map(
        (val, idx) => `<div class="flex items-center gap-2">
          <label for="poll-opt-${idx}" class="sr-only">Option ${idx + 1}</label>
          <input id="poll-opt-${idx}" type="text" maxlength="100" value="${escapeHtml(val)}" placeholder="Option ${idx + 1}" class="poll-opt-input flex-1 bg-input border border-theme rounded-xl px-3 py-1.5 text-xs" ${idx < 2 ? "required" : ""} />
        </div>`
      )
      .join("");
  }

  if (pollBtn && pollModal) {
    pollBtn.onclick = () => {
      if (!state.currentChannel) return;
      document.getElementById("poll-question").value = "";
      document.getElementById("poll-multiple").checked = false;
      const errEl = document.getElementById("poll-msg");
      if (errEl) errEl.classList.add("hidden");
      renderPollOptionInputs(["", ""]);
      pollModal.classList.remove("hidden");
      document.getElementById("poll-question").focus();
    };
  }
  if (closePollBtn && pollModal) {
    closePollBtn.onclick = () => pollModal.classList.add("hidden");
  }
  if (addOptBtn && optList) {
    addOptBtn.onclick = () => {
      const current = Array.from(optList.querySelectorAll(".poll-opt-input")).map((i) => i.value);
      if (current.length >= 8) return;
      current.push("");
      renderPollOptionInputs(current);
      const inputs = optList.querySelectorAll(".poll-opt-input");
      inputs[inputs.length - 1]?.focus();
    };
  }
  if (pollForm) {
    pollForm.onsubmit = async (e) => {
      e.preventDefault();
      if (!state.currentChannel) return;
      const errEl = document.getElementById("poll-msg");
      const question = document.getElementById("poll-question").value.trim();
      const options = Array.from(optList.querySelectorAll(".poll-opt-input"))
        .map((i) => i.value.trim())
        .filter(Boolean);
      const multiple = Boolean(document.getElementById("poll-multiple").checked);
      try {
        await api(`/api/channels/${state.currentChannel.id}/polls`, {
          method: "POST",
          body: JSON.stringify({ question, options, multiple }),
        });
        pollModal.classList.add("hidden");
      } catch (err) {
        if (errEl) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      }
    };
  }
})();

// --- SSO OIDC (écran de connexion) & Journal d'Audit (administration) ---
(function initOidcAndAudit() {
  fetch("/api/auth/oidc/config")
    .then((r) => (r.ok ? r.json() : null))
    .then((cfg) => {
      if (cfg && cfg.enabled) {
        const box = document.getElementById("oidc-login-box");
        const lbl = document.getElementById("oidc-provider-label");
        if (lbl) lbl.textContent = `Continuer avec ${cfg.provider_name || "SSO"}`;
        if (box) box.classList.remove("hidden");
      }
    })
    .catch(() => {});

  const params = new URLSearchParams(location.search);
  const oidcErr = params.get("oidc_error");
  if (oidcErr) {
    const errEl = document.getElementById("auth-error");
    const messages = {
      cancelled: "Authentification SSO annulée ou refusée.",
      state_missing: "Session SSO expirée, merci de réessayer.",
      state_expired: "Délai d'authentification SSO dépassé, merci de réessayer.",
      state_mismatch: "Vérification de sécurité SSO invalide.",
      provision_disabled: "Aucun compte local associé à cet identifiant SSO.",
    };
    if (errEl) {
      errEl.textContent = messages[oidcErr] || "Erreur lors de la connexion SSO.";
      errEl.classList.remove("hidden");
    }
    history.replaceState({}, "", "/");
  }

  async function renderAuditLogs() {
    const listEl = document.getElementById("admin-audit-list");
    if (!listEl) return;
    try {
      const logs = await api("/api/admin/audit-logs?limit=50");
      if (!logs.length) {
        listEl.innerHTML = `<p class="text-muted">Aucun événement enregistré pour le moment.</p>`;
        return;
      }
      listEl.innerHTML = logs
        .map((l) => {
          const dt = new Date(l.created_at + "Z").toLocaleString("fr-FR", {
            day: "2-digit",
            month: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
          });
          const target = l.target_type ? ` <span class="text-muted">(${escapeHtml(l.target_type)} #${escapeHtml(l.target_id)})</span>` : "";
          const det = l.details ? ` — <span class="text-muted">${escapeHtml(l.details)}</span>` : "";
          return `<div class="bg-input border border-theme rounded-xl px-3 py-2 flex items-start justify-between gap-2">
            <div class="min-w-0">
              <span class="font-semibold text-accent">${escapeHtml(l.actor_username)}</span> • <code class="font-mono text-[11px]">${escapeHtml(l.action)}</code>${target}${det}
            </div>
            <span class="text-[11px] text-muted shrink-0">${dt}</span>
          </div>`;
        })
        .join("");
    } catch (err) {
      listEl.innerHTML = `<p class="text-rose-400">${escapeHtml(err.message)}</p>`;
    }
  }

  const adminBtn = document.getElementById("btn-admin");
  if (adminBtn) {
    adminBtn.addEventListener("click", () => {
      renderAuditLogs();
    });
  }
  document.querySelectorAll('.admin-tab[data-tab="audit"]').forEach((tab) => {
    tab.addEventListener("click", () => {
      renderAuditLogs();
    });
  });
})();

// --- Navigation Mobile (Tiroir latéral off-canvas) ---
function openMobileSidebar() {
  const sidebar = document.getElementById("mobile-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const menuBtn = document.getElementById("btn-mobile-menu");
  const closeBtn = document.getElementById("btn-close-sidebar");
  if (!sidebar) return;
  sidebar.classList.remove("hidden");
  sidebar.classList.add("fixed", "inset-y-2", "left-2", "z-40", "flex");
  if (backdrop) backdrop.classList.remove("hidden");
  if (menuBtn) menuBtn.setAttribute("aria-expanded", "true");
  if (closeBtn) closeBtn.focus();
}

function closeMobileSidebar(restoreFocus = false) {
  const sidebar = document.getElementById("mobile-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const menuBtn = document.getElementById("btn-mobile-menu");
  if (!sidebar) return;
  const wasOpen = !sidebar.classList.contains("hidden") && window.innerWidth < 768;
  sidebar.classList.remove("fixed", "inset-y-2", "left-2", "z-40", "flex");
  sidebar.classList.add("hidden");
  if (backdrop) backdrop.classList.add("hidden");
  if (menuBtn) {
    menuBtn.setAttribute("aria-expanded", "false");
    if (restoreFocus && wasOpen) {
      menuBtn.focus();
    }
  }
}

(function initMobileNavigation() {
  const menuBtn = document.getElementById("btn-mobile-menu");
  const closeBtn = document.getElementById("btn-close-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const sidebar = document.getElementById("mobile-sidebar");

  if (menuBtn) menuBtn.addEventListener("click", openMobileSidebar);
  if (closeBtn) closeBtn.addEventListener("click", () => closeMobileSidebar(true));
  if (backdrop) backdrop.addEventListener("click", () => closeMobileSidebar(true));

  if (sidebar) {
    sidebar.addEventListener("click", (e) => {
      if (e.target.closest("#channels-list button, #users-list button, #btn-new-channel, #btn-profile, #btn-admin")) {
        closeMobileSidebar(false);
      }
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeMobileSidebar(true);
    }
  });

  window.addEventListener("resize", () => {
    if (window.innerWidth >= 768) {
      closeMobileSidebar(false);
    }
  });
})();

// --- v1.0.0 : Sourdine par canal, Galerie média & Outbox offline ---
function syncChannelMuteButton() {
  const btn = document.getElementById("btn-mute-channel");
  if (!btn || !state.currentChannel) return;
  const muted = Boolean(state.currentChannel.muted);
  btn.innerHTML = muted ? UI_ICONS.bellOffMd : UI_ICONS.bellMd;
  btn.setAttribute("aria-pressed", muted ? "true" : "false");
  btn.title = muted ? "Canal en sourdine (cliquer pour réactiver)" : "Mettre ce canal en sourdine";
}

async function renderChannelMediaGallery(kind = "all") {
  const grid = document.getElementById("media-gallery-grid");
  if (!grid || !state.currentChannel) return;
  document.querySelectorAll(".media-kind-btn").forEach((b) => {
    const active = b.dataset.mediaKind === kind;
    b.className = `media-kind-btn px-3 py-1 rounded-full ${active ? "item-active font-medium" : "bg-input text-muted"}`;
  });
  grid.innerHTML = `<p class="col-span-full text-xs text-muted py-4 text-center">Chargement des médias...</p>`;
  try {
    const items = await api(`/api/channels/${state.currentChannel.id}/media?kind=${encodeURIComponent(kind)}`);
    if (!items.length) {
      grid.innerHTML = `<p class="col-span-full text-xs text-muted py-6 text-center">Aucun média partagé dans ce canal.</p>`;
      return;
    }
    grid.innerHTML = items
      .map((item) => {
        const url = `/api/files/${item.id}`;
        const isImg = !item.is_voice && String(item.mime_type || "").startsWith("image/");
        const preview = isImg
          ? `<img src="${url}" alt="${escapeHtml(item.filename)}" loading="lazy" class="w-full h-28 object-cover rounded-xl border border-theme" />`
          : `<div class="w-full h-28 rounded-xl bg-elevated border border-theme flex flex-col items-center justify-center p-2 text-center">
              <span class="text-muted mb-1.5 inline-flex items-center justify-center">${item.is_voice ? UI_ICONS.micLg : UI_ICONS.fileLg}</span>
              <span class="text-[11px] font-medium truncate w-full">${escapeHtml(item.filename)}</span>
            </div>`;
        return `<div class="bg-input border border-theme rounded-2xl p-2 flex flex-col gap-1.5">
          ${preview}
          <div class="flex items-center justify-between gap-1 text-[10px] text-muted px-0.5">
            <span class="truncate">${escapeHtml(item.username)} • ${formatBytes(item.size)}</span>
            <a href="${url}" download="${escapeHtml(item.filename)}" class="text-accent font-semibold shrink-0 hover:underline">Téléch.</a>
          </div>
        </div>`;
      })
      .join("");
  } catch (err) {
    grid.innerHTML = `<p class="col-span-full text-xs text-rose-400">${escapeHtml(err.message)}</p>`;
  }
}

(function initV070Features() {
  renderOutboxBanner();
  const clearOutboxBtn = document.getElementById("btn-clear-outbox");
  if (clearOutboxBtn) {
    clearOutboxBtn.addEventListener("click", () => writeOutbox([]));
  }

  const muteBtn = document.getElementById("btn-mute-channel");
  if (muteBtn) {
    muteBtn.addEventListener("click", async () => {
      if (!state.currentChannel) return;
      const nextMuted = !Boolean(state.currentChannel.muted);
      try {
        await api(`/api/channels/${state.currentChannel.id}/mute`, {
          method: "POST",
          body: JSON.stringify({ muted: nextMuted }),
        });
        state.currentChannel.muted = nextMuted ? 1 : 0;
        const found = state.channels.find((c) => c.id === state.currentChannel.id);
        if (found) found.muted = nextMuted ? 1 : 0;
        syncChannelMuteButton();
        renderSidebar();
      } catch (err) {
        alert(err.message);
      }
    });
  }

  const galleryBtn = document.getElementById("btn-media-gallery");
  const galleryModal = document.getElementById("modal-media-gallery");
  const closeGalleryBtn = document.getElementById("close-media-modal");
  if (galleryBtn && galleryModal) {
    galleryBtn.addEventListener("click", () => {
      if (!state.currentChannel) return;
      galleryModal.classList.remove("hidden");
      renderChannelMediaGallery("all");
    });
  }
  if (closeGalleryBtn && galleryModal) {
    closeGalleryBtn.addEventListener("click", () => galleryModal.classList.add("hidden"));
  }
  document.querySelectorAll(".media-kind-btn").forEach((btn) => {
    btn.addEventListener("click", () => renderChannelMediaGallery(btn.dataset.mediaKind || "all"));
  });

  const chanTitle = document.getElementById("current-channel-name");
  if (chanTitle) {
    new MutationObserver(() => syncChannelMuteButton()).observe(chanTitle, { childList: true, characterData: true, subtree: true });
  }
})();



// --- v1.2.0 : Rail d'Espaces & Modale Créer/Rejoindre ---
function renderSpacesRail() {
  const rail = $("spaces-rail");
  const titleEl = $("current-space-name");
  if (!rail) return;
  rail.innerHTML = "";
  const activeSpace = state.spaces.find((s) => s.id === state.currentSpaceId);
  if (titleEl && activeSpace) titleEl.textContent = activeSpace.name;

  const settingsBtn = $("btn-space-settings");
  if (settingsBtn && activeSpace) {
    const spRole = activeSpace.my_role || activeSpace.role;
    const canManage = state.user?.role === "admin" || spRole === "owner" || spRole === "admin";
    settingsBtn.classList.toggle("hidden", !canManage);
  }

  state.spaces.forEach((sp) => {
    const isActive = sp.id === state.currentSpaceId;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", isActive ? "true" : "false");
    btn.title = sp.name;
    const hasAvatar = Boolean(sp.avatar_url);
    const hasIcon = Boolean(sp.icon && sp.icon.trim());
    btn.className = `relative shrink-0 h-11 ${hasAvatar ? (isActive ? "w-11 p-0.5" : "w-11 p-0") : "min-w-11 px-2.5"} rounded-2xl ${hasIcon && !hasAvatar ? "text-xl leading-none" : "text-sm font-bold"} border transition flex items-center justify-center ${
      isActive ? "btn-accent border-transparent shadow-sm" : "bg-elevated/80 border-theme text-muted hover:opacity-90"
    }`;
    if (hasAvatar) {
      const img = document.createElement("img");
      img.src = sp.avatar_url;
      img.alt = "";
      img.className = isActive ? "w-full h-full object-cover rounded-[14px]" : "w-full h-full object-cover rounded-2xl";
      btn.appendChild(img);
    } else {
      btn.textContent = hasIcon ? sp.icon.trim() : sp.name.slice(0, 2).toUpperCase();
    }
    if (!isActive && sp.unread_count > 0) {
      const badge = document.createElement("span");
      badge.className = "absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-rose-500 text-white text-[10px] flex items-center justify-center";
      badge.textContent = sp.unread_count > 99 ? "99+" : String(sp.unread_count);
      btn.appendChild(badge);
    }
    btn.onclick = async () => {
      if (state.currentSpaceId === sp.id) return;
      state.currentSpaceId = sp.id;
      state.currentChannel = null;
      await refreshData();
      const firstPub = state.channels.find((c) => c.type !== "dm") || state.channels[0];
      if (firstPub) await selectChannel(firstPub);
    };
    rail.appendChild(btn);
  });
}

(function initSpaceModal() {
  const modal = $("space-modal");
  const btnOpen = $("btn-space-modal");
  const btnClose = $("btn-close-space-modal");
  const errEl = $("space-modal-error");
  if (!modal || !btnOpen) return;

  const showErr = (msg) => {
    errEl.textContent = msg;
    errEl.classList.remove("hidden");
  };
  const close = () => {
    modal.classList.add("hidden");
    errEl.classList.add("hidden");
  };

  btnOpen.onclick = () => {
    errEl.classList.add("hidden");
    modal.classList.remove("hidden");
  };
  btnClose.onclick = close;
  modal.addEventListener("click", (e) => {
    if (e.target === modal) close();
  });

  $("join-space-form").onsubmit = async (e) => {
    e.preventDefault();
    errEl.classList.add("hidden");
    const code = $("join-space-code").value.trim();
    if (!code) return;
    try {
      const res = await api(`/api/invites/${encodeURIComponent(code)}/join`, { method: "POST" });
      $("join-space-code").value = "";
      if (res?.space?.id) state.currentSpaceId = res.space.id;
      close();
      await refreshData();
      const firstPub = state.channels.find((c) => c.type !== "dm") || state.channels[0];
      if (firstPub) await selectChannel(firstPub);
    } catch (err) {
      showErr(err.message || "Impossible de rejoindre cet espace.");
    }
  };

  $("create-space-form").onsubmit = async (e) => {
    e.preventDefault();
    errEl.classList.add("hidden");
    const name = $("new-space-name").value.trim();
    const description = $("new-space-desc").value.trim();
    if (!name) return;
    try {
      const sp = await api("/api/spaces", {
        method: "POST",
        body: JSON.stringify({ name, description, icon: ($("new-space-icon")?.value || "").trim() }),
      });
      $("new-space-name").value = "";
      $("new-space-desc").value = "";
      state.currentSpaceId = sp.id;
      close();
      await refreshData();
      const firstPub = state.channels.find((c) => c.type !== "dm") || state.channels[0];
      if (firstPub) await selectChannel(firstPub);
    } catch (err) {
      showErr(err.message || "Création d'espace refusée.");
    }
  };
})();

(function initSpaceSettingsModal() {
  const modal = $("space-settings-modal");
  const btnOpen = $("btn-space-settings");
  const btnClose = $("btn-close-space-settings");
  const msgEl = $("space-settings-msg");
  if (!modal || !btnOpen) return;

  const showMsg = (text, isErr = false) => {
    if (!msgEl) return;
    msgEl.textContent = text;
    msgEl.className = `text-xs ${isErr ? "text-rose-400" : "text-emerald-400"}`;
    msgEl.classList.remove("hidden");
  };
  const clearMsg = () => msgEl && msgEl.classList.add("hidden");

  async function loadMembers(spaceId) {
    const listEl = $("space-members-list");
    if (!listEl) return;
    const members = await api(`/api/spaces/${spaceId}/members`);
    listEl.innerHTML = "";
    members.forEach((m) => {
      const row = document.createElement("div");
      row.className = "flex items-center justify-between gap-2 bg-elevated border border-theme rounded-xl px-3 py-2";
      const isOwner = m.space_role === "owner";
      const isSelf = m.id === state.user?.id;
      row.innerHTML = `
        <div class="truncate">
          <span class="font-medium">${escapeHtml(m.display_name)}</span>
          <span class="text-muted">@${escapeHtml(m.username)}</span>
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          ${
            isOwner
              ? `<span class="px-2 py-0.5 rounded-lg bg-accent/15 text-accent text-[11px] font-semibold">Owner</span>`
              : `<select class="role-sel px-2 py-1 rounded-lg bg-input border border-theme text-[11px]" ${isSelf ? "disabled" : ""}>
                  <option value="member" ${m.space_role === "member" ? "selected" : ""}>Membre</option>
                  <option value="admin" ${m.space_role === "admin" ? "selected" : ""}>Admin</option>
                </select>
                ${isSelf ? "" : `<button type="button" class="rm-btn px-2 py-1 rounded-lg bg-rose-500/15 text-rose-400 text-[11px]">Retirer</button>`}`
          }
        </div>`;
      const sel = row.querySelector(".role-sel");
      if (sel) {
        sel.onchange = async () => {
          try {
            await api(`/api/spaces/${spaceId}/members/${m.id}`, {
              method: "PATCH",
              body: JSON.stringify({ role: sel.value }),
            });
            showMsg(`Rôle de @${m.username} mis à jour.`);
          } catch (err) {
            showMsg(err.message || "Erreur lors du changement de rôle.", true);
            await loadMembers(spaceId);
          }
        };
      }
      const rmBtn = row.querySelector(".rm-btn");
      if (rmBtn) {
        rmBtn.onclick = async () => {
          if (!confirm(`Retirer @${m.username} de cet espace ?`)) return;
          try {
            await api(`/api/spaces/${spaceId}/members/${m.id}`, { method: "DELETE" });
            showMsg(`@${m.username} retiré de l'espace.`);
            await loadMembers(spaceId);
          } catch (err) {
            showMsg(err.message || "Impossible de retirer ce membre.", true);
          }
        };
      }
      listEl.appendChild(row);
    });
  }

  function renderSpaceAvatarPreview(sp) {
    const box = $("edit-space-avatar-preview");
    const delAvBtn = $("btn-space-avatar-delete");
    if (!box || !sp) return;
    box.innerHTML = "";
    if (sp.avatar_url) {
      const img = document.createElement("img");
      img.src = sp.avatar_url;
      img.alt = "";
      img.className = "w-full h-full object-cover";
      box.appendChild(img);
    } else {
      const ico = (sp.icon || "").trim();
      box.textContent = ico || (sp.name || "ES").slice(0, 2).toUpperCase();
    }
    if (delAvBtn) delAvBtn.classList.toggle("hidden", !sp.avatar_url);
  }

  const avInput = $("edit-space-avatar-input");
  const avUploadBtn = $("btn-space-avatar-upload");
  const avDeleteBtn = $("btn-space-avatar-delete");
  if (avUploadBtn && avInput) {
    avUploadBtn.onclick = () => avInput.click();
    avInput.onchange = async () => {
      const f = avInput.files[0];
      if (!f) return;
      clearMsg();
      const spId = state.currentSpaceId;
      const fd = new FormData();
      fd.append("file", f);
      try {
        const res = await fetch(`/api/spaces/${spId}/avatar`, { method: "POST", body: fd });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          showMsg(err.detail || "Impossible d'enregistrer l'image.", true);
          return;
        }
        await refreshData();
        renderSpaceAvatarPreview(state.spaces.find((s) => s.id === spId));
        showMsg("Image de l'espace mise à jour.");
      } catch (err) {
        showMsg(err.message || "Erreur réseau lors de l'envoi.", true);
      } finally {
        avInput.value = "";
      }
    };
  }
  if (avDeleteBtn) {
    avDeleteBtn.onclick = async () => {
      clearMsg();
      const spId = state.currentSpaceId;
      try {
        await api(`/api/spaces/${spId}/avatar`, { method: "DELETE" });
        await refreshData();
        renderSpaceAvatarPreview(state.spaces.find((s) => s.id === spId));
        showMsg("Image retirée.");
      } catch (err) {
        showMsg(err.message || "Impossible de retirer l'image.", true);
      }
    };
  }

  btnOpen.onclick = async () => {
    const sp = state.spaces.find((s) => s.id === state.currentSpaceId);
    if (!sp) return;
    clearMsg();
    $("edit-space-icon").value = sp.icon || "";
    $("edit-space-name").value = sp.name || "";
    $("edit-space-desc").value = sp.description || "";
    renderSpaceAvatarPreview(sp);
    const danger = $("space-danger-zone");
    if (danger) danger.classList.toggle("hidden", sp.id === 1);
    modal.classList.remove("hidden");
    await loadMembers(sp.id);
  };

  if (btnClose) btnClose.onclick = () => modal.classList.add("hidden");

  const editForm = $("edit-space-form");
  if (editForm) {
    editForm.onsubmit = async (e) => {
      e.preventDefault();
      clearMsg();
      const spId = state.currentSpaceId;
      try {
        await api(`/api/spaces/${spId}`, {
          method: "PATCH",
          body: JSON.stringify({
            name: $("edit-space-name").value.trim(),
            icon: $("edit-space-icon").value.trim(),
            description: $("edit-space-desc").value.trim(),
          }),
        });
        await refreshData();
        renderSpaceAvatarPreview(state.spaces.find((s) => s.id === spId));
        showMsg("Espace mis à jour.");
      } catch (err) {
        showMsg(err.message || "Erreur lors de la mise à jour.", true);
      }
    };
  }

  const addForm = $("add-space-member-form");
  if (addForm) {
    addForm.onsubmit = async (e) => {
      e.preventDefault();
      clearMsg();
      const spId = state.currentSpaceId;
      const username = $("add-space-member-username").value.trim();
      const role = $("add-space-member-role").value;
      if (!username) return;
      try {
        await api(`/api/spaces/${spId}/members`, {
          method: "POST",
          body: JSON.stringify({ username, role }),
        });
        $("add-space-member-username").value = "";
        showMsg(`@${username} ajouté à l'espace.`);
        await loadMembers(spId);
      } catch (err) {
        showMsg(err.message || "Impossible d'ajouter cet utilisateur.", true);
      }
    };
  }

  const delBtn = $("btn-delete-space");
  if (delBtn) {
    delBtn.onclick = async () => {
      const sp = state.spaces.find((s) => s.id === state.currentSpaceId);
      if (!sp || sp.id === 1) return;
      if (!confirm(`Supprimer définitivement l'espace "${sp.name}" et tous ses canaux ?`)) return;
      try {
        await api(`/api/spaces/${sp.id}`, { method: "DELETE" });
        modal.classList.add("hidden");
        state.currentSpaceId = 1;
        state.currentChannel = null;
        await refreshData();
        const firstPub = state.channels.find((c) => c.type !== "dm") || state.channels[0];
        if (firstPub) await selectChannel(firstPub);
      } catch (err) {
        showMsg(err.message || "Impossible de supprimer cet espace.", true);
      }
    };
  }
})();
