"""Login sekali ke Accurate Online (OAuth 2.0) dan simpan token ke tokens.json.

Cara pakai:  python login.py
Browser akan terbuka -> login & klik Izinkan -> token tersimpan otomatis.
"""
import http.server
import threading
import urllib.parse
import webbrowser

import httpx

from accurate_client import ACCOUNT_URL, basic_auth_header, load_config, save_tokens

cfg = load_config()
redirect = urllib.parse.urlparse(cfg["redirect_uri"])
result = {}


class CallbackHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" in query:
            result["code"] = query["code"][0]
            body = "Login berhasil. Silakan tutup tab ini dan kembali ke terminal."
        else:
            result["error"] = query.get("error", ["tidak ada kode"])[0]
            body = f"Login gagal: {result['error']}"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, *args):
        pass


def main():
    server = http.server.HTTPServer((redirect.hostname, redirect.port or 80), CallbackHandler)
    auth_url = f"{ACCOUNT_URL}/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": cfg["redirect_uri"],
        "scope": cfg["scope"],
    })
    print("Membuka browser untuk login Accurate...")
    print("Kalau browser tidak terbuka, salin link ini:\n" + auth_url)
    webbrowser.open(auth_url)
    server.serve_forever()

    if "code" not in result:
        raise SystemExit(f"Login gagal: {result.get('error')}")

    r = httpx.post(
        f"{ACCOUNT_URL}/oauth/token",
        headers={"Authorization": basic_auth_header(cfg)},
        data={"grant_type": "authorization_code", "code": result["code"], "redirect_uri": cfg["redirect_uri"]},
        timeout=30,
    )
    r.raise_for_status()
    save_tokens(r.json())
    print("Token tersimpan di tokens.json. Berlaku 15 hari dan akan diperbarui otomatis.")


if __name__ == "__main__":
    main()
