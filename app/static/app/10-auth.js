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
