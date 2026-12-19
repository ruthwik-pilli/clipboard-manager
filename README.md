# Persistent Clipboard Manager

A clipboard history tool that **keeps your history after restart or shutdown**.

Many simple clipboard managers keep history only in memory (a Python list, say),
so everything disappears when the program exits. This one writes every copied
item to a SQLite database on disk, so history is still there next boot.

## Features

- Saves text you copy, automatically, in the background
- History persists across restarts (`~/.clipboard_history/history.db`)
- Search, preview, re-copy, pin and delete clips
- Duplicates are merged (re-copying moves the clip to the top)
- Keeps the latest 500 unpinned clips; pinned clips are never removed
- Works on Windows, macOS and Linux

## Setup

```bash
pip install -r requirements.txt
```

Linux only: install a clipboard backend, e.g. `sudo apt install xclip` (or `wl-clipboard` on Wayland).

## Usage

```bash
python clipboard_manager.py watch          # start monitoring (leave running)
python clipboard_manager.py list           # recent clips
python clipboard_manager.py list -n 50
python clipboard_manager.py search "invoice"
python clipboard_manager.py show 12        # print full text of clip 12
python clipboard_manager.py copy 12        # put clip 12 back on the clipboard
python clipboard_manager.py pin 12         # never delete it
python clipboard_manager.py delete 12
python clipboard_manager.py clear          # remove unpinned clips
```

## Start automatically at login

The history is saved on disk, but `watch` must be running to capture new copies.

**Windows**

1. Press `Win + R`, type `shell:startup`, press Enter.
2. Create a file `clipboard.bat` there containing (adjust the path):
   ```
   @echo off
   start /min pythonw "C:\path\to\clipboard_manager.py" watch
   ```

**macOS**: create `~/Library/LaunchAgents/com.clipboard.manager.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.clipboard.manager</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string>
    <string>/path/to/clipboard_manager.py</string>
    <string>watch</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
```

Then run `launchctl load ~/Library/LaunchAgents/com.clipboard.manager.plist`.

**Linux (systemd user service)**: create `~/.config/systemd/user/clipboard.service`:

```ini
[Unit]
Description=Clipboard history manager

[Service]
ExecStart=/usr/bin/python3 /path/to/clipboard_manager.py watch
Restart=always

[Install]
WantedBy=default.target
```

Then: `systemctl --user enable --now clipboard.service`

## Privacy note

Everything you copy is stored in plain text, including passwords copied from a
password manager. Use `clear` regularly, or add exclusion rules (see ideas below).

## Ideas for next days

- Skip clips that look like passwords or tokens
- Encrypt the database
- Small GUI popup with a global hotkey
- Support images and files
- Export history to JSON
