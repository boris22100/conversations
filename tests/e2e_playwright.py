import os
import subprocess
import sys
import tempfile
import time
import urllib.request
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
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL, wait_until="networkidle")

            # Inscription du premier administrateur
            page.fill("#auth-username", "boris")
            page.fill("#auth-password", "password123")
            page.click("#auth-submit")

            # Vérification de l'interface principale et du canal #général
            page.wait_for_selector("#app-view:not(.hidden)")
            assert page.inner_text("#current-channel-name").strip() == "général"

            # Envoi d'un message en temps réel via WebSocket
            page.fill("#message-input", "Test E2E Playwright OK")
            page.click("#message-form button[type='submit']")
            page.wait_for_selector("text=Test E2E Playwright OK")

            browser.close()
        print("E2E Playwright : OK")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
