"""Start the dashboard and API on loopback and verify both before reporting ready."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
HOST = "127.0.0.1"


def start(args):
    api = f"http://{HOST}:{args.api_port}"
    bind = "0.0.0.0" if args.lan else HOST
    ui = f"http://{HOST}:{args.ui_port}"
    venv = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = str(venv) if venv.is_file() else sys.executable
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    if not shutil.which("node") or not vite.is_file():
        raise SystemExit("Install Node.js and run npm ci in frontend first.")
    env = dict(os.environ, CORS_ORIGINS=f"{ui},http://localhost:{args.ui_port}",
               AUTO_START_CAMERA=str(args.camera).lower())
    frontend_env = dict(os.environ, VITE_API_BASE_URL=api, VITE_WS_URL=f"ws://{HOST}:{args.api_port}/ws")
    processes = []
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        processes.append(subprocess.Popen(
            [python, "-m", "uvicorn", "app.main:app", "--host", bind, "--port", str(args.api_port),
             "--no-access-log", "--no-proxy-headers"], cwd=BACKEND, env=env, creationflags=flags))
        processes.append(subprocess.Popen(
            ["node", str(vite), "--host", HOST, "--port", str(args.ui_port), "--strictPort"],
            cwd=FRONTEND, env=frontend_env, creationflags=flags))
        local = build_opener(ProxyHandler({}))
        pending = [ui + "/", api + "/api/system/health", api + "/docs"]
        deadline = time.monotonic() + 90
        while pending:
            if any(p.poll() is not None for p in processes):
                raise SystemExit("A server stopped during startup. Check dependencies and port availability.")
            if time.monotonic() >= deadline:
                raise SystemExit(f"Timed out waiting for {pending[0]}")
            try:
                with local.open(pending[0], timeout=2) as response:
                    body = response.read()
                    if pending[0] == ui + "/" and b"<title>Visualec" not in body:
                        raise SystemExit("The dashboard port belongs to another application.")
                    if response.status == 200 and body:
                        print("HTTP 200", pending.pop(0), flush=True)
            except (URLError, TimeoutError):
                time.sleep(.4)
        print(f"Visualec ready at {ui}/   API docs at {api}/docs   Press Ctrl+C to stop both.", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        raise SystemExit("A Visualec server stopped unexpectedly.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8187)
    parser.add_argument("--ui-port", type=int, default=5187)
    parser.add_argument("--lan", action="store_true", help="Enable the authenticated edge socket on the local network")
    parser.add_argument("--camera", action="store_true", help="Start camera capture on launch")
    args = parser.parse_args()
    if not (1 <= args.api_port <= 65535 and 1 <= args.ui_port <= 65535 and args.api_port != args.ui_port):
        parser.error("Choose two different ports between 1 and 65535")
    start(args)
