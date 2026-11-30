"""Klien kecil untuk API Accurate Online (OAuth 2.0, hanya baca).

Alur:
  1. login.py menyimpan access_token + refresh_token ke tokens.json
  2. Klien ini membuka database (open-db.do) -> dapat host + session
  3. Setiap request: Authorization: Bearer <token> + X-Session-ID: <session>
"""
import base64
import json
import time
from pathlib import Path

import httpx

FOLDER = Path(__file__).parent
CONFIG_FILE = FOLDER / "config.json"
TOKEN_FILE = FOLDER / "tokens.json"
SESSION_FILE = FOLDER / "session.json"

ACCOUNT_URL = "https://account.accurate.id"


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise RuntimeError("config.json belum ada. Salin config.example.json menjadi config.json lalu isi.")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def basic_auth_header(cfg: dict) -> str:
    raw = f"{cfg['client_id']}:{cfg['client_secret']}".encode()
    return "Basic " + base64.b64encode(raw).decode()


def save_tokens(data: dict) -> None:
    data["saved_at"] = int(time.time())
    TOKEN_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


class AccurateClient:
    def __init__(self) -> None:
        self.cfg = load_config()
        if not TOKEN_FILE.exists():
            raise RuntimeError("tokens.json belum ada. Jalankan dulu: python login.py")
        self.tokens = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        self.host = None
        self.session = None
        if SESSION_FILE.exists():  # pakai ulang sesi lama (hemat 2 request saat start)
            try:
                s = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
                self.host, self.session = s["host"], s["session"]
            except Exception:  # noqa: BLE001
                pass
        self.http = httpx.Client(timeout=30, follow_redirects=True)  # host bisa redirect (308)

    # ---------- token ----------
    def _token_expiring(self) -> bool:
        expires_in = int(self.tokens.get("expires_in", 0))
        saved_at = int(self.tokens.get("saved_at", 0))
        # perbarui 1 hari sebelum kedaluwarsa (saran dokumentasi Accurate)
        return time.time() > saved_at + expires_in - 86400

    def refresh_token(self) -> None:
        r = self.http.post(
            f"{ACCOUNT_URL}/oauth/token",
            headers={"Authorization": basic_auth_header(self.cfg)},
            data={"grant_type": "refresh_token", "refresh_token": self.tokens["refresh_token"]},
        )
        r.raise_for_status()
        self.tokens = r.json()
        save_tokens(self.tokens)

    def _auth(self) -> dict:
        if self._token_expiring():
            self.refresh_token()
        return {"Authorization": f"Bearer {self.tokens['access_token']}"}

    # ---------- database ----------
    def list_databases(self) -> list:
        r = self.http.get(f"{ACCOUNT_URL}/api/db-list.do", headers=self._auth())
        r.raise_for_status()
        return r.json().get("d", [])

    def open_database(self) -> None:
        dbs = self.list_databases()
        if not dbs:
            raise RuntimeError("Token ini tidak punya akses ke data usaha mana pun.")
        wanted = (self.cfg.get("db_name") or "").lower()
        db = next((d for d in dbs if wanted and wanted in str(d.get("alias", "")).lower()), dbs[0])
        r = self.http.get(f"{ACCOUNT_URL}/api/open-db.do", headers=self._auth(), params={"id": db["id"]})
        r.raise_for_status()
        data = r.json()
        self.host = data["host"]
        self.session = data["session"]
        SESSION_FILE.write_text(json.dumps({"host": self.host, "session": self.session}), encoding="utf-8")

    # ---------- request umum (GET saja = hanya baca) ----------
    def get(self, path: str, params: dict | None = None) -> dict:
        if not self.session:
            self.open_database()
        for attempt in range(2):
            headers = {**self._auth(), "X-Session-ID": self.session}
            r = self.http.get(f"{self.host}/accurate/api/{path}", headers=headers, params=params or {})
            if r.status_code == 401 and attempt == 0:
                # token/sesi kedaluwarsa: perbarui lalu coba sekali lagi
                self.refresh_token()
                self.open_database()
                continue
            if attempt == 0 and (r.status_code == 403 or self._session_invalid(r)):
                self.open_database()  # sesi database kedaluwarsa: buka ulang sekali
                continue
            r.raise_for_status()
            data = r.json()
            if data.get("s") is False:
                raise RuntimeError(f"Accurate menolak request: {data.get('d')}")
            return data
        raise RuntimeError("Gagal memanggil API setelah memperbarui token.")

    @staticmethod
    def _session_invalid(r) -> bool:
        try:
            data = r.json()
        except ValueError:
            return False
        return data.get("s") is False and "session" in str(data.get("d", "")).lower()

    def list_all(self, resource: str, fields: str, max_pages: int = 10, extra: dict | None = None) -> list:
        """Ambil semua baris dari {resource}/list.do (dengan paging)."""
        rows, page = [], 1
        while page <= max_pages:
            data = self.get(f"{resource}/list.do", {"fields": fields, "sp.page": page, "sp.pageSize": 100, **(extra or {})})
            rows.extend(data.get("d", []))
            sp = data.get("sp") or {}
            if page >= int(sp.get("pageCount", 1)):
                break
            page += 1
        return rows
