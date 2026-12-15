# Bravia-Web-Remote (Sony Bravia)

A lightweight, zero-dependency Python + web dashboard that turns your phone or PC browser into a touchscreen control hub for **Sony Bravia Android TVs** over your home Wi-Fi.

Instead of mimicking a traditional plastic remote, it pulls your TV's actual installed apps (with icons), lets you pin favorites and reorder them, switches HDMI inputs in one tap, and pairs a circular D-Pad with optional ADB keyboard & background-app cleanup.

---

## Features

- **One-Tap App Launcher:** Fetches installed apps and icons directly from the TV.
- **Favorites, Recents & Custom Order:** Star favorite apps, auto-track recently launched apps, and reorder the grid (saved locally in `prefs.json`).
- **Circular D-Pad & Media Controls:** Tactile directional ring, `OK`, `Back`, `Home`, `Menu`, `Options`, and playback controls.
- **Inputs & Audio Dock:** One-tap HDMI/input switching, live volume slider, mute toggle, power on/off, and OLED **Picture Off** toggle.
- **Session-Key Lock:** Prompts for your TV's Pre-Shared Key once per browser session instead of storing it on disk.
- **ADB Extras (Optional):** Type text from your phone/PC into TV search fields (`Send`, `Clear`, `Backspace`, `Enter`) and free background RAM (`am kill-all`) from the top-right `⚡` button.
- **Zero Python Dependencies:** Uses only Python 3's standard library (`http.server`, `urllib`, `json`).

---

## 1. TV Setup (Sony Bravia)

1. **Enable IP Control:**
   - On your TV, go to **Settings → Network & Internet → Home network setup → IP control**.
   - Set **Authentication** to **Normal and Pre-Shared Key** (or **Pre-Shared Key**).
   - Set a **Pre-Shared Key** (any passcode you choose).
   - *(Optional)* Enable **Remote start** / **Wake-on-LAN** so you can power the TV on from standby.
2. **Find your TV's local IP:**
   - Go to **Settings → Network & Internet → Network status** (e.g., `192.168.1.100`).
3. **(Optional, for Keyboard & Background Cleanup) Enable ADB:**
   - Enable **Developer Options** on Android TV (tap **Build** 7 times under *Settings → Device Preferences → About*).
   - Turn on **USB / Network Debugging** (`ADB debugging`).
   - The first time your PC or phone connects via ADB, approve the **"Allow debugging?"** prompt on the TV screen.

---

## 2. Configuration

Copy `config.example.json` to `config.json` and update `tv_ip` to match your TV:

```json
{
  "tv_ip": "192.168.1.100",
  "adb_port": 5555,
  "port": 3000
}
```

*(You can also override these with environment variables: `TV_IP`, `ADB_PORT`, `PORT`.)*

---

## 3. Running on PC (Windows / macOS / Linux)

1. Make sure **Python 3** is installed.
2. *(Optional, for ADB features)* Install **Android Platform Tools** (`adb`):
   - **Windows:** `winget install Google.PlatformTools`
   - **macOS:** `brew install android-platform-tools`
   - **Linux:** `sudo apt install adb`
3. Start the server:
   ```bash
   python server.py
   ```
4. Open **`http://localhost:3000`** in your browser and enter your TV's Pre-Shared Key.
5. *(Optional)* To access from your phone while the PC runs the server, open `http://<YOUR_PC_LAN_IP>:3000` on the same Wi-Fi (allow Python through your firewall on Private networks if prompted).

---

## 4. Running Directly on Android Phone (No PC Needed)

You can host and use the remote entirely on your Android phone using **Termux**:

1. Install **Termux** from **F-Droid** or **GitHub Releases** *(avoid the outdated Google Play version)*.
2. Install Python (and optionally `android-tools` if available for your device):
   ```bash
   pkg update && pkg upgrade -y
   pkg install python -y
   # Optional for ADB keyboard & cleanup:
   pkg install android-tools -y
   ```
3. Copy the `Bravia-Tv-Remote` folder (including your `config.json`) to your phone's `Downloads` folder, then move it into Termux:
   ```bash
   termux-setup-storage
   cp -r ~/storage/downloads/Bravia-Tv-Remote ~/Bravia-Tv-Remote
   cd ~/Bravia-Tv-Remote
   ```
4. Start the server:
   ```bash
   python server.py
   ```
5. Open **`http://localhost:3000`** in **Chrome**(Browser), enter your TV key, and tap **Add to Home screen** for an app-like experience.

---

## Project Structure

```text
Bravia-Tv-Remote/
├── server.py              # Local HTTP proxy (Sony Bravia REST/IRCC + ADB)
├── config.example.json    # Sample configuration (copy to config.json)
├── README.md
└── static/
    ├── index.html         # Mini TV UI layout & session lock modal
    ├── styles.css         # Mobile-first dark theme & circular D-Pad
    └── app.js             # Frontend state, app sorting, and API calls
```

## Disclaimer

This is an independent, unofficial open-source project and is **not** affiliated with, endorsed, sponsored, or supported by Sony Corporation or any of its subsidiaries. "Sony" and "Bravia" are registered trademarks of Sony Group Corporation. 

This software interacts with local network APIs and Android Debug Bridge (ADB) on your personal hardware. Use it at your own risk—the author is not responsible for any unintended changes to your TV's settings, installed apps, or network configuration.
