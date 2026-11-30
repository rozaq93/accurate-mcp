"""Pemasangan otomatis MCP Accurate (jalankan sekali: python pasang.py).

1. Menanyakan Client ID & Client Secret, lalu mengisi config.json
2. Mendaftarkan server ini ke Claude Desktop (claude_desktop_config.json),
   isi lama tetap dipertahankan dan dibuat cadangan .bak
3. Menjalankan login.py (login Accurate di browser)
"""
import json
import os
import shutil
import subprocess
import sys
from getpass import getpass
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
CONFIG = FOLDER / "config.json"

# ---------- 1. config.json ----------
cfg = {
    "client_id": "ISI_",
    "client_secret": "ISI_",
    "redirect_uri": "http://localhost:8765/callback",
    "scope": "item_view customer_view vendor_view warehouse_view sales_invoice_view "
             "purchase_invoice_view sales_receipt_view item_transfer_view",
    "db_name": "Malik",
}
if CONFIG.exists():
    cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))

if "ISI_" in cfg.get("client_id", "ISI_") or "ISI_" in cfg.get("client_secret", "ISI_"):
    print("Buka Area Developer Accurate > Aplikasi > Latihan MCP Claude > OAuth")
    cfg["client_id"] = input("Tempel Client ID lalu Enter: ").strip()
    cfg["client_secret"] = getpass("Tempel Client Secret lalu Enter (tidak tampil di layar): ").strip()
    CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("[OK] config.json terisi")
else:
    print("[OK] config.json sudah terisi sebelumnya")

# ---------- 2. Claude Desktop config ----------
claude_dir = Path(os.environ["APPDATA"]) / "Claude"
claude_dir.mkdir(parents=True, exist_ok=True)
claude_cfg_file = claude_dir / "claude_desktop_config.json"

data = {}
if claude_cfg_file.exists():
    shutil.copy(claude_cfg_file, claude_cfg_file.with_suffix(".json.bak"))
    try:
        data = json.loads(claude_cfg_file.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        print("[!] claude_desktop_config.json rusak, cadangannya ada di .json.bak. Membuat yang baru.")
        data = {}

data.setdefault("mcpServers", {})["accurate-latihan"] = {
    # pakai path python lengkap supaya Claude Desktop pasti menemukannya
    "command": sys.executable,
    "args": [str(FOLDER / "server.py")],
}
claude_cfg_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
print(f"[OK] Terdaftar di {claude_cfg_file}")

# ---------- 3. login ----------
if (FOLDER / "tokens.json").exists():
    print("[OK] tokens.json sudah ada, login dilewati")
else:
    print("Menjalankan login Accurate... (browser akan terbuka)")
    subprocess.run([sys.executable, str(FOLDER / "login.py")], cwd=FOLDER, check=False)

print("\nSelesai. Tutup Claude Desktop lewat tray (klik kanan ikon > Quit), lalu buka lagi.")
input("Tekan Enter untuk menutup...")
