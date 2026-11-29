"""ONE-TIME helper: run on your own computer to get YT_REFRESH_TOKEN.
   python auth_youtube.py <CLIENT_ID> <CLIENT_SECRET>"""
import sys, webbrowser, urllib.parse, http.server, requests

cid, secret = sys.argv[1], sys.argv[2]
port = 8765
redirect = f"http://localhost:{port}"
scope = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(dict(
    client_id=cid, redirect_uri=redirect, response_type="code", scope=scope,
    access_type="offline", prompt="consent"))
code = {}

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code["v"] = q.get("code", [""])[0]
        self.send_response(200); self.end_headers()
        self.wfile.write(b"Done. You can close this tab.")
    def log_message(self, *a): pass

print("Opening browser... if it does not open, visit:\n", url)
webbrowser.open(url)
srv = http.server.HTTPServer(("localhost", port), H)
srv.handle_request()
r = requests.post("https://oauth2.googleapis.com/token", data=dict(
    code=code["v"], client_id=cid, client_secret=secret, redirect_uri=redirect,
    grant_type="authorization_code"))
print("\nYT_REFRESH_TOKEN =", r.json().get("refresh_token") or r.json())
