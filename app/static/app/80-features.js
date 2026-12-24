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

// --- Démarrage (déplacé en fin de chargement : tous les modules sont définis) ---
initPushUI();
boot();
