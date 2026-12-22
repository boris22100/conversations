import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright

PORT = 8011
BASE_URL = "http" + "://127.0.0.1:" + str(PORT)


def wait_server(url: str, timeout: float = 30.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            with opener.open(url + "/api/setup-status", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:
            last_err = exc
            time.sleep(0.25)
    raise RuntimeError(f"Le serveur FastAPI n'a pas démarré à temps ({last_err}).")


def assert_no_a11y_violations(axe: Axe, page, screen_name: str):
    results = axe.run(page)
    violations = results.response.get("violations", [])
    blocking = [v for v in violations if v.get("impact") in ("critical", "serious", "moderate")]
    if blocking:
        details = "\n".join(
            f"- [{v['impact']}] {v['id']}: {v['description']} ({len(v['nodes'])} éléments) -> "
            + "; ".join(", ".join(n.get("target", [])) for n in v.get("nodes", [])[:4])
            for v in blocking
        )
        raise AssertionError(f"Violations d'accessibilité détectées sur {screen_name} :\n{details}")


def main():
    tmp_dir = tempfile.mkdtemp(prefix="conv_e2e_")
    env = os.environ.copy()
    env["DATA_DIR"] = tmp_dir
    env["COOKIE_SECURE"] = "false"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        env=env,
    )
    try:
        wait_server(BASE_URL)
        axe = Axe()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})

            css_status = {"code": None}
            page.on("response", lambda r: css_status.update(code=r.status) if "/static/styles.css" in r.url else None)
            page.goto(BASE_URL, wait_until="networkidle")
            assert css_status["code"] == 200, f"/static/styles.css doit être compilé avant E2E (reçu HTTP {css_status['code']})"

            # 1. Audit accessibilité de l'écran de connexion / setup
            assert_no_a11y_violations(axe, page, "Écran Auth / Setup")

            # 2. Inscription du premier administrateur
            page.fill("#auth-username", "boris")
            page.fill("#auth-password", "password123")
            page.click("#auth-submit")

            page.wait_for_selector("#app-view:not(.hidden)")
            page.wait_for_selector("#channels-list button[aria-current='page']")
            assert page.inner_text("#current-channel-name").strip() == "général"
            assert page.locator("#channels-list button[aria-current='page']").count() == 1

            # 3. Envoi d'un message Markdown (**gras** + `code`)
            page.fill("#message-input", "Message **important** avec `systemctl status`")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("strong:has-text('important')")
            page.wait_for_selector("code:has-text('systemctl status')")

            # 3b. Espaces (v1.2.0) : création d'un second Espace, isolation et basculement via le rail
            page.click("#btn-space-modal")
            page.wait_for_selector("#space-modal:not(.hidden)")
            page.fill("#new-space-name", "Labo E2E")
            page.fill("#new-space-desc", "Espace isolé de test")
            page.click("#create-space-form button[type='submit']")
            page.wait_for_selector("#space-modal", state="hidden")
            page.wait_for_selector("#current-space-name:has-text('Labo E2E')")
            assert page.locator("#spaces-rail button[role='tab']").count() == 2
            assert page.locator("#spaces-rail button[role='tab'][aria-selected='true']").get_attribute("title") == "Labo E2E"
            page.wait_for_selector("strong:has-text('important')", state="detached")

            # Retour sur l'Espace Principal via le rail
            page.locator("#spaces-rail button[role='tab'][title='Principal']").click()
            page.wait_for_selector("#current-space-name:has-text('Principal')")
            page.wait_for_selector("strong:has-text('important')")

            # Retour sur Labo E2E : édition de l'icône et suppression via #space-settings-modal
            page.locator("#spaces-rail button[role='tab'][title='Labo E2E']").click()
            page.wait_for_selector("#current-space-name:has-text('Labo E2E')")
            page.wait_for_selector("strong:has-text('important')", state="detached")
            page.click("#btn-space-settings")
            page.wait_for_selector("#space-settings-modal:not(.hidden)")
            page.fill("#edit-space-icon", "🚀")
            page.click("#edit-space-form button[type='submit']")
            page.wait_for_selector("#spaces-rail button:has-text('🚀')")
            page.once("dialog", lambda d: d.accept())
            page.click("#btn-delete-space")
            page.wait_for_selector("#space-settings-modal", state="hidden")
            page.wait_for_selector("#current-space-name:has-text('Principal')")
            assert page.locator("#spaces-rail button[role='tab']").count() == 1
            page.wait_for_selector("strong:has-text('important')")

            # 4. Citation accessible au clavier (focus sans survol) + autocomplétion @mention
            first_msg = page.locator("[data-msg-id]").first
            reply_btn = first_msg.locator("button[title='Répondre']")
            reply_btn.focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#reply-banner:not(.hidden)")

            page.fill("#message-input", "Salut @bo")
            page.wait_for_selector("#mention-picker:not(.hidden)")
            page.keyboard.press("Enter")
            page.keyboard.type("validé !")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("text=validé !")

            # 5. Épinglage du premier message
            first_msg.locator("button.msg-pin-btn").focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#pinned-bar:not(.hidden)")

            # 6. Audits accessibilité sur les 2 thèmes (avec délai post-transition)
            assert page.get_attribute("html", "data-theme") == "dark"
            assert_no_a11y_violations(axe, page, "Interface principale (Sombre)")

            page.click("#btn-theme")  # Clair
            page.wait_for_timeout(250)
            assert page.get_attribute("html", "data-theme") == "light"
            assert_no_a11y_violations(axe, page, "Interface principale (Clair)")

            # 7. Modale Admin en thème Clair (vérifie contrastes badges/boutons) + focus trap
            page.click("#btn-admin")
            page.wait_for_selector("#modal-admin:not(.hidden)")
            page.wait_for_timeout(150)
            assert_no_a11y_violations(axe, page, "Modale Administration (Clair)")
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal-admin", state="hidden")

            # 8. Modale Profil + Setup 2FA (retour Sombre) + restauration focus
            page.click("#btn-theme")  # Sombre
            page.wait_for_timeout(250)
            assert page.get_attribute("html", "data-theme") == "dark"
            page.click("#btn-profile")
            page.wait_for_selector("#modal-profile:not(.hidden)")
            page.click("#btn-2fa-setup")
            page.wait_for_selector("#prof-2fa-setup-area:not(.hidden)")
            page.wait_for_timeout(150)
            assert_no_a11y_violations(axe, page, "Modale Profil + Setup 2FA (Sombre)")
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal-profile", state="hidden")
            assert page.evaluate("document.activeElement?.id") == "btn-profile"

            # 9. Modale Nouveau canal
            page.click("#btn-new-channel")
            page.wait_for_selector("#modal-channel:not(.hidden)")
            page.wait_for_timeout(150)
            assert_no_a11y_violations(axe, page, "Modale Nouveau canal (Sombre)")
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal-channel", state="hidden")

            # 10. Responsive Mobile (390x844) : zéro débordement horizontal + tiroir latéral
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(200)
            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            assert not overflow, "Débordement horizontal détecté sur viewport mobile 390x844"
            main_width = page.evaluate("document.getElementById('drop-zone').getBoundingClientRect().width")
            assert main_width >= 350, f"Zone de discussion trop étroite sur mobile : {main_width}px"
            assert_no_a11y_violations(axe, page, "Interface Mobile fermée (390x844)")

            page.click("#btn-mobile-menu")
            page.wait_for_timeout(250)
            assert page.get_attribute("#btn-mobile-menu", "aria-expanded") == "true"
            assert_no_a11y_violations(axe, page, "Interface Mobile tiroir ouvert (390x844)")

            page.locator("#channels-list button").first.click()
            page.wait_for_timeout(250)
            assert page.get_attribute("#btn-mobile-menu", "aria-expanded") == "false"

            browser.close()
        print("E2E Playwright & Audit Accessibilité complet (2 thèmes + 3 modales + clavier + mobile) : OK")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
