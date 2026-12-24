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
