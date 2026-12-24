"""Lets the agent upload to one of your YouTube channels. Run once per channel on your own computer:

    python3 tools/get_youtube_token.py orbit_bn      (or orbit_en, terra_en, terra_bn)

It finds the client_secret_....json you downloaded from Google Cloud (in Downloads), opens the
browser for you to pick the channel and allow access, checks that it is the right channel, and saves
the permission straight into GitHub Secrets. Nothing secret is shown or written to a file.
Needs only Python and the GitHub command line tool (gh), signed in.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.config import CHANNELS  # noqa: E402

REPO = "zahidhasanprivate-ai/space-shorts-agent"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly "\
         "https://www.googleapis.com/auth/yt-analytics.readonly"


def client_file() -> Path:
    if len(sys.argv) > 2:
        return Path(sys.argv[2]).expanduser()
    found = sorted((Path.home() / "Downloads").glob("client_secret*.json"), key=os.path.getmtime)
    if not found:
        sys.exit("Downloads ফোল্ডারে client_secret_....json ফাইলটা পেলাম না। Google Cloud থেকে আগে ডাউনলোড করুন।")
    return found[-1]


def save_secret(name: str, value: str) -> None:
    done = subprocess.run(["gh", "secret", "set", name, "-R", REPO], input=value, text=True, capture_output=True)
    if done.returncode:
        sys.exit(f"GitHub-এ {name} রাখা গেল না: {done.stderr.strip()[:300]}")
    print(f"  GitHub-এ রাখা হলো: {name}")


def get_code(client_id: str) -> tuple:
    """Open Google's permission page and wait for its answer: (code, redirect address, verifier)."""
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    answer = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            ok = secrets.compare_digest(q.get("state", ""), state)
            if ok:
                answer.update(q)
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if ok:
                self.wfile.write("<h2>হয়ে গেছে। এই ট্যাব বন্ধ করে Terminal-এ ফিরে যান।</h2>".encode())

        def log_message(self, *args):  # the address holds the code: never print it
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print("ব্রাউজার খুলছে। না খুললে এই ঠিকানাটা ব্রাউজারে দিন:\n" + url + "\n", flush=True)
    webbrowser.open(url)
    while not answer:
        server.handle_request()
    server.server_close()
    if "code" not in answer:
        sys.exit(f"অনুমতি দেওয়া হয়নি ({answer.get('error', '?')})। আবার চালান।")
    return answer["code"], redirect, verifier


def fetch(url: str, data=None, token: str = "") -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                 headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if "accessNotConfigured" in body or "has not been used in project" in body:
            sys.exit("Google Cloud project-এ 'YouTube Data API v3' চালু (Enable) করা নেই। চালু করে কয়েক মিনিট পর আবার চালান।")
        sys.exit(f"Google উত্তর দিল {e.code}: {body[:300]}")


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in CHANNELS:
        sys.exit(__doc__)
    channel = sys.argv[1]
    want = CHANNELS[channel]
    client = json.loads(client_file().read_text())
    if "installed" not in client:
        sys.exit("এই ফাইলটা 'Desktop app' ধরনের না। Google Cloud-এ Application type: Desktop app দিয়ে নতুন করে বানান।")
    client = client["installed"]
    print(f"\nচ্যানেল বাছার পেজে এটা বাছুন:  {want['name']}\n")
    code, redirect, verifier = get_code(client["client_id"])
    tokens = fetch("https://oauth2.googleapis.com/token", {
        "client_id": client["client_id"], "client_secret": client["client_secret"], "code": code,
        "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect})
    missing = [s for s in SCOPES.split() if s not in tokens.get("scope", "").split()]
    if missing or not tokens.get("refresh_token"):
        sys.exit("সব অনুমতি পাওয়া যায়নি। আবার চালান, আর অনুমতির পেজে সবগুলো ঘরে টিক দিন।")
    mine = fetch("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                 token=tokens["access_token"]).get("items") or []
    if [c["id"] for c in mine] != [want["youtube"]]:
        got = ", ".join(c["snippet"]["title"] for c in mine) or "কোনো চ্যানেল না"
        sys.exit(f"ভুল চ্যানেল বাছা হয়েছে: {got}। কিছু রাখা হয়নি। আবার চালিয়ে '{want['name']}' বাছুন।")
    save_secret("YT_CLIENT_ID", client["client_id"])
    save_secret("YT_CLIENT_SECRET", client["client_secret"])
    save_secret(f"YT_REFRESH_TOKEN_{channel.upper()}", tokens["refresh_token"])
    print(f"\n✅ {want['name']} চ্যানেলের অনুমতি রাখা হয়েছে।")


if __name__ == "__main__":
    main()
