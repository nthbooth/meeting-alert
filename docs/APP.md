# Meeting Alerts for Mac

Meeting Alerts sits in your menu bar and tells you when someone is waiting in your meeting before
you've joined. It also reminds you just before Zoom and Teams calls. You can get the alerts on your
phone too.

You need a Mac with macOS 13 or later on Apple silicon (M1 or newer), your work Google account, and
Google Chrome (for Google Meet alerts).

## Install

1. Open **Meeting-Alerts-x.y.z.dmg** (you'll get it from a colleague, it isn't public).
2. Drag **Meeting Alerts** onto the **Applications** folder in that window.
3. Open **Applications** and double-click **Meeting Alerts**.

### "Apple could not verify Meeting Alerts…"

The first time, macOS says it can't check the app, because it's an internal tool that isn't
registered with Apple. To allow it, once:

1. Click **Done** in that message.
2. Open **System Settings → Privacy & Security** and scroll down to *Security*.
3. Next to *"Meeting Alerts" was blocked…*, click **Open Anyway**, and confirm with your password or
   Touch ID.
4. Click **Open Anyway** again in the message that follows.

From then on it opens normally.

## Setup (about two minutes)

The app asks a few questions in pop-up windows:

1. **Connect your Google Calendar.** A browser tab opens. Choose your work account and allow access.
   Meeting Alerts can only *read* your calendar.
2. **Your name as it appears in meetings.** It's filled in from your Mac account. Change it if Meet or
   Zoom shows you differently, and separate several spellings with commas.
3. **Google Meet.** A separate Chrome window opens. Sign in with your work account there, then quit
   *that* Chrome window with **⌘Q**. Meeting Alerts uses it to look at the meeting's waiting screen. It
   never joins a call.
4. **Phone alerts (optional).** Choose **ntfy** to install the free ntfy app on your phone and
   subscribe to the topic shown (it's also copied to your clipboard). A test is sent to check it
   works. Choose **No thanks** to skip.

You then see a sample alert, and **◉** appears in your menu bar. Meeting Alerts starts by itself
when you log in.

If you stop part-way, open the app again and it carries on where you left off.

## The menu bar icon

Click **◉** for:

| Item | What it does |
| --- | --- |
| *Watching your calendar* | Status. If something needs you, it says so here and the icon shows **◉ !** |
| *Next: 09:15 Standup (Meet)* | Your next video meeting in the coming 12 hours |
| Phone alerts… | Turn phone alerts on or off, or switch app |
| Your name in meetings… | Change the name(s) Meeting Alerts treats as you |
| Send a test alert | Shows what an alert looks like |
| Sign in to Google again… | Reconnect your calendar |
| Sign in to Google Meet again… | Re-open the Chrome sign-in window for Meet |
| Start at login | On by default |
| Open log | For troubleshooting |
| Quit Meeting Alerts | Stops it until you open it again or next log in |

## When a sign-in expires

Google sign-ins expire from time to time. When that happens you get a pop-up, *"Meeting alerts
paused: … sign-in has expired"*, with a **Sign in** button (and a phone alert if you set those up).
Click it, sign in, and alerts carry on. If you click **Later**, it asks again every two hours.

## Updating

Quit Meeting Alerts from its menu, drag the new version into Applications (replace the old one), and
open it. Your settings and sign-ins are kept.

## Uninstalling

1. Quit Meeting Alerts from its menu.
2. Drag **Meeting Alerts** from Applications to the Bin.
3. To remove your settings and sign-ins too, delete these folders (Finder → Go → Go to Folder…):
   - `~/Library/Application Support/Meeting Alerts`
   - `~/Library/Logs/Meeting Alerts`
   - the file `~/Library/LaunchAgents/at.intros.meeting-alerts.plist`

## Privacy

- Your settings, sign-ins and alert history stay on your Mac, in
  `~/Library/Application Support/Meeting Alerts`.
- Meeting Alerts talks to Google (your calendar and Meet waiting screens), and, if you turned phone
  alerts on, sends each alert's text (meeting title, attendee names, link) to ntfy or your Gotify
  server.

Problems? See [TROUBLESHOOTING.md](TROUBLESHOOTING.md#the-app).
