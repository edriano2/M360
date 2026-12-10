from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

APP_DIR = Path(__file__).resolve().parent
PYTHON = APP_DIR / "python" / "python.exe"
LAUNCHER = APP_DIR / "launcher.py"
APP_URL = "http://127.0.0.1:8501"
LOG_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Mercado360" / "BI_Financeiro_Web" / "Logs"
LOG_FILE = LOG_DIR / "streamlit.log"
BOOTSTRAP_LOG = LOG_DIR / "bootstrap.log"
PROCESS = None
START_ERROR = ""

LOADING_PAGE = '''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mercado360 | BI Financeiro</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f3f6fa;font:16px Arial,sans-serif;color:#1d3b63}
.card{width:min(540px,90vw);padding:36px 32px;background:white;border:1px solid #d9e1ea;border-top:6px solid #117a72;border-radius:12px;box-shadow:0 12px 36px #1d3b631a;text-align:center}
.spinner{width:42px;height:42px;margin:4px auto 20px;border:4px solid #dbe6ef;border-top-color:#117a72;border-radius:50%;animation:spin .9s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}h1{font-size:22px;margin:0 0 10px}p{line-height:1.5;color:#64758b;margin:0}.error{display:none;color:#9b2c20;margin-top:18px;white-space:pre-wrap;font-size:14px}
</style></head><body><main class="card"><div class="spinner" id="spinner"></div><h1 id="title">O painel está carregando</h1><p id="message">Estamos iniciando o painel financeiro. Aguarde enquanto a página fica pronta.</p><p class="error" id="error"></p></main>
<script>
async function check(){try{const r=await fetch('/status',{cache:'no-store'});const d=await r.json();if(d.status==='ready'){location.replace('http://127.0.0.1:8501');return}if(d.status==='error'){document.getElementById('spinner').style.display='none';document.getElementById('title').textContent='Não foi possível iniciar o painel';document.getElementById('message').textContent='Confira a configuração Oracle e os módulos necessários.';const e=document.getElementById('error');e.style.display='block';e.textContent='Log: '+d.log;return}}catch(e){}setTimeout(check,1000)}check();
</script></body></html>'''.encode("utf-8")


def streamlit_ready() -> bool:
    try:
        with urllib.request.urlopen(APP_URL + "/_stcore/health", timeout=0.5) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def log(message: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with BOOTSTRAP_LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {message}\n")
    except OSError:
        pass


def open_browser(url: str) -> None:
    log(f"Abrindo navegador: {url}")
    try:
        if os.name == "nt":
            os.startfile(url)
        elif not webbrowser.open(url):
            raise RuntimeError("O navegador padrão não aceitou a URL")
    except Exception as exc:
        log(f"Falha ao abrir navegador: {type(exc).__name__}: {exc}")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path == "/status":
            if START_ERROR:
                status = {"status": "error", "log": str(LOG_FILE)}
            elif streamlit_ready():
                status = {"status": "ready"}
            elif PROCESS is not None and PROCESS.poll() is not None:
                status = {"status": "error", "log": str(LOG_FILE)}
            else:
                status = {"status": "loading"}
            payload = json.dumps(status).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
        else:
            payload = LOADING_PAGE
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, _format, *_args):
        pass


def main():
    global PROCESS, START_ERROR
    log(f"Bootstrap iniciado. Pasta do app: {APP_DIR}")
    if not PYTHON.is_file() or not LAUNCHER.is_file():
        START_ERROR = f"Arquivo ausente: Python={PYTHON.is_file()}, launcher={LAUNCHER.is_file()}"
        log(START_ERROR)
        return
    if streamlit_ready():
        open_browser(APP_URL)
        return

    splash = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=splash.serve_forever, daemon=True)
    thread.start()
    splash_url = f"http://127.0.0.1:{splash.server_port}/"

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONNOUSERSITE"] = "1"
        with LOG_FILE.open("a", encoding="utf-8") as log_handle:
            log_handle.write(f"\n--- Inicialização {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            PROCESS = subprocess.Popen(
                [str(PYTHON), str(LAUNCHER)],
                cwd=os.environ.get("TEMP") or str(Path.home()),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        open_browser(splash_url)
        PROCESS.wait()
    except Exception as exc:
        START_ERROR = f"{type(exc).__name__}: {exc}"
        log(f"Falha no bootstrap: {START_ERROR}")
        open_browser(splash_url)
        time.sleep(15)
    finally:
        splash.shutdown()
        splash.server_close()


if __name__ == "__main__":
    main()
