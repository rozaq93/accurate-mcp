"""MCP server Accurate Online (HANYA BACA) untuk latihan.

Tool yang tersedia untuk AI:
  - cari_barang        : daftar barang + harga jual + stok bisa dijual
  - detail_barang      : rincian satu barang
  - stok_per_gudang    : stok satu barang di gudang tertentu / total
  - piutang_pelanggan  : faktur penjualan yang belum lunas
  - hutang_pemasok     : faktur pembelian yang belum lunas
  - lihat_data         : penjelajah umum list/detail untuk sumber data tertentu
  - analisa_margin, penjualan_per_barang, barang_perlu_restock, umur_piutang : analisa

Semua tool hanya memakai GET (membaca). Tidak ada yang bisa mengubah/menghapus data.
"""
import functools
import json

import httpx

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from accurate_client import AccurateClient

mcp = MCPServer("accurate-latihan")
HANYA_BACA = ToolAnnotations(readOnlyHint=True)
_client = None

# Sumber data yang boleh dibaca lewat tool lihat_data
SUMBER_DIIZINKAN = {
    "item": "Barang & jasa",
    "customer": "Pelanggan",
    "vendor": "Pemasok",
    "warehouse": "Gudang",
    "sales-invoice": "Faktur penjualan",
    "purchase-invoice": "Faktur pembelian",
    "sales-receipt": "Penerimaan penjualan",
    "item-transfer": "Pemindahan barang",
}


def ramah_error(fn):
    """Ubah error teknis menjadi pesan yang bisa dibaca AI & pengguna."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except httpx.HTTPStatusError as e:
            return f"Error dari Accurate (HTTP {e.response.status_code}): {e.response.text[:300]}"
        except Exception as e:  # noqa: BLE001
            return f"Error: {e}"
    return wrapper


def client() -> AccurateClient:
    global _client
    if _client is None:
        _client = AccurateClient()
    return _client


def rupiah(n) -> str:
    try:
        return "Rp " + f"{float(n):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return str(n)


def nama(obj) -> str:
    """Field relasi (customer/vendor) bisa berupa objek atau teks."""
    if isinstance(obj, dict):
        return obj.get("name") or obj.get("no") or str(obj.get("id"))
    return str(obj or "-")


def sisa_tagihan(r: dict) -> float:
    """Sisa belum dibayar; nama field bisa 'outstanding' atau 'primeOwing'."""
    for k in ("outstanding", "primeOwing"):
        if r.get(k) is not None:
            return float(r[k])
    return float(r.get("totalAmount") or 0)


def ringkas(obj, depth=0):
    """Buang field akun GL & data bertingkat dalam supaya hemat token."""
    if isinstance(obj, dict):
        if depth > 2:
            return obj.get("name") or obj.get("no") or obj.get("id")
        return {k: ringkas(v, depth + 1) for k, v in obj.items()
                if "GlAccount" not in k and v not in (None, "", 0.0, [], {})}
    if isinstance(obj, list):
        return [ringkas(v, depth + 1) for v in obj[:50]]
    return obj


def to_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def cari_barang(kata_kunci: str = "") -> str:
    """Cari barang di Accurate berdasarkan nama atau kode. Mengembalikan kode, nama,
    harga jual, dan stok yang bisa dijual (total semua gudang). Kosongkan kata_kunci
    untuk menampilkan semua barang."""
    rows = client().list_all("item", "id,no,name,unitPrice,availableToSell")
    kunci = kata_kunci.lower().strip()
    hasil = [
        {
            "id": r.get("id"),
            "kode": r.get("no"),
            "nama": r.get("name"),
            "harga_jual": rupiah(r.get("unitPrice")),
            "stok_bisa_dijual": r.get("availableToSell"),
        }
        for r in rows
        if not kunci or kunci in str(r.get("name", "")).lower() or kunci in str(r.get("no", "")).lower()
    ]
    return to_json(hasil) if hasil else f"Tidak ada barang yang cocok dengan '{kata_kunci}'."


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def detail_barang(id_barang: int) -> str:
    """Rincian lengkap satu barang berdasarkan id (dapatkan id dari cari_barang),
    termasuk stok per gudang bila tersedia di data Accurate."""
    d = client().get("item/detail.do", {"id": id_barang}).get("d", {})
    ringkas = {k: d.get(k) for k in ("no", "name", "unitPrice", "availableToSell", "itemTypeName") if k in d}
    # simpan semua field yang berhubungan dengan gudang/stok
    for k, v in d.items():
        if "warehouse" in k.lower() or "balance" in k.lower():
            ringkas[k] = v
    return to_json(ringkas)


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def stok_per_gudang(kode_barang: str, nama_gudang: str = "") -> str:
    """Jumlah stok satu barang. kode_barang = kode dari cari_barang (mis. 100001).
    nama_gudang mis. 'Gudang Surabaya' atau 'Gudang Jakarta'; kosongkan untuk total
    semua gudang."""
    params = {"no": kode_barang}
    if nama_gudang:
        params["warehouseName"] = nama_gudang
    return to_json(client().get("item/get-stock.do", params).get("d"))


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def piutang_pelanggan() -> str:
    """Daftar faktur penjualan yang BELUM LUNAS (piutang): nomor, tanggal,
    pelanggan, total, dan sisa yang belum dibayar."""
    rows = client().list_all(
        "sales-invoice", "id,number,transDate,dueDate,customer,totalAmount,outstanding,primeOwing,statusName",
        extra={"outstandingFilter": "true"},
    )
    hasil, total_sisa = [], 0.0
    for r in rows:
        sisa = sisa_tagihan(r)
        if sisa <= 0:
            continue
        total_sisa += sisa
        hasil.append({
            "nomor": r.get("number"),
            "tanggal": r.get("transDate"),
            "pelanggan": nama(r.get("customer")),
            "total": rupiah(r.get("totalAmount")),
            "sisa": rupiah(sisa),
        })
    if not hasil:
        return "Semua faktur penjualan sudah lunas."
    return to_json({"jumlah_faktur": len(hasil), "total_piutang": rupiah(total_sisa), "faktur": hasil})


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def hutang_pemasok() -> str:
    """Daftar faktur pembelian yang BELUM LUNAS (hutang ke pemasok): nomor,
    no faktur pemasok, tanggal, pemasok, total, dan sisa."""
    rows = client().list_all(
        "purchase-invoice", "id,number,billNumber,transDate,dueDate,vendor,totalAmount,outstanding,primeOwing,statusName",
        extra={"outstandingFilter": "true"},
    )
    hasil, total_sisa = [], 0.0
    for r in rows:
        sisa = sisa_tagihan(r)
        if sisa <= 0:
            continue
        total_sisa += sisa
        hasil.append({
            "nomor": r.get("number"),
            "no_faktur_pemasok": r.get("billNumber"),
            "tanggal": r.get("transDate"),
            "pemasok": nama(r.get("vendor")),
            "total": rupiah(r.get("totalAmount")),
            "sisa": rupiah(sisa),
        })
    if not hasil:
        return "Tidak ada hutang ke pemasok."
    return to_json({"jumlah_faktur": len(hasil), "total_hutang": rupiah(total_sisa), "faktur": hasil})


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def lihat_data(sumber: str, id: int | None = None, fields: str = "id,no,name,number,transDate") -> str:
    """Penjelajah data Accurate (hanya baca). sumber salah satu dari: item, customer,
    vendor, warehouse, sales-invoice, purchase-invoice, sales-receipt, item-transfer.
    Tanpa id -> daftar (list). Dengan id -> rincian (detail). Pakai ini bila tool lain
    tidak cukup, misalnya untuk melihat nama field yang tersedia."""
    if sumber not in SUMBER_DIIZINKAN:
        return f"Sumber tidak diizinkan. Pilih salah satu: {', '.join(SUMBER_DIIZINKAN)}"
    if id is not None:
        return to_json(ringkas(client().get(f"{sumber}/detail.do", {"id": id}).get("d")))
    return to_json(client().list_all(sumber, fields, max_pages=3))


# ======================= TOOL ANALISA =======================
import datetime as _dt


def angka(v) -> float:
    """Ubah '15 PCS' / 15.0 / None menjadi float."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).split()[0].replace(",", ""))
    except ValueError:
        return 0.0


def tanggal(s):
    try:
        return _dt.datetime.strptime(str(s), "%d/%m/%Y").date()
    except ValueError:
        return None


def data_barang() -> list:
    return client().list_all(
        "item", "id,no,name,unitPrice,balanceUnitCost,vendorPrice,availableToSell,minimumQuantityReorder"
    )


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def analisa_margin() -> str:
    """Margin keuntungan setiap barang: harga jual, HPP (harga pokok rata-rata),
    margin rupiah & persen, stok, dan nilai stok. Diurutkan dari margin persen
    PALING KECIL. Pakai untuk pertanyaan soal margin, profit, harga jual."""
    hasil = []
    for r in data_barang():
        jual = angka(r.get("unitPrice"))
        hpp = angka(r.get("balanceUnitCost")) or angka(r.get("vendorPrice"))
        stok = angka(r.get("availableToSell"))
        margin = jual - hpp
        hasil.append({
            "kode": r.get("no"),
            "nama": r.get("name"),
            "harga_jual": jual,
            "hpp": hpp,
            "margin_rp": margin,
            "margin_persen": round(margin / jual * 100, 1) if jual else None,
            "stok": stok,
            "potensi_laba_dari_stok": margin * stok,
        })
    hasil.sort(key=lambda x: (x["margin_persen"] is None, x["margin_persen"] or 0))
    return to_json({"catatan": "Angka dalam Rupiah. HPP = harga pokok rata-rata di Accurate.", "barang": hasil})


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def penjualan_per_barang(dari_tanggal: str = "", sampai_tanggal: str = "") -> str:
    """Rekap penjualan per barang dari faktur penjualan: jumlah terjual, omzet,
    laba kotor (omzet - HPP), dan daftar barang yang TIDAK terjual. Tanggal format
    dd/mm/yyyy; kosongkan untuk semua periode. Pakai untuk barang terlaris,
    barang tidak laku, kontribusi laba."""
    dari, sampai = tanggal(dari_tanggal), tanggal(sampai_tanggal)
    barang = {r.get("no"): r for r in data_barang()}
    rekap = {}
    faktur = client().list_all("sales-invoice", "id,number,transDate")
    dipakai = 0
    for f in faktur:
        tgl = tanggal(f.get("transDate"))
        if (dari and tgl and tgl < dari) or (sampai and tgl and tgl > sampai):
            continue
        dipakai += 1
        d = client().get("sales-invoice/detail.do", {"id": f["id"]}).get("d", {})
        for baris in d.get("detailItem", []):
            item = baris.get("item") or {}
            kode = item.get("no") or baris.get("itemNo")
            qty = angka(baris.get("quantity"))
            omzet = angka(baris.get("totalPrice")) or qty * angka(baris.get("unitPrice"))
            x = rekap.setdefault(kode, {"kode": kode, "nama": item.get("name") or barang.get(kode, {}).get("name"),
                                        "terjual": 0.0, "omzet": 0.0, "laba_kotor": 0.0})
            hpp = angka(barang.get(kode, {}).get("balanceUnitCost"))
            x["terjual"] += qty
            x["omzet"] += omzet
            x["laba_kotor"] += omzet - qty * hpp
    daftar = sorted(rekap.values(), key=lambda x: x["omzet"], reverse=True)
    tidak_laku = [b.get("name") for k, b in barang.items() if k not in rekap]
    return to_json({
        "jumlah_faktur": dipakai,
        "total_omzet": sum(x["omzet"] for x in daftar),
        "total_laba_kotor": sum(x["laba_kotor"] for x in daftar),
        "per_barang": daftar,
        "barang_tidak_terjual": tidak_laku,
    })


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def barang_perlu_restock() -> str:
    """Barang yang stoknya di bawah atau mendekati batas minimum (stok minimum
    pemesanan ulang di Accurate), beserta perkiraan biaya untuk restock."""
    hasil = []
    for r in data_barang():
        stok, minimum = angka(r.get("availableToSell")), angka(r.get("minimumQuantityReorder"))
        if minimum and stok <= minimum * 2:
            hasil.append({
                "nama": r.get("name"),
                "stok": stok,
                "minimum": minimum,
                "status": "DI BAWAH MINIMUM" if stok <= minimum else "mendekati minimum",
                "harga_beli_terakhir": angka(r.get("vendorPrice")),
            })
    return to_json(hasil) if hasil else "Semua stok masih aman (di atas 2x stok minimum)."


@mcp.tool(annotations=HANYA_BACA)
@ramah_error
def umur_piutang() -> str:
    """Piutang yang belum lunas dikelompokkan berdasarkan umur sejak tanggal
    faktur: 0-30, 31-60, 61-90, >90 hari. Pakai untuk menentukan siapa yang
    perlu ditagih lebih dulu."""
    hari_ini = _dt.date.today()
    rows = client().list_all("sales-invoice", "id,number,transDate,dueDate,customer,outstanding,primeOwing,totalAmount",
                             extra={"outstandingFilter": "true"})
    kelompok = {"0-30": [], "31-60": [], "61-90": [], ">90": []}
    for r in rows:
        sisa = sisa_tagihan(r)
        if sisa <= 0:
            continue
        umur = (hari_ini - (tanggal(r.get("transDate")) or hari_ini)).days
        k = "0-30" if umur <= 30 else "31-60" if umur <= 60 else "61-90" if umur <= 90 else ">90"
        kelompok[k].append({"nomor": r.get("number"), "pelanggan": nama(r.get("customer")),
                            "umur_hari": umur, "jatuh_tempo": r.get("dueDate"), "sisa": sisa})
    return to_json({k: {"total": sum(x["sisa"] for x in v), "faktur": v} for k, v in kelompok.items()})


if __name__ == "__main__":
    mcp.run()
