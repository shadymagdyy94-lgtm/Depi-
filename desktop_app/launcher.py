"""
FinTech Customer 360 - desktop launcher (built into FinTech360.exe by desktop_app/build.bat).

Double-click: starts the dashboard server in the background (hidden, local only 127.0.0.1:8501) if it is not
running yet, waits until it answers, then opens the dashboard in the browser. Running it again only opens the browser.

  FinTech360.exe              start (if needed) + open the browser
  FinTech360.exe --stop       stop the server
  FinTech360.exe --status     print whether the server answers
  FinTech360.exe --uninstall  remove shortcuts, the uninstall entry and the installed files
  FinTech360.exe --no-browser start only (tests)

The project folder (with its .venv and warehouse) is read from config.json next to the exe (written by the
installer); default E:\\DEPI FineTech Project. The exe does not contain the data or Python packages: it runs the
project's own venv, so it works on this machine (where the project lives).
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

APP = "FinTech Customer 360"
URL = "http://127.0.0.1:8501"
HEALTH = URL + "/_stcore/health"
HERE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FinTech360"
PIDFILE = STATE / "server.pid"
LOGFILE = STATE / "server.log"
DEFAULT_ROOT = r"E:\DEPI FineTech Project"


def message(text: str, error: bool = False) -> None:
    if "--quiet" in sys.argv:
        print(text)
        return
    ctypes.windll.user32.MessageBoxW(None, text, APP, 0x10 if error else 0x40)


def project_root() -> Path:
    try:
        return Path(json.loads((HERE / "config.json").read_text(encoding="utf-8"))["project_root"])
    except (OSError, ValueError, KeyError):
        return Path(DEFAULT_ROOT)


def alive() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def start() -> bool:
    root = project_root()
    streamlit = root / ".venv" / "Scripts" / "streamlit.exe"
    dash = root / "dashboard"
    if not streamlit.exists() or not (dash / "app.py").exists():
        message(f"Project not found:\n{root}\n\nReinstall and choose the project folder.", error=True)
        return False
    STATE.mkdir(parents=True, exist_ok=True)
    log = LOGFILE.open("a", encoding="utf-8")
    log.write(f"\n==== start {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    log.flush()
    flags = 0x08000000 | 0x00000200 | 0x00000008    # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS
    p = subprocess.Popen([str(streamlit), "run", "app.py", "--server.headless", "true"], cwd=str(dash),
                         stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags,
                         close_fds=True)
    PIDFILE.write_text(str(p.pid), encoding="utf-8")
    for _ in range(180):                               # up to 90 s (first start compiles / warms the cache)
        if alive():
            return True
        if p.poll() is not None:
            break
        time.sleep(0.5)
    message(f"The dashboard did not start.\nDetails: {LOGFILE}", error=True)
    return False


def stop() -> None:
    try:
        pid = int(PIDFILE.read_text(encoding="utf-8"))
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=0x08000000)
    except (OSError, ValueError):
        pass
    PIDFILE.unlink(missing_ok=True)
    for _ in range(20):
        if not alive():
            return
        time.sleep(0.25)


def uninstall() -> None:
    stop()
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); $p=[Environment]::GetFolderPath('Programs');"
          "Remove-Item -LiteralPath (Join-Path $d 'FinTech Customer 360.lnk') -ErrorAction SilentlyContinue;"
          "Remove-Item -LiteralPath (Join-Path $p 'FinTech Customer 360') -Recurse -ErrorAction SilentlyContinue;"
          "Remove-Item -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\FinTech360' -ErrorAction SilentlyContinue")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=0x08000000)
    # the running exe cannot delete itself: a hidden cmd removes the folder 2 s after we exit
    subprocess.Popen(f'cmd /c timeout /t 2 /nobreak >nul & rmdir /s /q "{HERE}"', shell=True, creationflags=0x08000000)
    message("FinTech Customer 360 was removed. The project folder and its data were not touched.")


def main() -> int:
    args = sys.argv[1:]
    if "--stop" in args:
        stop()
        message("Dashboard stopped.")
        return 0
    if "--status" in args:
        print("running" if alive() else "stopped")
        return 0 if alive() else 1
    if "--uninstall" in args:
        uninstall()
        return 0
    if not alive() and not start():
        return 1
    if "--no-browser" not in args:
        webbrowser.open(URL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
