"""Native macOS dialogs (via osascript), usable from any thread and before the menu bar app starts."""
from __future__ import annotations

import subprocess

TITLE = "Meeting Alerts"


def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dialog(text: str, buttons: tuple[str, ...] = ("OK",), default: str | None = None, cancel: str | None = None,
           answer: str | None = None, hidden: bool = False, icon: str = "note",
           timeout: int | None = None) -> tuple[str, str] | None:
    """Show a dialog and wait. Returns (button clicked, text typed) or None if it was cancelled.
    `answer` adds a text field with that default text. `icon` is note, caution or stop."""
    cmd = f"display dialog (item 1 of argv) with title {_q(TITLE)} buttons {{{', '.join(map(_q, buttons))}}}"
    if default:
        cmd += f" default button {_q(default)}"
    if cancel:
        cmd += f" cancel button {_q(cancel)}"
    if answer is not None:
        cmd += " default answer (item 2 of argv)" + (" with hidden answer" if hidden else "")
    cmd += f" with icon {icon}"
    if timeout:
        cmd += f" giving up after {timeout}"
    script = ["on run argv", "activate", f"set r to {cmd}", 'set t to ""',
              "try", "set t to text returned of r", "end try",
              "return (button returned of r) & linefeed & t", "end run"]
    args = [a for line in script for a in ("-e", line)]
    r = subprocess.run(["osascript", *args, text, answer or ""], capture_output=True, text=True)
    if r.returncode != 0:  # the cancel button (error -128) or the dialog couldn't be shown
        return None
    button, _, typed = r.stdout.rstrip("\n").partition("\n")
    return button, typed


def ask(text: str, *buttons: str, default: str | None = None, cancel: str | None = None,
        icon: str = "note") -> str | None:
    """Buttons only. Returns the button clicked, or None if cancelled."""
    r = dialog(text, buttons, default=default or buttons[-1], cancel=cancel, icon=icon)
    return r[0] if r else None


def info(text: str, icon: str = "note") -> None:
    dialog(text, ("OK",), default="OK", icon=icon)


def copy_to_clipboard(text: str) -> None:
    subprocess.run(["pbcopy"], input=text, text=True, check=False)
