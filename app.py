"""Meeting Alerts.app: a menu bar app around the watcher, with first-run setup in native dialogs.

Settings and sign-ins live in ~/Library/Application Support/Meeting Alerts, the log in
~/Library/Logs/Meeting Alerts. Built into an app by build.sh; `python app.py` runs it from source.
"""
from __future__ import annotations

import fcntl
import json
import logging
import logging.handlers
import os
import plistlib
import secrets
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import meet_waiting_screen
import meeting_join_alert as m
from macdialogs import ask, copy_to_clipboard, dialog, info

log = logging.getLogger("meeting-join-alert")

LABEL = "at.intros.meeting-alerts"
LOGIN_PLIST = Path(os.environ.get("MJA_LOGIN_PLIST") or Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist")
LOG_DIR = Path.home() / "Library/Logs/Meeting Alerts"
LOG_PATH = LOG_DIR / "meeting-alerts.log"
OLD_INSTALL_GLOB = "*.meeting-join-alert.plist"  # the install.sh service this app replaces


# ---------------------------------------------------------------- process setup

def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("google_auth_oauthlib").setLevel(logging.WARNING)
    sys.excepthook = lambda *exc: log.critical("Unhandled error", exc_info=exc)
    threading.excepthook = lambda a: log.critical("Unhandled error in %s", a.thread, exc_info=(
        a.exc_type, a.exc_value, a.exc_traceback))


def single_instance() -> object | None:
    """A lock held for the life of the process, or None if another copy is already running."""
    m.DATA_DIR.mkdir(parents=True, exist_ok=True)
    f = open(m.DATA_DIR / ".lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def app_location_problem() -> str | None:
    """Unsigned apps run from Downloads or the disk image get a temporary, random path from macOS."""
    if not m.FROZEN:
        return None
    exe = sys.executable
    if "/AppTranslocation/" in exe or exe.startswith("/Volumes/"):
        return ("Please drag Meeting Alerts into your Applications folder first, then open it from there.\n\n"
                "(Opened from Downloads or the disk image, it can't set itself up to start at login.)")
    return None


# ---------------------------------------------------------------- start at login

def program_arguments() -> list[str]:
    if m.FROZEN:
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve())]


def login_item_enabled() -> bool:
    return LOGIN_PLIST.exists()


def set_login_item(on: bool) -> None:
    """A per-user LaunchAgent: starts the app at login, and restarts it if it crashes (not after Quit)."""
    if not on:
        LOGIN_PLIST.unlink(missing_ok=True)
        log.info("Start at login turned off")
        return
    LOGIN_PLIST.parent.mkdir(parents=True, exist_ok=True)
    LOGIN_PLIST.write_bytes(plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": program_arguments(),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 30,
        "ProcessType": "Interactive",
        "LimitLoadToSessionType": "Aqua",
    }))
    log.info("Start at login turned on")


# ---------------------------------------------------------------- the old install.sh version

def find_old_install() -> tuple[Path, str] | None:
    """(folder, launchd label) of a service set up by install.sh, if there is one."""
    for plist in sorted((Path.home() / "Library/LaunchAgents").glob(OLD_INSTALL_GLOB)):
        try:
            d = plistlib.loads(plist.read_bytes())
        except Exception:
            continue
        folder = Path(d.get("WorkingDirectory", ""))
        if (folder / "config.json").exists() or (folder / "google_token.json").exists():
            return folder, d.get("Label", plist.stem)
    return None


def stop_old_install(label: str) -> None:
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{label}"], capture_output=True)
    (Path.home() / "Library/LaunchAgents" / f"{label}.plist").unlink(missing_ok=True)
    log.info("Stopped and removed the old %s service", label)


def import_old_install(folder: Path) -> None:
    """Copy settings, sign-ins and alert history from an install.sh folder. The folder itself is left alone."""
    m.DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "google_token.json", "alerted.json"):
        if (folder / name).exists():
            shutil.copy2(folder / name, m.DATA_DIR / name)
            os.chmod(m.DATA_DIR / name, 0o600)
    cfg = m.load_config()
    src = folder / cfg["meet_profile_dir"]
    if src.is_dir():
        dst = m.meet_profile(cfg)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns("Singleton*"))
        os.chmod(dst, 0o700)
    # settings only the old script used
    raw = m.raw_config()
    for k in ("service_account_file", "workspace_domain", "meet_method"):
        raw.pop(k, None)
    m.CONFIG_PATH.write_text(json.dumps(raw, indent=2) + "\n")
    log.info("Imported settings and sign-ins from %s", folder)


# ---------------------------------------------------------------- setup steps (each usable on its own)

def full_name() -> str:
    r = subprocess.run(["id", "-F"], capture_output=True, text=True)
    return r.stdout.strip()


def google_email(cfg: dict) -> str | None:
    try:
        gs = m.google_session(cfg)
        r = gs.get(f"{m.CALENDAR_API}/calendars/primary", timeout=15)
        return r.json().get("id") if r.ok else None
    except BaseException:
        return None


def setup_google(cfg: dict, again: bool = False) -> bool:
    """Calendar sign-in. False if the person gave up."""
    intro = ("Sign in to Google again.\n\n" if again else "Step 1: connect your Google Calendar.\n\n")
    while True:
        b = ask(intro + "A browser tab will open. Choose your work Google account and allow Meeting Alerts to "
                "see your calendar (read only).", "Cancel", "Open browser", cancel="Cancel")
        if not b:
            return False
        try:
            m.google_sign_in(cfg, timeout=600)
        except Exception as e:
            log.warning("Google sign-in didn't complete: %s", e)
            if not ask(f"Sign-in didn't complete ({e}).", "Cancel", "Try again", cancel="Cancel", icon="caution"):
                return False
            continue
        email = google_email(cfg)
        log.info("Signed in to Google Calendar%s", f" as {email}" if email else "")
        return True


def setup_name(cfg: dict) -> bool:
    current = ", ".join(m.raw_config().get("my_names") or []) or full_name()
    r = dialog("Your name as it appears in Google Meet and Zoom.\n\nMeeting Alerts uses it to tell you apart "
               "from other people, and stops alerting once you've joined. Separate several spellings with "
               "commas.", ("Cancel", "Save"), default="Save", cancel="Cancel", answer=current)
    if not r:
        return False
    names = [n.strip() for n in r[1].split(",") if n.strip()]
    if not names:
        info("Please enter at least one name.", icon="caution")
        return setup_name(cfg)
    m.update_config({"my_names": names}, cfg)
    return True


def setup_meet(cfg: dict, again: bool = False) -> bool:
    """Sign in the waiting-screen Chrome. True if signed in (or skipped on purpose)."""
    if not Path(meet_waiting_screen.CHROME).exists():
        info("Google Chrome isn't installed, so Meeting Alerts can't see who's in Google Meet calls. "
             "Zoom and Teams reminders still work.\n\nInstall Chrome, then choose “Sign in to Google Meet "
             "again…” from the Meeting Alerts menu.", icon="caution")
        return True
    profile = m.meet_profile(cfg)
    while True:
        b = ask(("Sign in to Google Meet again.\n\n" if again else "Step 2: let Meeting Alerts see who's waiting "
                 "in your Google Meet calls.\n\n") +
                "A separate Chrome window will open. Sign in with your work Google account there, then quit that "
                "Chrome window with ⌘Q.\n\nMeeting Alerts only reads the waiting screen - it never joins a call.",
                "Skip", "Open Chrome", cancel="Skip")
        if not b:
            return True
        meet_waiting_screen.open_sign_in_window(profile)
        if meet_waiting_screen.WaitingScreen(profile).signed_in:
            log.info("Meet waiting-screen browser signed in")
            return True
        if not ask("It doesn't look like you signed in.", "Skip", "Try again", cancel="Skip", icon="caution"):
            return True


def setup_phone(cfg: dict) -> None:
    """Choose, test and save phone notifications (ntfy or Gotify)."""
    targets = cfg.get("push") or []
    if targets:
        b = ask(f"Phone alerts are on: {', '.join(m.push_label(t) for t in targets)}.",
                "Turn off", "Set up again", "Done", default="Done")
        if b == "Turn off":
            m.update_config({"push": []}, cfg)
            info("Phone alerts are off.")
        if b != "Set up again":
            return
    b = ask("Get meeting alerts on your phone too?\n\n"
            "• ntfy - free app for iPhone and Android, nothing else to set up.\n"
            "• Gotify - Android only, needs your own Gotify server.",
            "No thanks", "Gotify", "ntfy", default="ntfy", cancel="No thanks")
    if not b:
        if "push" not in m.raw_config():
            m.update_config({"push": []}, cfg)  # remember that we asked
        return
    target = ntfy_target() if b == "ntfy" else gotify_target()
    while target:
        label = m.push_label(target)
        results = m.send_push("Test from Meeting Alerts", "Phone alerts work. Tap to open a link like a real alert.",
                              "https://meet.google.com", {**cfg, "push": [target]})
        err = results[0][1] if results else "not sent"
        if err:
            b = ask(f"Couldn't send a test to {label}:\n\n{err}", "Cancel", "Change settings", "Try again",
                    cancel="Cancel", icon="caution")
            if not b:
                return
            if b == "Change settings":
                target = ntfy_target(target) if target["service"] == "ntfy" else gotify_target(target)
            continue
        b = ask("A test alert was sent. Did it arrive on your phone?", "Cancel", "No", "Yes", cancel="Cancel")
        if not b:
            return
        if b == "Yes":
            break
        hint = (f"• the ntfy app is subscribed to exactly {target['topic']}\n• notifications are allowed for ntfy"
                if target["service"] == "ntfy" else "• the Gotify app is logged in to your server\n"
                "• Android isn't battery-optimising the Gotify app")
        if not ask(f"Check that:\n{hint}\n• Focus / Do Not Disturb isn't on.", "Cancel", "Send again",
                   cancel="Cancel"):
            return
    if not target:
        return
    b = ask("Alert your phone for every meeting alert, or only when you're away from this Mac?\n\n"
            "(Away = no keyboard or mouse use for 2 minutes.)", "Every time", "Only when I'm away",
            default="Only when I'm away")
    m.update_config({"push": [target], "push_only_when_idle_seconds": 120 if b == "Only when I'm away" else 0},
                    cfg)
    info(f"Phone alerts are on ({m.push_label(target)}).")


def ntfy_target(prev: dict | None = None) -> dict | None:
    topic = (prev or {}).get("topic") or f"mja-{secrets.token_hex(12)}"
    copy_to_clipboard(topic)
    r = dialog("1. Install the free ntfy app from the App Store or Google Play.\n"
               "2. In the app tap +, enter this topic and tap Subscribe (leave the server as ntfy.sh).\n\n"
               "The topic is also on your clipboard. Keep it private: anyone who knows it can read your alerts.",
               ("Cancel", "Use my own server…", "I've subscribed"), default="I've subscribed", cancel="Cancel",
               answer=topic)
    if not r:
        return None
    topic = r[1].strip() or topic
    target = {"service": "ntfy", "topic": topic}
    if r[0] == "Use my own server…":
        s = dialog("Your ntfy server address:", ("Cancel", "Next"), default="Next", cancel="Cancel",
                   answer=(prev or {}).get("server") or "https://")
        if not s:
            return None
        target["server"] = s[1].strip()
        t = dialog("Access token for the topic (tk_…), if it needs one. Leave empty if not.",
                   ("Cancel", "Next"), default="Next", cancel="Cancel", answer="", hidden=True)
        if not t:
            return None
        if t[1].strip():
            target["token"] = t[1].strip()
    return target


def gotify_target(prev: dict | None = None) -> dict | None:
    s = dialog("Your Gotify server address:", ("Cancel", "Next"), default="Next", cancel="Cancel",
               answer=(prev or {}).get("server") or "https://")
    if not s or not s[1].strip().startswith(("http://", "https://")):
        return None
    t = dialog("An application token from your Gotify server (web UI → Apps → Create application):",
               ("Cancel", "Next"), default="Next", cancel="Cancel", answer="", hidden=True)
    if not t or not t[1].strip():
        return None
    return {"service": "gotify", "server": s[1].strip(), "token": t[1].strip()}


def send_test_alert(cfg: dict) -> None:
    m.notify("Alex Example is in the call", "Example meeting - this is what an alert looks like",
             "https://meet.google.com", {**cfg, "push": []})


# ---------------------------------------------------------------- first run

def first_run(cfg: dict) -> bool:
    """Walk through anything not set up yet. False if the person quit part-way (they resume next time)."""
    raw = m.raw_config()
    if not raw.get("setup_complete"):
        old = find_old_install()
        if old and not raw:
            b = ask(f"Found your existing Meeting Alerts setup in\n{old[0]}\n\nImport its settings and "
                    "sign-ins? The old version is switched off either way; its folder is left as it is.",
                    "Start fresh", "Import", default="Import")
            if b == "Import":
                stop_old_install(old[1])
                import_old_install(old[0])
                cfg.clear()
                cfg.update(m.load_config())
            else:
                stop_old_install(old[1])
        elif not ask("Meeting Alerts tells you when someone is waiting in your meeting before you've joined, and "
                     "reminds you just before Zoom and Teams calls.\n\nSetting it up takes about two minutes.",
                     "Quit", "Set up", cancel="Quit"):
            return False

    if not m.load_google_creds() and not setup_google(cfg):
        return False
    if not cfg.get("my_names") and not setup_name(cfg):
        return False
    if not raw.get("setup_complete"):
        if not meet_waiting_screen.WaitingScreen(m.meet_profile(cfg)).signed_in:
            setup_meet(cfg)
        if "push" not in m.raw_config():
            setup_phone(cfg)
        set_login_item(True)
        m.update_config({"setup_complete": True}, cfg)
        send_test_alert(cfg)
        info("You're all set.\n\nMeeting Alerts runs in the menu bar (◉) and starts when you log in. "
             "That was a sample alert - you'll get one like it when someone joins before you.")
    return True


# ---------------------------------------------------------------- menu bar

def run_menu(cfg: dict, watcher: m.Watcher, stop: threading.Event, worker: threading.Thread) -> None:
    import rumps

    busy = threading.Lock()  # one settings dialog at a time

    def in_background(fn):
        """Menu callbacks run on the main thread; dialogs block, so run them on their own thread."""
        def callback(_sender):
            def run():
                if not busy.acquire(blocking=False):
                    return
                try:
                    fn()
                except Exception:
                    log.exception("Menu action failed")
                finally:
                    busy.release()
            threading.Thread(target=run, daemon=True).start()
        return callback

    class MenuApp(rumps.App):
        def __init__(self):
            super().__init__("Meeting Alerts", title="◉", quit_button=None)
            self.status = rumps.MenuItem("Starting…")
            self.next = rumps.MenuItem("")
            self.login = rumps.MenuItem("Start at login", callback=self.toggle_login)
            self.menu = [
                self.status, self.next, None,
                rumps.MenuItem("Phone alerts…", callback=in_background(lambda: setup_phone(cfg))),
                rumps.MenuItem("Your name in meetings…", callback=in_background(lambda: setup_name(cfg))),
                rumps.MenuItem("Send a test alert", callback=in_background(lambda: send_test_alert(cfg))),
                None,
                rumps.MenuItem("Sign in to Google again…", callback=in_background(watcher.calendar.sign_in_now)),
                rumps.MenuItem("Sign in to Google Meet again…", callback=self.meet_sign_in),
                None,
                self.login,
                rumps.MenuItem("Open log", callback=lambda _: subprocess.run(["open", str(LOG_PATH)])),
                rumps.MenuItem(f"About Meeting Alerts {m.__version__}", callback=in_background(about)),
                None,
                rumps.MenuItem("Quit Meeting Alerts", callback=self.quit),
            ]
            self.refresh(None)
            rumps.Timer(self.refresh, 5).start()

        def refresh(self, _timer) -> None:
            self.login.state = login_item_enabled()
            problem = None
            if watcher.calendar.problem:
                problem = f"Paused: Google sign-in {watcher.calendar.problem}"
            elif watcher.meet.problem:
                problem = f"Google Meet sign-in {watcher.meet.problem} - Meet alerts paused"
            if problem:
                self.status.title, self.title = f"⚠️ {problem}", "◉ !"
            elif watcher.last_ok is None:
                self.status.title, self.title = "Starting…", "◉"
            elif time.time() - watcher.last_ok > max(150, cfg["poll_seconds"] * 5):
                self.status.title, self.title = "Can't reach Google Calendar - offline?", "◉ !"
            else:
                self.status.title, self.title = "Watching your calendar", "◉"
            nm = watcher.next_meeting
            if nm:
                start, title, kind = nm
                title = title if len(title) <= 40 else title[:39] + "…"
                self.next.title = f"Next: {start.astimezone():%H:%M}  {title} ({kind.capitalize()})"
            else:
                self.next.title = "No video meetings in the next 12 hours" if watcher.last_ok else ""

        def meet_sign_in(self, _sender) -> None:
            watcher.meet_sign_in_wanted.set()  # the poll thread frees the browser profile, then opens Chrome

        def toggle_login(self, sender) -> None:
            set_login_item(not login_item_enabled())
            sender.state = login_item_enabled()

        def quit(self, _sender) -> None:
            log.info("Quitting")
            stop.set()
            worker.join(timeout=10)
            rumps.quit_application()

    MenuApp().run()


def about() -> None:
    b = ask(f"Meeting Alerts {m.__version__}\n\nSettings and sign-ins: {m.DATA_DIR}\nLog: {LOG_PATH}",
            "Show settings folder", "OK", default="OK")
    if b == "Show settings folder":
        subprocess.run(["open", str(m.DATA_DIR)])


# ---------------------------------------------------------------- main

def main() -> None:
    setup_logging()
    # Finder-launched apps get a minimal PATH; terminal-notifier (clickable banners) lives in Homebrew.
    os.environ["PATH"] = os.environ.get("PATH", "/usr/bin:/bin") + ":/opt/homebrew/bin:/usr/local/bin"
    log.info("Meeting Alerts %s starting (%s)", m.__version__, sys.executable)

    problem = app_location_problem()
    if problem:
        info(problem, icon="caution")
        return
    lock = single_instance()
    if lock is None:
        info("Meeting Alerts is already running. Look for ◉ in the menu bar.")
        return

    cfg = m.load_config()
    if not first_run(cfg):
        log.info("Setup not finished - quitting")
        return

    stop = threading.Event()
    watcher = m.Watcher(cfg, m.CalendarSignIn(cfg))
    worker = threading.Thread(target=m.run_forever, args=(watcher, cfg, stop), name="poll", daemon=True)
    worker.start()
    run_menu(cfg, watcher, stop, worker)


if __name__ == "__main__":
    main()
