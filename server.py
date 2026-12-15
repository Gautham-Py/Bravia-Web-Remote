"""Zero-dependency proxy server for Sony Bravia IP Control & ADB."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
CONFIG_PATH = BASE_DIR / "config.json"
PREFS_PATH = BASE_DIR / "prefs.json"

ALLOWED_ADB_KEYCODES = {
    "DEL": "67",
    "ENTER": "66",
    "CLEAR": "28",
}


def load_config():
    """Load TV IP, ADB port, and server port from config.json with env overrides."""
    config = {"tv_ip": "111.111.1.111", "adb_port": 5555, "port": 3000}
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            config.update(json.load(f))
    config["tv_ip"] = os.environ.get("TV_IP", config["tv_ip"])
    config["adb_port"] = int(os.environ.get("ADB_PORT", config["adb_port"]))
    config["port"] = int(os.environ.get("PORT", config["port"]))
    return config


CONFIG = load_config()
ICON_CACHE = {}
IRCC_CODES = {}
VERIFIED_KEYS = set()


def load_prefs():
    """Load favorites, recent apps, and custom order from prefs.json."""
    default_prefs = {"favorites": [], "recent": [], "order": []}
    if not PREFS_PATH.exists():
        return default_prefs
    try:
        with PREFS_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "favorites": list(data.get("favorites", [])),
            "recent": list(data.get("recent", [])),
            "order": list(data.get("order", [])),
        }
    except Exception:
        return default_prefs


def save_prefs(prefs):
    """Persist app preferences to prefs.json."""
    with PREFS_PATH.open("w", encoding="utf-8") as f:
        json.dump(prefs, f, indent=2)


def record_recent_app(uri):
    """Prepend a launched app URI to recent apps (max 6)."""
    prefs = load_prefs()
    recent = [u for u in prefs["recent"] if u != uri]
    recent.insert(0, uri)
    prefs["recent"] = recent[:6]
    save_prefs(prefs)
    return prefs


class AuthError(Exception):
    """Raised when the TV rejects or lacks a valid session key."""


def sony_rpc(service, method, psk, params=None, version="1.0"):
    """Send a JSON-RPC request to the Sony Bravia API using the caller's PSK."""
    if not psk:
        raise AuthError("TV key required")
    url = f"http://{CONFIG['tv_ip']}/sony/{service}"
    payload = {
        "method": method,
        "id": 1,
        "params": params if params is not None else [],
        "version": version,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Auth-PSK": psk,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            VERIFIED_KEYS.discard(psk)
            raise AuthError("Invalid TV key") from exc
        raise
    if "error" in data:
        raise RuntimeError(f"Bravia API error: {data['error']}")
    VERIFIED_KEYS.add(psk)
    return data.get("result", [])


def verify_key(psk):
    """Ensure the session key is accepted by the TV before running actions."""
    if not psk:
        raise AuthError("TV key required")
    if psk in VERIFIED_KEYS:
        return
    sony_rpc("system", "getRemoteControllerInfo", psk)


def get_ircc_codes(psk):
    """Fetch and cache the IRCC command name -> code mapping from the TV."""
    if IRCC_CODES:
        return IRCC_CODES
    result = sony_rpc("system", "getRemoteControllerInfo", psk)
    if len(result) > 1 and isinstance(result[1], list):
        for item in result[1]:
            IRCC_CODES[item["name"]] = item["value"]
    return IRCC_CODES


def send_ircc(command_name, psk):
    """Send a SOAP IRCC remote command to the TV."""
    codes = get_ircc_codes(psk)
    code = codes.get(command_name)
    if not code:
        raise ValueError(f"Unknown IRCC command: {command_name}")

    soap_body = (
        '<?xml version="1.0"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        "<s:Body>"
        '<u:X_SendIRCC xmlns:u="urn:schemas-sony-com:service:IRCC:1">'
        f"<IRCCCode>{code}</IRCCCode>"
        "</u:X_SendIRCC>"
        "</s:Body>"
        "</s:Envelope>"
    ).encode("utf-8")

    req = urllib.request.Request(
        f"http://{CONFIG['tv_ip']}/sony/ircc",
        data=soap_body,
        headers={
            "Content-Type": "text/xml; charset=UTF-8",
            "SOAPACTION": '"urn:schemas-sony-com:service:IRCC:1#X_SendIRCC"',
            "X-Auth-PSK": psk,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            VERIFIED_KEYS.discard(psk)
            raise AuthError("Invalid TV key") from exc
        raise


def find_adb():
    """Locate the adb executable on PATH or common Windows install paths."""
    found = shutil.which("adb")
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local_app) / "Microsoft" / "WinGet" / "Links" / "adb.exe",
        Path(local_app) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
        Path("C:/platform-tools/adb.exe"),
    ]
    winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if winget_pkgs.is_dir():
        candidates.extend(winget_pkgs.glob("Google.PlatformTools*/platform-tools/adb.exe"))
    for path in candidates:
        if path.is_file():
            return str(path)
    raise RuntimeError("adb not found. Install Android Platform Tools.")


def adb_shell(args):
    """Connect to the TV over ADB and execute a shell command."""
    adb = find_adb()
    target = f"{CONFIG['tv_ip']}:{CONFIG['adb_port']}"
    subprocess.run(
        [adb, "connect", target],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    res = subprocess.run(
        [adb, "-s", target, "shell", *args],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    if res.returncode != 0:
        msg = (res.stderr or res.stdout or "ADB command failed").strip()
        raise RuntimeError(msg)
    return (res.stdout or "").strip()


def escape_adb_text(text):
    """Escape text for `adb shell input text`."""
    escaped = []
    for ch in text:
        if ch == " ":
            escaped.append("%s")
        elif ch in ('"', "'", "\\", "&", "|", ";", "<", ">", "(", ")", "$", "`", "*", "?", "~"):
            escaped.append("\\" + ch)
        else:
            escaped.append(ch)
    return "".join(escaped)


class BraviaHandler(BaseHTTPRequestHandler):
    """HTTP handler serving the Mini TV UI and proxying Bravia + ADB calls."""

    def log_message(self, format, *args):
        print(f"[{self.address_string()}] {format % args}")

    def get_session_key(self):
        return self.headers.get("X-TV-Key", "").strip() or os.environ.get("TV_PSK", "").strip()

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def serve_static(self, rel_path):
        target = (STATIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self.send_error(404, "Not found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/":
            self.serve_static("index.html")
            return
        if path.startswith("/static/"):
            self.serve_static(path[len("/static/"):])
            return

        psk = self.get_session_key()
        try:
            if path == "/api/state":
                self.handle_get_state(psk)
            elif path == "/api/apps":
                self.handle_get_apps(psk)
            elif path == "/api/inputs":
                self.handle_get_inputs(psk)
            elif path == "/api/prefs":
                verify_key(psk)
                self.send_json(load_prefs())
            elif path == "/api/icon":
                qs = urllib.parse.parse_qs(parsed.query)
                self.handle_get_icon(qs.get("url", [""])[0], psk)
            else:
                self.send_json({"error": "Not found"}, status=404)
        except AuthError as exc:
            self.send_json({"error": str(exc)}, status=401)
        except Exception as exc:
            self.send_json({"error": str(exc)}, status=502)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        psk = self.get_session_key()
        try:
            body = self.read_json_body()
            if path == "/api/app/launch":
                uri = body["uri"]
                sony_rpc("appControl", "setActiveApp", psk, [{"uri": uri}])
                prefs = record_recent_app(uri)
                self.send_json({"ok": True, "recent": prefs["recent"]})
                return
            if path == "/api/input/switch":
                sony_rpc("avContent", "setPlayContent", psk, [{"uri": body["uri"]}])
            elif path == "/api/audio/volume":
                vol = str(int(body["volume"]))
                sony_rpc("audio", "setAudioVolume", psk, [{"target": "speaker", "volume": vol}])
            elif path == "/api/audio/mute":
                sony_rpc("audio", "setAudioMute", psk, [{"status": bool(body["mute"])}])
            elif path == "/api/power":
                sony_rpc("system", "setPowerStatus", psk, [{"status": bool(body["status"])}])
            elif path == "/api/ircc":
                send_ircc(body["command"], psk)
            elif path == "/api/prefs":
                verify_key(psk)
                prefs = load_prefs()
                for field in ("favorites", "recent", "order"):
                    if field in body and isinstance(body[field], list):
                        prefs[field] = body[field]
                save_prefs(prefs)
                self.send_json({"ok": True, "prefs": prefs})
                return
            elif path == "/api/adb/text":
                verify_key(psk)
                text = body.get("text", "")
                if text:
                    adb_shell(["input", "text", escape_adb_text(text)])
            elif path == "/api/adb/key":
                verify_key(psk)
                name = body.get("key", "")
                code = ALLOWED_ADB_KEYCODES.get(name)
                if not code:
                    self.send_json({"error": "Unsupported key"}, status=400)
                    return
                adb_shell(["input", "keyevent", code])
            elif path == "/api/adb/cleanup":
                verify_key(psk)
                adb_shell(["am", "kill-all"])
            else:
                self.send_json({"error": "Not found"}, status=404)
                return
            self.send_json({"ok": True})
        except AuthError as exc:
            self.send_json({"error": str(exc)}, status=401)
        except Exception as exc:
            self.send_json({"error": str(exc)}, status=502)

    def handle_get_state(self, psk):
        verify_key(psk)
        power_res = sony_rpc("system", "getPowerStatus", psk)
        power = power_res[0].get("status", "unknown") if power_res else "unknown"

        volume = None
        playing = None
        if power == "active":
            try:
                vol_res = sony_rpc("audio", "getVolumeInformation", psk)
                if vol_res and isinstance(vol_res[0], list):
                    volume = next(
                        (v for v in vol_res[0] if v.get("target") == "speaker"),
                        vol_res[0][0],
                    )
            except Exception:
                pass
            try:
                play_res = sony_rpc("avContent", "getPlayingContentInfo", psk)
                if play_res:
                    playing = play_res[0]
            except Exception:
                playing = None

        self.send_json({
            "power": power,
            "volume": volume,
            "playing": playing,
            "tv_ip": CONFIG["tv_ip"],
        })

    def handle_get_apps(self, psk):
        apps_res = sony_rpc("appControl", "getApplicationList", psk)
        apps = apps_res[0] if apps_res else []
        formatted = []
        for app in apps:
            icon_url = app.get("icon", "")
            proxied_icon = f"/api/icon?url={urllib.parse.quote(icon_url, safe='')}" if icon_url else ""
            formatted.append({
                "title": app.get("title", "App"),
                "uri": app.get("uri", ""),
                "icon": proxied_icon,
            })
        self.send_json({"apps": formatted})

    def handle_get_inputs(self, psk):
        inputs_res = sony_rpc("avContent", "getCurrentExternalInputsStatus", psk)
        inputs = inputs_res[0] if inputs_res else []
        self.send_json({"inputs": inputs})

    def handle_get_icon(self, icon_url, psk):
        expected_prefix = f"http://{CONFIG['tv_ip']}/DIAL/icon/"
        if not icon_url.startswith(expected_prefix):
            self.send_error(400, "Invalid icon URL")
            return

        if icon_url not in ICON_CACHE:
            headers = {"X-Auth-PSK": psk} if psk else {}
            req = urllib.request.Request(icon_url, headers=headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                ICON_CACHE[icon_url] = (
                    resp.read(),
                    resp.headers.get("Content-Type", "image/png"),
                )

        data, content_type = ICON_CACHE[icon_url]
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)


def main():
    port = CONFIG["port"]
    server = ThreadingHTTPServer(("0.0.0.0", port), BraviaHandler)
    print(f"Mini TV Remote running at http://localhost:{port}")
    print(f"Target Sony Bravia: http://{CONFIG['tv_ip']}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
