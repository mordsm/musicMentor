"""Keep Music Mentor (port 8085) permanently reachable at https://music-mentor.chef-mind.workers.dev.

Maintains:
1. Local loopback-only Music Mentor backend on http://127.0.0.1:8085
2. Healthy cloudflared quick tunnel forwarding to http://127.0.0.1:8085
3. Permanent Cloudflare Worker gateway (music-mentor.chef-mind.workers.dev) synced via MUSIC_MENTOR_ORIGIN
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
STATE = RUNTIME / "music-mentor-cloudflare.json"
SYNCED = RUNTIME / "music-mentor-permanent-origin-synced.txt"
WATCHDOG_STATE = RUNTIME / "music-mentor-cloudflare-watchdog.json"
PERMANENT_URL_FILE = RUNTIME / "music-mentor-permanent-url.txt"
WORKER_CONFIG = ROOT / "infra" / "cloudflare-music-mentor" / "wrangler.jsonc"
CLOUDFLARE_AUTH = Path(os.getenv("MUSIC_MENTOR_CF_AUTH_DIR", r"C:\workspace\chef_mind\.runtime\cloudflare-config"))

HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
PUBLIC = os.getenv("MUSIC_MENTOR_PUBLIC_URL", "https://music-mentor.chef-mind.workers.dev").rstrip("/")
LOCAL_ORIGIN = os.getenv("MUSIC_MENTOR_LOCAL_ORIGIN", "http://127.0.0.1:8085").rstrip("/")
LOCAL_PORT = int(os.getenv("MUSIC_MENTOR_PORT", "8085"))

_origin_failures = 0


def _cf_env() -> dict[str, str]:
    env = os.environ.copy()
    env["NODE_USE_SYSTEM_CA"] = "1"
    env["WRANGLER_SEND_METRICS"] = "false"
    env["npm_config_cache"] = str(RUNTIME / "npm-cache")
    if CLOUDFLARE_AUTH.exists():
        env["XDG_CONFIG_HOME"] = str(CLOUDFLARE_AUTH)
    return env


def run(args: list[str], **kwargs):
    env = kwargs.pop("env", None) or _cf_env()
    return subprocess.run(
        args,
        check=False,
        cwd=ROOT,
        creationflags=HIDDEN,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        **kwargs,
    )


def healthy(url: str | None) -> bool:
    if not url or not (
        url in (LOCAL_ORIGIN, PUBLIC) or re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", url)
    ):
        return False
    if url == LOCAL_ORIGIN:
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"{url}/api/health", timeout=6) as resp:
                if resp.status != 200:
                    return False
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                return isinstance(data, dict) and data.get("status") == "ok"
        except (OSError, ValueError, urllib.error.URLError):
            return False

    check_gateway = "true" if url == PUBLIC else "false"
    script = (
        "const [url, reqGw] = process.argv.slice(1);"
        "process.exitCode = 1;"
        "fetch(url + '/api/health', {signal: AbortSignal.timeout(10000)})"
        ".then(async r => {"
        "  if (r.status !== 200) return;"
        "  if (reqGw === 'true' && r.headers.get('x-music-mentor-gateway') !== 'permanent') return;"
        "  const d = await r.json();"
        "  if (d && d.status === 'ok') process.exitCode = 0;"
        "}).catch(() => { process.exitCode = 1; });"
    )
    res = run(["node", "-e", script, url, check_gateway], timeout=15)
    return res.returncode == 0


def write_status(phase: str, **details) -> None:
    RUNTIME.mkdir(exist_ok=True)
    WATCHDOG_STATE.write_text(
        json.dumps(
            {
                "pid": os.getpid(),
                "phase": phase,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "local_origin": LOCAL_ORIGIN,
                "public_url": PUBLIC,
                **details,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def ensure_local_backend() -> bool:
    if healthy(LOCAL_ORIGIN):
        return True
    python_exe = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python_exe.exists():
        python_exe = Path(shutil.which("python") or sys.executable)
    RUNTIME.mkdir(exist_ok=True)
    out_log = RUNTIME / f"music-mentor-{LOCAL_PORT}.out.log"
    err_log = RUNTIME / f"music-mentor-{LOCAL_PORT}.err.log"
    with out_log.open("a", encoding="utf-8") as out, err_log.open("a", encoding="utf-8") as err:
        subprocess.Popen(
            [
                str(python_exe),
                str(ROOT / "tools" / "mentor_web_server.py"),
                "--host",
                "127.0.0.1",
                "--port",
                str(LOCAL_PORT),
            ],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=HIDDEN,
        )
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if healthy(LOCAL_ORIGIN):
            return True
        time.sleep(1)
    return healthy(LOCAL_ORIGIN)


def wrangler_command() -> list[str]:
    for base in (
        Path(r"C:\workspace\chef_mind\.runtime\npm-cache\_npx"),
        Path(r"C:\workspace\self_manage\.runtime\npm-cache\_npx"),
        RUNTIME / "npm-cache" / "_npx",
    ):
        if not base.exists():
            continue
        for path in base.glob("*/node_modules/wrangler/bin/wrangler.js"):
            pkg = path.parent.parent / "package.json"
            if pkg.is_file():
                try:
                    if json.loads(pkg.read_text(encoding="utf-8")).get("version") == "4.152.0":
                        return ["node", str(path)]
                except Exception:
                    continue
        for path in base.glob("*/node_modules/wrangler/bin/wrangler.js"):
            return ["node", str(path)]
    return ["npx.cmd", "--yes", "wrangler@4.152.0"]


def deploy_worker() -> None:
    res = run([*wrangler_command(), "deploy", "--config", str(WORKER_CONFIG)], timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"Worker deploy failed: {res.stderr or res.stdout}")


def synchronize_origin(origin: str) -> None:
    res = run(
        [*wrangler_command(), "secret", "put", "MUSIC_MENTOR_ORIGIN", "--config", str(WORKER_CONFIG)],
        input=origin + "\n",
        timeout=90,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Gateway origin sync failed: {res.stderr or res.stdout}")
    SYNCED.write_text(origin, encoding="ascii")
    PERMANENT_URL_FILE.write_text(PUBLIC, encoding="ascii")


def restart_tunnel(state: dict) -> dict:
    old_pid = int(state.get("process_id", 0) or 0)
    if old_pid:
        started = str(state.get("started_at", ""))
        if re.fullmatch(r"[0-9T:.+Z-]+", started):
            script = (
                f"$p=Get-Process -Id {old_pid} -ErrorAction SilentlyContinue;"
                f"if($p -and $p.ProcessName -eq 'cloudflared' -and $p.StartTime.ToUniversalTime().ToString('o') -eq '{started}'){{"
                f"Stop-Process -Id {old_pid} -Force}};exit 0"
            )
            run(["powershell.exe", "-NoProfile", "-Command", script], timeout=10)

    executable = shutil.which("cloudflared") or r"C:\Program Files (x86)\cloudflared\cloudflared.exe"
    if not Path(executable).exists():
        raise RuntimeError("cloudflared executable not found")

    RUNTIME.mkdir(exist_ok=True)
    stamp = str(time.time_ns())
    out_path = RUNTIME / f"music-mentor-origin-{stamp}.out.log"
    err_path = RUNTIME / f"music-mentor-origin-{stamp}.err.log"
    with out_path.open("w", encoding="utf-8") as out, err_path.open("w", encoding="utf-8") as err:
        process = subprocess.Popen(
            [
                executable,
                "tunnel",
                "--no-autoupdate",
                "--protocol",
                "http2",
                "--edge-ip-version",
                "4",
                "--url",
                LOCAL_ORIGIN,
            ],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=HIDDEN,
        )
    metadata = run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"$p=Get-Process -Id {process.pid};@{{process_id=$p.Id;executable=$p.Path;started_at=$p.StartTime.ToUniversalTime().ToString('o')}}|ConvertTo-Json -Compress",
        ],
        timeout=10,
    )
    meta_dict = json.loads(metadata.stdout) if metadata.stdout.strip() else {"process_id": process.pid}
    new_state = {
        **meta_dict,
        "origin": LOCAL_ORIGIN,
        "url": "",
        "public_url": PUBLIC,
        "stdout_log": str(out_path),
        "stderr_log": str(err_path),
    }
    STATE.write_text(json.dumps(new_state, indent=2), encoding="utf-8")

    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"cloudflared exited early; see {err_path}")
        text = err_path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
        if match and "Registered tunnel connection" in text:
            new_state["url"] = match.group()
            STATE.write_text(json.dumps(new_state, indent=2), encoding="utf-8")
            if healthy(new_state["url"]):
                return new_state
        time.sleep(2)
    raise RuntimeError(f"New tunnel origin did not pass health check; see {err_path}")


def cycle(*, confirm_failures: bool = True, deploy: bool = False) -> None:
    global _origin_failures
    if not ensure_local_backend():
        write_status("waiting_for_local_music_mentor")
        return
    if deploy:
        write_status("deploying_worker")
        deploy_worker()

    state = json.loads(STATE.read_text(encoding="utf-8-sig")) if STATE.exists() else {}
    if not healthy(state.get("url")):
        _origin_failures += 1
        if confirm_failures and _origin_failures < 2 and state.get("url"):
            write_status("confirming_origin_failure", consecutive_failures=_origin_failures)
            return
        write_status("repairing_origin")
        state = restart_tunnel(state)
    _origin_failures = 0

    origin = state["url"]
    if not SYNCED.exists() or SYNCED.read_text(encoding="ascii", errors="ignore").strip() != origin:
        write_status("syncing_origin", origin=origin)
        synchronize_origin(origin)
        for _ in range(8):
            time.sleep(2)
            if healthy(PUBLIC):
                write_status("connected", origin=origin)
                return

    if not healthy(PUBLIC):
        write_status("repairing_public_gateway", origin=origin)
        synchronize_origin(origin)
        for _ in range(8):
            time.sleep(2)
            if healthy(PUBLIC):
                write_status("connected", origin=origin)
                return
        write_status("waiting_for_public_gateway", origin=origin)
        return

    write_status("connected", origin=origin)


def main() -> None:
    parser = argparse.ArgumentParser(description="Keep Music Mentor permanent Cloudflare Worker gateway connected.")
    parser.add_argument("--deploy", action="store_true", help="Deploy the Cloudflare Worker before syncing origin.")
    parser.add_argument("--watch", action="store_true", help="Continuously keep the local tunnel and permanent Worker synced.")
    parser.add_argument("--interval", type=int, default=45, help="Watch check interval in seconds.")
    args = parser.parse_args()

    RUNTIME.mkdir(exist_ok=True)
    cycle(confirm_failures=False, deploy=args.deploy)
    if not args.watch:
        print(json.dumps(json.loads(WATCHDOG_STATE.read_text(encoding="utf-8")), ensure_ascii=False, indent=2))
        return

    while True:
        time.sleep(max(15, args.interval))
        try:
            cycle(confirm_failures=True, deploy=False)
        except Exception as exc:
            write_status("error", error=str(exc))


if __name__ == "__main__":
    main()
