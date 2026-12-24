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
