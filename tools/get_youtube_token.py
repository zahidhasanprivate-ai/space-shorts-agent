"""Run once on your own computer to let the agent upload to your YouTube channel.

    python3 tools/get_youtube_token.py path/to/client_secret.json

A browser opens; sign in with the Google account that owns the channel and allow access.
It then prints the three values to save as GitHub Secrets. Never share or commit them.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

if len(sys.argv) != 2:
    sys.exit(__doc__)

with open(sys.argv[1]) as f:
    info = json.load(f)
client = info.get("installed") or info.get("web")

flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

print("\nএই তিনটা GitHub Secret হিসেবে যোগ করুন:\n")
print("YT_CLIENT_ID     =", client["client_id"])
print("YT_CLIENT_SECRET =", client["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
