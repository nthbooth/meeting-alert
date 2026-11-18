# Building and sharing the app

How to turn this folder into **Meeting Alerts.app** and a `.dmg` for colleagues. Colleagues follow
[APP.md](APP.md) and never need the command line.

## Build

You need the source install's `.venv` (`./install.sh --no-start`) and `client_secret.json` in this
folder ([INSTALL.md step 3](INSTALL.md#3-create-a-google-oauth-client)). Then:

```sh
./build.sh
```

Output, in `dist/`:

| File | What |
| --- | --- |
| `Meeting Alerts.app` | The app |
| `Meeting-Alerts-<version>.dmg` | Disk image with the app and an Applications shortcut; this is what you share |

The version comes from `__version__` in `meeting_join_alert.py`. Bump it for each release.

What's inside: PyInstaller bundles Python, the packages in `requirements.txt` and
`requirements-app.txt` (rumps for the menu bar), Playwright's driver, and `client_secret.json`. The
recipe is `MeetingAlerts.spec`. The app is about 150 MB, and the disk image about 70 MB.

## Sharing it

- **Only inside the company.** The app contains `client_secret.json`. That's fine for an *Internal*
  OAuth app (only intros.at accounts can sign in with it), but don't publish the `.dmg` publicly or
  attach it to a public GitHub release. Share it through Google Drive, Slack, or similar.
- **It's unsigned.** On first open, macOS blocks it until the person clicks **Open Anyway** in
  System Settings → Privacy & Security ([APP.md](APP.md#apple-could-not-verify-meeting-alerts)). To
  remove that step, sign and notarize the app with an Apple Developer ID (see below).
- **Apple silicon only.** It's built with this Mac's Python (arm64). Intel Macs would need a build
  from a universal2 Python.

## Before the first rollout

- The Google Cloud project's consent screen should be **Internal** (it is: `notifier-513620`).
- Ask your Workspace admin to mark the OAuth client **Trusted** (Admin console → Security → API
  controls → App access control), so admin policy doesn't block colleagues at sign-in.
- Don't put Zoom credentials in anyone else's setup: the `zoom` block is admin-level access to the
  whole Zoom account. The app doesn't ask for it, so colleagues get the Zoom start reminder only.

## Signing and notarizing (later)

Once you have a Developer ID Application certificate (Apple Developer Program), add to `build.sh`
after the PyInstaller step:

```sh
codesign --deep --force --options runtime --timestamp \
  --sign "Developer ID Application: <Company> (<TEAMID>)" "dist/Meeting Alerts.app"
# build the .dmg as now, then:
xcrun notarytool submit "$DMG" --keychain-profile <profile> --wait
xcrun stapler staple "$DMG"
```

Nothing else in the app needs to change.

## Testing a build without touching your own setup

The app reads two environment variables, so you can run a build against a scratch folder:

```sh
MJA_DATA_DIR=/tmp/mja-test MJA_LOGIN_PLIST=/tmp/mja-test/login.plist \
  "dist/Meeting Alerts.app/Contents/MacOS/Meeting Alerts"
```

With an empty folder, that walks through first-run setup exactly as a colleague would see it.
