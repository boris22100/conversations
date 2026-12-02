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
    serious = [v for v in violations if v.get("impact") in ("critical", "serious")]
    if serious:
        details = "\n".join(
            f"- [{v['impact']}] {v['id']}: {v['description']} ({len(v['nodes'])} éléments)"
            for v in serious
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
            page = browser.new_page()
            page.goto(BASE_URL, wait_until="networkidle")

            # 1. Audit accessibilité de l'écran de connexion / setup
            assert_no_a11y_violations(axe, page, "Écran Auth / Setup")

            # 2. Inscription du premier administrateur
            page.fill("#auth-username", "boris")
            page.fill("#auth-password", "password123")
            page.click("#auth-submit")

            page.wait_for_selector("#app-view:not(.hidden)")
            assert page.inner_text("#current-channel-name").strip() == "général"

            # 3. Envoi d'un message Markdown (**gras** + `code`)
            page.fill("#message-input", "Message **important** avec `systemctl status`")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("strong:has-text('important')")
            page.wait_for_selector("code:has-text('systemctl status')")

            # 4. Citation (réponse au message) + autocomplétion @mention
            first_msg = page.locator("[data-msg-id]").first
            first_msg.hover()
            first_msg.locator("button[title='Répondre']").click()
            page.wait_for_selector("#reply-banner:not(.hidden)")

            page.fill("#message-input", "Salut @bo")
            page.wait_for_selector("#mention-picker:not(.hidden)")
            page.keyboard.press("Enter")
            page.keyboard.type("validé !")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("text=validé !")

            # 5. Épinglage du premier message
            first_msg.hover()
            first_msg.locator("button.msg-pin-btn").click()
            page.wait_for_selector("#pinned-bar:not(.hidden)")

            # 6. Audit accessibilité de l'interface principale (thème BoWiz)
            assert_no_a11y_violations(axe, page, "Interface principale (BoWiz)")

            # 7. Audit accessibilité du thème Clair
            page.click("#btn-theme")
            page.click("#btn-theme")
            assert_no_a11y_violations(axe, page, "Interface principale (Clair)")

            # 8. Audit accessibilité de la modale Profil (avec section 2FA)
            page.click("#btn-profile")
            page.wait_for_selector("#modal-profile:not(.hidden)")
            assert_no_a11y_violations(axe, page, "Modale Profil")

            browser.close()
        print("E2E Playwright & Audit Accessibilité (axe-core) : OK")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
