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
