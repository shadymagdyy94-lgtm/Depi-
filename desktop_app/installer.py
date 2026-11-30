"""
FinTech Customer 360 - installer (built into FinTech360_Setup.exe by desktop_app/build.bat).

Installs for the current Windows user only (no administrator rights needed):
  * %LOCALAPPDATA%\\Programs\\FinTech360\\FinTech360.exe (+ icon, config.json with the project folder)
  * a desktop icon "FinTech Customer 360" and a Start-menu folder (open / stop / uninstall)
  * an entry in Settings > Apps (uninstall)

  FinTech360_Setup.exe                         install, then ask to open the dashboard
  FinTech360_Setup.exe --target <dir> --no-shortcuts --quiet   (tests: no icons, no registry, no dialogs)
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = "FinTech Customer 360"
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent / "dist"))
DEFAULT_ROOT = Path(r"E:\DEPI FineTech Project")
QUIET = "--quiet" in sys.argv


def box(text: str, flags: int = 0x40) -> int:
    if QUIET:
        print(text)
        return 6
    return ctypes.windll.user32.MessageBoxW(None, text, APP, flags)


def arg(name: str, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def find_project() -> Path | None:
    for cand in (arg("--project"), DEFAULT_ROOT, Path(sys.executable).resolve().parents[2]):
        if cand and (Path(cand) / ".venv" / "Scripts" / "streamlit.exe").exists() \
                and (Path(cand) / "dashboard" / "app.py").exists():
            return Path(cand)
    return None


def shortcut(ps_target: str, lnk_expr: str, exe: Path, ico: Path, args: str = "", desc: str = APP) -> str:
    return (f"$l={lnk_expr}; $s=$w.CreateShortcut($l); $s.TargetPath='{exe}'; $s.Arguments='{args}';"
            f"$s.WorkingDirectory='{exe.parent}'; $s.IconLocation='{ico},0'; $s.Description='{desc}'; $s.Save();")


def main() -> int:
    root = find_project()
    if root is None:
        box(f"The project folder was not found ({DEFAULT_ROOT}).\nIt must contain .venv and dashboard\\app.py.", 0x10)
        return 1
    # same drive as the project when it is not C: (Shady 2026-11-30: E:\Programs\FinTech360), else the user's Programs
    drive = root.drive.upper()
    default = (Path(drive + "\\") / "Programs" / "FinTech360" if drive and drive != "C:"
               else Path(os.environ["LOCALAPPDATA"]) / "Programs" / "FinTech360")
    target = Path(arg("--target") or default)
    target.mkdir(parents=True, exist_ok=True)
    exe, ico = target / "FinTech360.exe", target / "fintech360.ico"
    subprocess.run(["taskkill", "/IM", "FinTech360.exe", "/F"], capture_output=True, creationflags=0x08000000)
    shutil.copy2(BUNDLE / "FinTech360.exe", exe)
    shutil.copy2(BUNDLE / "fintech360.ico", ico)
    (target / "config.json").write_text(json.dumps({"project_root": str(root)}, ensure_ascii=False), encoding="utf-8")

    if "--no-shortcuts" not in sys.argv:
        ps = ("$w=New-Object -ComObject WScript.Shell; $d=[Environment]::GetFolderPath('Desktop');"
              "$m=Join-Path ([Environment]::GetFolderPath('Programs')) 'FinTech Customer 360';"
              "New-Item -ItemType Directory -Force -Path $m | Out-Null;"
              + shortcut("", "(Join-Path $d 'FinTech Customer 360.lnk')", exe, ico)
              + shortcut("", "(Join-Path $m 'FinTech Customer 360.lnk')", exe, ico)
              + shortcut("", "(Join-Path $m 'Stop FinTech Customer 360.lnk')", exe, ico, "--stop", "Stop the dashboard server")
              + shortcut("", "(Join-Path $m 'Uninstall FinTech Customer 360.lnk')", exe, ico, "--uninstall", "Uninstall"))
        key = "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\FinTech360"
        ps += (f"New-Item -Path '{key}' -Force | Out-Null;"
               f"Set-ItemProperty -Path '{key}' -Name DisplayName -Value '{APP}';"
               f"Set-ItemProperty -Path '{key}' -Name DisplayIcon -Value '{ico}';"
               f"Set-ItemProperty -Path '{key}' -Name Publisher -Value 'DEPI FinTech Project';"
               f"Set-ItemProperty -Path '{key}' -Name DisplayVersion -Value '1.0';"
               f"Set-ItemProperty -Path '{key}' -Name InstallLocation -Value '{target}';"
               f"Set-ItemProperty -Path '{key}' -Name UninstallString -Value '\"{exe}\" --uninstall';"
               f"Set-ItemProperty -Path '{key}' -Name NoModify -Value 1 -Type DWord;"
               f"Set-ItemProperty -Path '{key}' -Name NoRepair -Value 1 -Type DWord;")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, creationflags=0x08000000)
        if r.returncode != 0:
            box(f"Installed, but the shortcuts could not be created:\n{r.stderr[-400:]}", 0x30)
            return 1
    if box(f"{APP} is installed.\nA desktop icon was added.\n\nOpen the dashboard now?", 0x44) == 6 and not QUIET:
        subprocess.Popen([str(exe)], cwd=str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
