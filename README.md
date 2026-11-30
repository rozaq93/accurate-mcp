# Accurate MCP Demo: Tanya Data Bisnis ke Claude

Menghubungkan **Claude** ke **Accurate Online** lewat **MCP (Model Context Protocol)**, sehingga owner atau staf bisa bertanya dengan bahasa biasa:

- "Stok beras di Gudang Jakarta berapa?"
- "Barang mana yang marginnya paling kecil, dan apa yang harus dilakukan untuk penjualan dan profit?"
- "Siapa pelanggan yang belum bayar?"

Claude menjawab dari data Accurate yang asli. Semua akses **hanya baca**.

> 🎥 Video demo: _(tambahkan link)_

## Arsitektur

```mermaid
flowchart TD
    U[Owner / staf<br/>bertanya dengan bahasa biasa] -->|pertanyaan| C[Claude<br/>memilih tool & menjelaskan]
    C -->|panggil 1 tool| M[MCP server Python di PC<br/>10 tool hanya baca, menghitung di sini]
    M -->|request GET saja| A[API Accurate Online<br/>OAuth 2.0 + X-Session-ID]
    A -->|baca data| D[(Data usaha di Accurate)]
    M -. membaca .- S[config.json, tokens.json, session.json<br/>hanya di PC, tidak di-commit]
```

## Keputusan desain

| Keputusan | Alasan |
|---|---|
| **Hanya baca** (scope `*_view`, request GET saja) | Data keuangan berisiko tinggi; AI tidak diberi kemampuan mengubah data |
| **Perhitungan di server**, bukan oleh AI | Angka pasti dan konsisten, hemat token |
| **Satu tool gabungan** `ringkasan_bisnis` | Pertanyaan analisa cukup 1 panggilan, jauh lebih cepat |
| **Cache 60 detik + baca faktur paralel + simpan sesi** | Mengurangi request berulang ke Accurate |
| **Token OAuth diperbarui otomatis** | Token berlaku 15 hari, diperbarui 1 hari sebelum kedaluwarsa |
| **Rahasia tidak pernah di-commit** | `config.json`, `tokens.json`, `session.json` ada di `.gitignore` |

## Tool yang tersedia

| Tool | Fungsi |
|---|---|
| `cari_barang` | Barang, harga jual, stok bisa dijual |
| `detail_barang` | Rincian satu barang |
| `stok_per_gudang` | Stok satu barang di gudang tertentu |
| `piutang_pelanggan` | Faktur penjualan belum lunas |
| `hutang_pemasok` | Faktur pembelian belum lunas |
| `analisa_margin` | Margin Rp & % per barang dari HPP |
| `penjualan_per_barang` | Terjual, omzet, laba kotor, barang tidak laku |
| `barang_perlu_restock` | Stok di bawah / mendekati minimum |
| `umur_piutang` | Piutang per kelompok umur (0-30, 31-60, ...) |
| `ringkasan_bisnis` | Gabungan analisa untuk pertanyaan profit & strategi |
| `lihat_data` | Penjelajah data umum (hasil diringkas) |

## Struktur

| File | Isi |
|---|---|
| `server.py` | MCP server dan semua tool |
| `accurate_client.py` | Klien API Accurate: OAuth, buka database, request, paging |
| `login.py` | Login OAuth sekali via browser |
| `pasang.py` | Isi `config.json` dan jalankan login |

## Cara menjalankan

1. Daftarkan aplikasi di Area Developer Accurate dengan callback `http://localhost:8765/callback`.
2. Install: `pip install "mcp[cli]" httpx`
3. Jalankan `python pasang.py`, tempel Client ID dan Client Secret, lalu login di browser.
4. Pasang plugin Claude yang menjalankan `server.py` (lihat folder plugin), lalu tanya di chat baru.

## Teknologi

Python 3 · MCP Python SDK 2.x · httpx · Accurate Online API (OAuth 2.0) · Claude

---
Dibuat oleh **Rozaq Hamidu Malik**, founder [Gathuk.com](https://gathuk.com).
