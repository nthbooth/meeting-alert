# PyInstaller recipe for Meeting Alerts.app. Run via ./build.sh, not directly.
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

version = re.search(r'__version__ = "([^"]+)"', Path("meeting_join_alert.py").read_text()).group(1)
pw_datas, pw_binaries, pw_hidden = collect_all("playwright")  # includes its Node driver

a = Analysis(
    ["app.py"],
    datas=[("client_secret.json", ".")] + pw_datas,
    binaries=pw_binaries,
    hiddenimports=pw_hidden + ["rumps"],
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Meeting Alerts", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Meeting Alerts")
app = BUNDLE(
    coll,
    name="Meeting Alerts.app",
    bundle_identifier="at.intros.meeting-alerts",
    version=version,
    info_plist={
        "CFBundleDisplayName": "Meeting Alerts",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSUIElement": True,  # menu bar only, no Dock icon
        "LSMinimumSystemVersion": "13.0",
        "NSHumanReadableCopyright": "Internal tool - do not distribute outside the company.",
    },
)
