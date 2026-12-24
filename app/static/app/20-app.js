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
