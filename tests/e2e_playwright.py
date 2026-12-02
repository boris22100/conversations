import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright

PORT = 8011
BASE_URL = f"http://127.0.0.1:{PORT}"


def wait_server(url: str, timeout: float = 15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/setup-status", timeout=1) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("Le serveur FastAPI n'a pas démarré à temps.")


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

            # 3. Envoi d'un message en temps réel via WebSocket
            page.fill("#message-input", "Test E2E & Accessibilité OK")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("text=Test E2E & Accessibilité OK")

            # 4. Audit accessibilité de l'interface principale (thème BoWiz)
            assert_no_a11y_violations(axe, page, "Interface principale (BoWiz)")

            # 5. Audit accessibilité du thème Clair
            page.click("#btn-theme")  # Sombre
            page.click("#btn-theme")  # Clair
            assert_no_a11y_violations(axe, page, "Interface principale (Clair)")

            # 6. Audit accessibilité de la modale Profil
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
