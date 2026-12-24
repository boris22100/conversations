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
