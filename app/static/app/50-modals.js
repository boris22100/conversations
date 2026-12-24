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
