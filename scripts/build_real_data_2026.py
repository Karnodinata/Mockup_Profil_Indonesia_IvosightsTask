"""
Pipeline ETL Utama: Data Riil Kabupaten/Kota Dalam Angka 2026 + PODES Ekonomi
Membaca hasil konversi bersih di: data-mentah/converted_2026/
Mempertahankan struktur & metadata dari backup: data-mentah/backup_2026-12-14/
Menghasilkan 5 pasang dataset produksi (JSON + JS):
  1. data/json/data.json                  + assets/js/data/Data.js
  2. data/json/kemiskinan-data.json       + assets/js/data/kemiskinan-data.js
  3. data/json/pdrb-sektor-data.json      + assets/js/data/pdrb-sektor-data.js
  4. data/json/ekosistem-usaha-data.json  + assets/js/data/ekosistem-usaha-data.js
  5. data/json/pasar-kerja-data.json      + assets/js/data/pasar-kerja-data.js
"""

import json
import os
import re

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CONV_DIR = os.path.join(BASE_DIR, "data-mentah", "converted_2026")
BACKUP_JSON_DIR = os.path.join(BASE_DIR, "data-mentah", "backup_2026-12-14", "data", "json")
OUT_JSON_DIR = os.path.join(BASE_DIR, "data", "json")
OUT_JS_DIR = os.path.join(BASE_DIR, "assets", "js", "data")


def norm_str(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").upper().strip())


def norm_prov(s: str) -> str:
    p = norm_str(s)
    aliases = {
        "DAERAH ISTIMEWA YOGYAKARTA": "DI YOGYAKARTA",
        "D.I. YOGYAKARTA": "DI YOGYAKARTA",
        "DAERAH KHUSUS IBUKOTA JAKARTA": "DKI JAKARTA",
        "D.K.I. JAKARTA": "DKI JAKARTA",
        "KEPULAUAN BANGKA BELITUNG": "KEP. BANGKA BELITUNG",
        "KEPULAUAN RIAU": "KEP. RIAU",
        "NUSA TENGGARA BARAT": "NTB",
        "NUSA TENGGARA TIMUR": "NTT",
    }
    return aliases.get(p, p)


def norm_kab_canonical(s: str):
    """Kembalikan (is_kota: bool, core_name: str) untuk pencocokan akurat Kab vs Kota."""
    raw = norm_str(s)
    is_kota = raw.startswith("KOTA ") or raw.startswith("KOTA ADM")
    core = re.sub(r"^(KABUPATEN|KAB\.?|KOTA ADM\.?|KOTA)\s+", "", raw)
    # Normalisasi ejaan minor umum BPS
    core = core.replace("ADM. ", "").replace("KEPULAUAN ", "KEP. ")
    core = core.replace("TOLI-TOLI", "TOLITOLI").replace("PANGKAJENE DAN KEPULAUAN", "PANGKAJENE KEPULAUAN")
    core = core.replace("MUKO MUKO", "MUKOMUKO").replace("BANYU ASIN", "BANYUASIN")
    core = core.replace("LABUHAN BATU", "LABUHANBATU").replace("TULANG BAWANG", "TULANGBAWANG")
    core = core.replace("KOTABARU", "KOTA BARU").replace("PAHUWATO", "POHUWATO")
    core = core.replace("SIAU TAGULANDANG BIARO", "KEP. SIAU TAGULANDANG BIARO")
    core = core.replace("FAK-FAK", "FAKFAK").replace("TOJO UNA-UNA", "TOJO UNA UNA").replace("TAJO UNA-UNA", "TOJO UNA UNA")
    core = core.replace("MAHAKAM HULU", "MAHAKAM ULU")
    core = core.replace("KARANG ASEM", "KARANGASEM").replace("LIMA PULUH KOTA", "LIMA PULUH KOTO")
    core = re.sub(r"\s+", " ", core).strip()
    return is_kota, core


def getc(rec: dict, col: str):
    prefix = col + "__"
    for k, v in rec.items():
        if k.startswith(prefix):
            return v
    return None


def num_or_none(v, as_int=False):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(round(v)) if as_int else round(float(v), 4)
    return None


def str_or_none(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.upper() in ("N/A", "NA", "-"):
        return None
    return s


def build_podes_lookup(podes_list):
    """Bangun lookup PODES menggunakan (norm_prov, is_kota, core_name) dan fallback."""
    by_full = {}
    by_core_only = {}
    for p in podes_list:
        np = norm_prov(p["prov"])
        is_kota = p.get("tipe_wilayah") == "KOTA" or norm_str(p["kabkota"]).startswith("KOTA ")
        _, core = norm_kab_canonical(p["kabkota"])
        by_full[(np, is_kota, core)] = p
        by_core_only.setdefault((is_kota, core), p)
    return by_full, by_core_only


def find_podes(prov_str, kab_str, by_full, by_core_only):
    np = norm_prov(prov_str)
    is_kota, core = norm_kab_canonical(kab_str)
    # 1. Exact (prov, is_kota, core)
    if (np, is_kota, core) in by_full:
        return by_full[(np, is_kota, core)]
    # 2. Ignore prov (handle DOB Papua pemekaran provinsi)
    if (is_kota, core) in by_core_only:
        return by_core_only[(is_kota, core)]
    # 3. Substring / token match within same is_kota
    core_nospace = core.replace(" ", "").replace("-", "")
    for (p_k, p_ik, p_c), val in by_full.items():
        if p_ik == is_kota and p_c.replace(" ", "").replace("-", "") == core_nospace:
            return val
    for (p_k, p_ik, p_c), val in by_full.items():
        if p_ik == is_kota and (core in p_c or p_c in core):
            return val
    # 4. Last resort ignore is_kota
    for (p_k, p_ik, p_c), val in by_full.items():
        if p_c.replace(" ", "").replace("-", "") == core_nospace:
            return val
    return None


def main():
    # Load converted 2026 sources
    with open(os.path.join(CONV_DIR, "data_kabkota_2026.json"), "r", encoding="utf-8") as f:
        conv_data = json.load(f)
    with open(os.path.join(CONV_DIR, "podes_ekonomi_kabkota_agg.json"), "r", encoding="utf-8") as f:
        podes_agg = json.load(f)

    # Load backups for metadata & canonical structure
    with open(os.path.join(BACKUP_JSON_DIR, "data.json"), "r", encoding="utf-8") as f:
        old_data = json.load(f)
    with open(os.path.join(BACKUP_JSON_DIR, "kemiskinan-data.json"), "r", encoding="utf-8") as f:
        old_kemiskinan = json.load(f)
    with open(os.path.join(BACKUP_JSON_DIR, "pdrb-sektor-data.json"), "r", encoding="utf-8") as f:
        old_pdrb = json.load(f)
    with open(os.path.join(BACKUP_JSON_DIR, "ekosistem-usaha-data.json"), "r", encoding="utf-8") as f:
        old_eko = json.load(f)
    with open(os.path.join(BACKUP_JSON_DIR, "pasar-kerja-data.json"), "r", encoding="utf-8") as f:
        old_pk = json.load(f)

    # Map old_data by (prov, kabkota)
    old_map = {(norm_str(d["prov"]), norm_str(d["kabkota"])): d for d in old_data}

    stats = {
        "desil2_recovered": 0,
        "topografi_shifted_fixed": 0,
        "pdrb_perkapita_scaled_1000x": 0,
        "apbd_scaled_1000x": 0,
        "ak_outliers_nullified": [],
        "podes_matched": 0,
        "podes_unmatched": [],
    }

    # =========================================================
    # 1. BUILD data.json & Data.js (514 Kab/Kota)
    # =========================================================
    new_region_data = []
    # Also index by (norm_prov, is_kota, core) for syncing the other 4 datasets
    region_lookup_full = {}
    region_lookup_core = {}

    for rec in conv_data:
        prov = str_or_none(getc(rec, "B"))
        kab = str_or_none(getc(rec, "C"))
        old = old_map[(norm_str(prov), norm_str(kab))]

        penduduk = num_or_none(getc(rec, "F"), as_int=True)
        keluarga = num_or_none(getc(rec, "G"), as_int=True)
        luas = num_or_none(getc(rec, "J"))
        pdk_per_kk = round(penduduk / keluarga, 4) if penduduk and keluarga else num_or_none(getc(rec, "H"))
        kepadatan = round(penduduk / luas, 4) if penduduk and luas else num_or_none(getc(rec, "I"))

        # Topografi (K..O) + koreksi 30 baris tergeser di Sulsel
        k_dat = num_or_none(getc(rec, "K"), as_int=True)
        l_lem = num_or_none(getc(rec, "L"), as_int=True)
        m_ler = num_or_none(getc(rec, "M"), as_int=True)
        n_pun = num_or_none(getc(rec, "N"), as_int=True)
        o_tot = num_or_none(getc(rec, "O"), as_int=True)
        desa_kel = num_or_none(getc(rec, "W"), as_int=True)

        if all(x is not None for x in (k_dat, l_lem, m_ler, n_pun, o_tot)) and desa_kel is not None:
            if (k_dat + l_lem + m_ler + n_pun) != o_tot and abs((k_dat + l_lem + n_pun + o_tot) - desa_kel) <= 2:
                # Tergeser 1 kolom ke kanan: Lereng masuk ke N, Puncak masuk ke O
                m_ler = n_pun
                n_pun = o_tot
                o_tot = k_dat + l_lem + m_ler + n_pun
                stats["topografi_shifted_fixed"] += 1

        # Angkatan Kerja (CK..CQ) + filter 3 outlier AK > Penduduk
        ak = num_or_none(getc(rec, "CK"), as_int=True)
        bekerja = num_or_none(getc(rec, "CL"), as_int=True)
        pengangguran = num_or_none(getc(rec, "CM"), as_int=True)
        bukan_ak = num_or_none(getc(rec, "CN"), as_int=True)
        sekolah = num_or_none(getc(rec, "CO"), as_int=True)
        mengurus_rt = num_or_none(getc(rec, "CP"), as_int=True)
        lainnya_akt = num_or_none(getc(rec, "CQ"), as_int=True)

        if ak is not None and penduduk is not None and ak > penduduk:
            stats["ak_outliers_nullified"].append(f"{prov} / {kab} (AK={ak}, Pddk={penduduk})")
            ak = None
            bekerja = None
            pengangguran = None

        # Desil 2 (DA): pulihkan 5 sel ###### lewat CY - CZ
        miskin_total_cy = num_or_none(getc(rec, "CY"), as_int=True)
        desil1 = num_or_none(getc(rec, "CZ"), as_int=True)
        raw_da = getc(rec, "DA")
        desil2 = num_or_none(raw_da, as_int=True)
        if desil2 is None and miskin_total_cy is not None and desil1 is not None:
            desil2 = max(0, miskin_total_cy - desil1)
            stats["desil2_recovered"] += 1

        # PDRB per Kapita (CU): normalisasi ke ribuan Rp (agar konsisten dengan UI /1000 -> Juta/th)
        pdrb_pk = num_or_none(getc(rec, "CU"))
        if pdrb_pk is not None and pdrb_pk < 2000:
            pdrb_pk = round(pdrb_pk * 1000, 2)
            stats["pdrb_perkapita_scaled_1000x"] += 1

        # APBD (AJ..BP): normalisasi skala ribuan Rp -> Rupiah penuh jika max nilai < 15 Miliar
        apbd_cols = {
            "apbd_pendapatan": "AJ",
            "apbd_pad": "AK",
            "apbd_pajak": "AL",
            "apbd_retribusi": "AM",
            "apbd_bumd": "AN",
            "apbd_pad_lain": "AO",
            "apbd_transfer": "AP",
            "apbd_dbh_pajak": "AQ",
            "apbd_dbh_sda": "AR",
            "apbd_dau": "AS",
            "apbd_dak": "AT",
            "apbd_dana_desa": "AX",
            "apbd_lain_sah": "BA",
            "apbd_belanja_operasi": "BE",
            "apbd_belanja_pegawai": "BF",
            "apbd_belanja_barang": "BG",
            "apbd_belanja_bunga": "BH",
            "apbd_belanja_subsidi": "BI",
            "apbd_belanja_hibah": "BJ",
            "apbd_belanja_bansos": "BK",
            "apbd_belanja_modal": "BL",
            "apbd_belanja_btt": "BM",
            "apbd_belanja_transfer": "BN",
        }
        apbd_vals = {k: num_or_none(getc(rec, c)) for k, c in apbd_cols.items()}
        positive_apbd = [v for v in apbd_vals.values() if v is not None and v > 0]
        if positive_apbd and max(positive_apbd) < 15_000_000_000:
            for k in apbd_vals:
                if apbd_vals[k] is not None:
                    apbd_vals[k] = round(apbd_vals[k] * 1000, 2)
            stats["apbd_scaled_1000x"] += 1

        # Hitung total belanja jika komponen tersedia
        b_op = apbd_vals["apbd_belanja_operasi"]
        if b_op is None:
            sub_op = [apbd_vals[x] for x in ("apbd_belanja_pegawai", "apbd_belanja_barang", "apbd_belanja_bunga", "apbd_belanja_subsidi", "apbd_belanja_hibah", "apbd_belanja_bansos") if apbd_vals[x] is not None]
            b_op = round(sum(sub_op), 2) if sub_op else None
            apbd_vals["apbd_belanja_operasi"] = b_op
        b_parts = [v for v in (apbd_vals["apbd_belanja_operasi"], apbd_vals["apbd_belanja_modal"], apbd_vals["apbd_belanja_btt"], apbd_vals["apbd_belanja_transfer"]) if v is not None]
        apbd_vals["apbd_belanja_total"] = round(sum(b_parts), 2) if b_parts else None

        # Jika apbd_transfer kosong tapi komponen transfer ada, hitung jumlah komponen transfer
        if apbd_vals["apbd_transfer"] is None:
            tr_parts = [apbd_vals[x] for x in ("apbd_dbh_pajak", "apbd_dbh_sda", "apbd_dau", "apbd_dak", "apbd_dana_desa") if apbd_vals[x] is not None]
            if tr_parts:
                apbd_vals["apbd_transfer"] = round(sum(tr_parts), 2)

        item = {
            "no": old["no"],
            "prov": prov,
            "kabkota": kab,
            "kepala": str_or_none(getc(rec, "D")),
            "wakil": str_or_none(getc(rec, "E")),
            "penduduk": penduduk,
            "keluarga": keluarga,
            "penduduk_per_keluarga": pdk_per_kk,
            "kepadatan": kepadatan,
            "luas": luas,
            "dataran": k_dat,
            "lembah": l_lem,
            "lereng": m_ler,
            "puncak": n_pun,
            "total_desa": o_tot,
            "batas_utara": str_or_none(getc(rec, "P")),
            "batas_selatan": str_or_none(getc(rec, "Q")),
            "batas_timur": str_or_none(getc(rec, "R")),
            "batas_barat": str_or_none(getc(rec, "S")),
            "elevasi": str_or_none(getc(rec, "T")),
            "curah_hujan": str_or_none(getc(rec, "U")),
            "kecamatan": num_or_none(getc(rec, "V"), as_int=True),
            "desa_kel": desa_kel,
            "rw": num_or_none(getc(rec, "X"), as_int=True),
            "rt": num_or_none(getc(rec, "Y"), as_int=True),
            "p_demokrat": num_or_none(getc(rec, "Z"), as_int=True),
            "p_pdip": num_or_none(getc(rec, "AA"), as_int=True),
            "p_golkar": num_or_none(getc(rec, "AB"), as_int=True),
            "p_pks": num_or_none(getc(rec, "AC"), as_int=True),
            "p_ppp_pan": num_or_none(getc(rec, "AD"), as_int=True),
            "p_hanura": num_or_none(getc(rec, "AE"), as_int=True),
            "p_pkb": num_or_none(getc(rec, "AF"), as_int=True),
            "p_nasdem": num_or_none(getc(rec, "AG"), as_int=True),
            "p_pbb": num_or_none(getc(rec, "AH"), as_int=True),
            "p_gerindra": num_or_none(getc(rec, "AI"), as_int=True),
            "pddk_laki": num_or_none(getc(rec, "BR"), as_int=True),
            "pddk_wanita": num_or_none(getc(rec, "BS"), as_int=True),
            "u04": num_or_none(getc(rec, "BU"), as_int=True),
            "u59": num_or_none(getc(rec, "BV"), as_int=True),
            "u1014": num_or_none(getc(rec, "BW"), as_int=True),
            "u1519": num_or_none(getc(rec, "BX"), as_int=True),
            "u2024": num_or_none(getc(rec, "BY"), as_int=True),
            "u2529": num_or_none(getc(rec, "BZ"), as_int=True),
            "u3034": num_or_none(getc(rec, "CA"), as_int=True),
            "u3539": num_or_none(getc(rec, "CB"), as_int=True),
            "u4044": num_or_none(getc(rec, "CC"), as_int=True),
            "u4549": num_or_none(getc(rec, "CD"), as_int=True),
            "u5054": num_or_none(getc(rec, "CE"), as_int=True),
            "u5559": num_or_none(getc(rec, "CF"), as_int=True),
            "u6064": num_or_none(getc(rec, "CG"), as_int=True),
            "u6569": num_or_none(getc(rec, "CH"), as_int=True),
            "u7074": num_or_none(getc(rec, "CI"), as_int=True),
            "u75p": num_or_none(getc(rec, "CJ"), as_int=True),
            "angkatan_kerja": ak,
            "bekerja": bekerja,
            "pengangguran": pengangguran,
            "bukan_angkatan_kerja": bukan_ak,
            "sekolah": sekolah,
            "mengurus_rt": mengurus_rt,
            "lainnya_aktivitas": lainnya_akt,
            "ipm_total": num_or_none(getc(rec, "CR")),
            "ipm_laki": num_or_none(getc(rec, "CS")),
            "ipm_wanita": num_or_none(getc(rec, "CT")),
            "pdrb_perkapita": pdrb_pk,
            "pertumbuhan_ekonomi": num_or_none(getc(rec, "CV")),
            "realisasi_investasi": num_or_none(getc(rec, "CW_INV")) if False else num_or_none(getc(rec, "CW")),
            "umk": num_or_none(getc(rec, "CX"), as_int=True),
            "desil1": desil1,
            "desil2": desil2,
            "gini": num_or_none(getc(rec, "DB")),
            "garis_kemiskinan": num_or_none(getc(rec, "DC"), as_int=True),
            "penduduk_miskin_ribu": num_or_none(getc(rec, "DD")),
            "persentase_miskin": num_or_none(getc(rec, "DE")),
            "indeks_p1": num_or_none(getc(rec, "DY")),
            "pdrb_total": num_or_none(getc(rec, "DF")),
            "sek_a_pertanian": num_or_none(getc(rec, "DH")),
            "sek_b_tambang": num_or_none(getc(rec, "DI")),
            "sek_c_industri": num_or_none(getc(rec, "DJ")),
            "sek_d_listrik": num_or_none(getc(rec, "DK")),
            "sek_e_air": num_or_none(getc(rec, "DL")),
            "sek_f_konstruksi": num_or_none(getc(rec, "DM")),
            "sek_g_dagang": num_or_none(getc(rec, "DN")),
            "sek_h_transport": num_or_none(getc(rec, "DO")),
            "sek_i_akomodasi": num_or_none(getc(rec, "DP")),
            "sek_j_infokom": num_or_none(getc(rec, "DQ")),
            "sek_k_keuangan": num_or_none(getc(rec, "DR")),
            "sek_l_realestate": num_or_none(getc(rec, "DS")),
            "sek_mn_jasaperusahaan": num_or_none(getc(rec, "DT")),
            "sek_o_admpem": num_or_none(getc(rec, "DU")),
            "sek_p_pendidikan": num_or_none(getc(rec, "DV")),
            "sek_q_kesehatan": num_or_none(getc(rec, "DW")),
            "sek_rstu_jasalain": num_or_none(getc(rec, "DX")),
            # Field APBD Riil Baru
            **apbd_vals,
            # Metadata spasial & ID dari eksisting
            "lat": old.get("lat"),
            "lng": old.get("lng"),
            "id": old.get("id"),
            "slug": old.get("slug"),
        }

        # Hitung completeness (% field inti terisi)
        core_fields = [
            "kepala", "penduduk", "keluarga", "luas", "batas_utara", "elevasi",
            "kecamatan", "desa_kel", "pddk_laki", "angkatan_kerja", "ipm_total",
            "pdrb_perkapita", "pertumbuhan_ekonomi", "umk", "gini", "garis_kemiskinan",
            "persentase_miskin", "indeks_p1", "pdrb_total", "apbd_pendapatan"
        ]
        filled = sum(1 for cf in core_fields if item.get(cf) is not None)
        item["completeness"] = round(filled / len(core_fields) * 100)

        new_region_data.append(item)
        np = norm_prov(prov)
        is_k, core_n = norm_kab_canonical(kab)
        region_lookup_full[(np, is_k, core_n)] = item
        region_lookup_core[(is_k, core_n)] = item

    def find_region(prov_name, kab_name):
        np = norm_prov(prov_name)
        is_k, core_n = norm_kab_canonical(kab_name)
        if (np, is_k, core_n) in region_lookup_full:
            return region_lookup_full[(np, is_k, core_n)]
        if (is_k, core_n) in region_lookup_core:
            return region_lookup_core[(is_k, core_n)]
        ns = core_n.replace(" ", "").replace("-", "")
        for (pk, pik, pc), val in region_lookup_full.items():
            if pik == is_k and pc.replace(" ", "").replace("-", "") == ns:
                return val
        for (pk, pik, pc), val in region_lookup_full.items():
            if pik == is_k and (core_n in pc or pc in core_n):
                return val
        return None

    # Save data.json & Data.js
    with open(os.path.join(OUT_JSON_DIR, "data.json"), "w", encoding="utf-8") as f:
        json.dump(new_region_data, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_JS_DIR, "Data.js"), "w", encoding="utf-8") as f:
        f.write("const REGION_DATA = ")
        json.dump(new_region_data, f, ensure_ascii=False, indent=2)
        f.write(";\n")

    # =========================================================
    # 2. BUILD kemiskinan-data.json & kemiskinan-data.js
    # =========================================================
    kem_matched = 0
    for prov_name, rows in old_kemiskinan["data_by_prov"].items():
        for row in rows:
            reg = find_region(prov_name, row["kabkota"])
            if reg:
                kem_matched += 1
                row["persentase_miskin"] = reg["persentase_miskin"]
                row["p1"] = reg["indeks_p1"]
                row["penduduk"] = reg["penduduk"]
                row["garis_kemiskinan"] = reg["garis_kemiskinan"]
                row["sumber"] = "BPS Kabupaten/Kota Dalam Angka 2026"

    with open(os.path.join(OUT_JSON_DIR, "kemiskinan-data.json"), "w", encoding="utf-8") as f:
        json.dump(old_kemiskinan, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_JS_DIR, "kemiskinan-data.js"), "w", encoding="utf-8") as f:
        f.write("/* Generated Kemiskinan & Indeks P1 — BPS Kab/Kota Dalam Angka 2026 */\nwindow.KEMISKINAN_DATA = ")
        json.dump(old_kemiskinan, f, ensure_ascii=False)
        f.write(";\n")

    # =========================================================
    # 3. BUILD pdrb-sektor-data.json & pdrb-sektor-data.js (17 Sektor 2025)
    # =========================================================
    sektor_defs = [
        ("sek_a_pertanian", "A. Pertanian, Kehutanan, dan Perikanan"),
        ("sek_b_tambang", "B. Pertambangan dan Penggalian"),
        ("sek_c_industri", "C. Industri Pengolahan"),
        ("sek_d_listrik", "D. Pengadaan Listrik dan Gas"),
        ("sek_e_air", "E. Pengadaan Air, Pengelolaan Sampah, Limbah & Daur Ulang"),
        ("sek_f_konstruksi", "F. Konstruksi"),
        ("sek_g_dagang", "G. Perdagangan Besar & Eceran; Reparasi Mobil & Motor"),
        ("sek_h_transport", "H. Transportasi dan Pergudangan"),
        ("sek_i_akomodasi", "I. Penyediaan Akomodasi dan Makan Minum"),
        ("sek_j_infokom", "J. Informasi dan Komunikasi"),
        ("sek_k_keuangan", "K. Jasa Keuangan dan Asuransi"),
        ("sek_l_realestate", "L. Real Estate"),
        ("sek_mn_jasaperusahaan", "M,N. Jasa Perusahaan"),
        ("sek_o_admpem", "O. Administrasi Pemerintahan, Pertahanan & Jaminan Sosial"),
        ("sek_p_pendidikan", "P. Jasa Pendidikan"),
        ("sek_q_kesehatan", "Q. Jasa Kesehatan dan Kegiatan Sosial"),
        ("sek_rstu_jasalain", "R,S,T,U. Jasa Lainnya"),
    ]
    pdrb_matched = 0
    for prov_name, kab_dict in old_pdrb["data"].items():
        for kab_name in list(kab_dict.keys()):
            reg = find_region(prov_name, kab_name)
            if reg:
                pdrb_matched += 1
                sectors = []
                for field_key, label in sektor_defs:
                    val_juta = reg.get(field_key)
                    val_miliar = round(val_juta / 1000.0, 2) if val_juta is not None else 0.0
                    sectors.append({
                        "sektor": label,
                        "tahun_2025": val_miliar,
                        "tahun_2024": None,
                        "pertumbuhan": None,
                    })
                sectors.sort(key=lambda x: x["tahun_2025"], reverse=True)
                kab_dict[kab_name] = sectors

    with open(os.path.join(OUT_JSON_DIR, "pdrb-sektor-data.json"), "w", encoding="utf-8") as f:
        json.dump(old_pdrb, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_JS_DIR, "pdrb-sektor-data.js"), "w", encoding="utf-8") as f:
        f.write("/* Generated PDRB ADHB 17 Lapangan Usaha 2025 — BPS Kab/Kota Dalam Angka 2026 */\nwindow.PDRB_SEKTOR_DATA = ")
        json.dump(old_pdrb, f, ensure_ascii=False)
        f.write(";\n")

    # =========================================================
    # 4. BUILD ekosistem-usaha-data.json & ekosistem-usaha-data.js (PODES Slide 5)
    # =========================================================
    podes_full, podes_core = build_podes_lookup(podes_agg)
    for prov_name, kab_dict in old_eko["data"].items():
        for kab_name, years_dict in kab_dict.items():
            pod = find_podes(prov_name, kab_name, podes_full, podes_core)
            if pod:
                stats["podes_matched"] += 1
                cats = [
                    {"kategori": "Restoran", "unit": pod["pdf_restoran"], "color": "#fca5a5"},
                    {"kategori": "Minimarket", "unit": pod["pdf_minimarket"], "color": "#93c5fd"},
                    {"kategori": "Industri", "unit": pod["pdf_industri_jasa"], "color": "#c4b5fd"},
                    {"kategori": "Hotel", "unit": pod["pdf_hotel"], "color": "#6ee7b7"},
                    {"kategori": "Penginapan", "unit": pod["pdf_penginapan"], "color": "#5eead4"},
                    {"kategori": "Koperasi", "unit": pod["pdf_koperasi"], "color": "#bef264"},
                    {"kategori": "Pasar", "unit": pod["pdf_pasar"], "color": "#fcd34d"},
                    {"kategori": "Bank", "unit": pod["pdf_bank"], "color": "#fbcfe8"},
                ]
                cats.sort(key=lambda x: x["unit"], reverse=True)
                # Update tahun 2025 dengan data PODES riil (tanpa data kamar hotel fiktif)
                if "2025" in years_dict:
                    years_dict["2025"]["categories"] = cats
                    years_dict["2025"]["sumber"] = "BPS PODES Ekonomi"
                else:
                    years_dict["2025"] = {"wisatawan": None, "wisatawan_display": "-", "categories": cats, "sumber": "BPS PODES Ekonomi"}
            else:
                stats["podes_unmatched"].append(f"{prov_name} / {kab_name}")

    with open(os.path.join(OUT_JSON_DIR, "ekosistem-usaha-data.json"), "w", encoding="utf-8") as f:
        json.dump(old_eko, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_JS_DIR, "ekosistem-usaha-data.js"), "w", encoding="utf-8") as f:
        f.write("/* Generated Ekosistem Usaha & Infrastruktur Ekonomi — BPS PODES 2025/2026 */\nwindow.EKOSISTEM_USAHA_DATA = ")
        json.dump(old_eko, f, ensure_ascii=False)
        f.write(";\n")

    # =========================================================
    # 5. BUILD pasar-kerja-data.json & pasar-kerja-data.js
    # =========================================================
    pk_matched = 0
    for prov_name, rows in old_pk["data_by_prov"].items():
        for row in rows:
            reg = find_region(prov_name, row["kabkota"])
            if reg:
                pk_matched += 1
                umk = reg["umk"]
                ak = reg["angkatan_kerja"]
                ng = reg["pengangguran"]
                if umk is not None:
                    row["umk"] = umk
                    row["umk_juta"] = round(umk / 1_000_000.0, 3)
                    row["jenis_upah"] = "UMK"
                row["angkatan_kerja"] = ak
                row["pengangguran"] = ng
                if ak is not None and ak > 0 and ng is not None:
                    row["tpt"] = round((ng / ak) * 100.0, 2)
                    row["status_ak"] = "tersedia"
                else:
                    row["tpt"] = None
                    row["status_ak"] = "tidak_tersedia"

    with open(os.path.join(OUT_JSON_DIR, "pasar-kerja-data.json"), "w", encoding="utf-8") as f:
        json.dump(old_pk, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_JS_DIR, "pasar-kerja-data.js"), "w", encoding="utf-8") as f:
        f.write("/* Generated Labor Market Data (UMK & Angkatan Kerja) — BPS Kab/Kota Dalam Angka 2026 */\nwindow.PASAR_KERJA_DATA = ")
        json.dump(old_pk, f, ensure_ascii=False)
        f.write(";\n")

    print("=== ETL BUILD REAL DATA 2026 COMPLETE ===")
    print(f"1. data.json / Data.js           : {len(new_region_data)}/514 kab/kota")
    print(f"2. kemiskinan-data               : {kem_matched}/514 matched")
    print(f"3. pdrb-sektor-data (17 sektor)  : {pdrb_matched}/514 matched")
    print(f"4. ekosistem-usaha-data (PODES)  : {stats['podes_matched']}/514 matched (unmatched={len(stats['podes_unmatched'])})")
    print(f"5. pasar-kerja-data              : {pk_matched}/514 matched")
    print("\n=== SANITASI OTOMATIS ===")
    print(f"  - Desil 2 recovered (CY - CZ)  : {stats['desil2_recovered']} daerah")
    print(f"  - Topografi shift fixed        : {stats['topografi_shifted_fixed']} daerah")
    print(f"  - PDRB/kapita scaled 1000x     : {stats['pdrb_perkapita_scaled_1000x']} daerah")
    print(f"  - APBD scaled 1000x            : {stats['apbd_scaled_1000x']} daerah")
    print(f"  - AK > Penduduk set null       : {len(stats['ak_outliers_nullified'])} daerah -> {stats['ak_outliers_nullified']}")
    if stats["podes_unmatched"]:
        print(f"  - PODES unmatched sample       : {stats['podes_unmatched'][:15]}")


if __name__ == "__main__":
    main()
