"""
Streaming XLSX -> CSV & JSON Converter for:
  assets/xlsx/Data Kabupaten _ Kota Dalam Angka 2026.xlsx

Menggunakan zipfile + xml.etree.ElementTree.iterparse agar ringan di RAM
dan cepat meskipun sheet2.xml (280 MB) dan sheet4.xml (253 MB) sangat besar.

Output disimpan di: data-mentah/converted_2026/
  - keterangan.csv / keterangan.json
  - design_variabel_web.csv / design_variabel_web.json
  - data_kabkota_2026.csv / data_kabkota_2026.json
  - schema_data_2026.json  (peta huruf kolom Excel A..DY -> grup -> nama kolom -> kelengkapan)
  - podes_ekonomi_kabkota_agg.csv / podes_ekonomi_kabkota_agg.json (agregasi per Kab/Kota)
  - audit_report.json (temuan anomali, outlier, dan spot-check vs PDF Koreksi Data Portal)
"""

import argparse
import csv
import json
import os
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
XLSX_PATH = os.path.join(BASE_DIR, "assets", "xlsx", "Data Kabupaten _ Kota Dalam Angka 2026.xlsx")
OUT_DIR = os.path.join(BASE_DIR, "data-mentah", "converted_2026")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

COL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")


def col_letters_to_index(letters: str) -> int:
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def index_to_col_letters(idx: int) -> str:
    res = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res.append(chr(ord("A") + rem))
    return "".join(reversed(res))


def load_shared_strings(zf: zipfile.ZipFile):
    ss = []
    if "xl/sharedStrings.xml" not in zf.namelist():
        return ss
    with zf.open("xl/sharedStrings.xml") as f:
        for _, el in ET.iterparse(f, events=("end",)):
            if el.tag == NS + "si":
                ss.append("".join(el.itertext()))
                el.clear()
    return ss


def iter_sheet_rows(zf: zipfile.ZipFile, sheet_xml: str, shared_strings):
    """Yield (row_num: int, cells: dict[col_idx -> str]) for each non-empty row."""
    with zf.open(sheet_xml) as f:
        for _, el in ET.iterparse(f, events=("end",)):
            if el.tag == NS + "row":
                row_num = int(el.attrib.get("r", "0"))
                cells = {}
                for c in el.findall(NS + "c"):
                    ref = c.attrib.get("r", "")
                    m = COL_REF_RE.match(ref)
                    if not m:
                        continue
                    col_idx = col_letters_to_index(m.group(1))
                    t = c.attrib.get("t", "")
                    val = ""
                    if t == "inlineStr":
                        val = "".join(c.itertext())
                    else:
                        v_el = c.find(NS + "v")
                        if v_el is not None and v_el.text is not None:
                            if t == "s":
                                s_idx = int(v_el.text)
                                val = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                            else:
                                val = v_el.text
                    if val != "":
                        cells[col_idx] = val
                if cells:
                    yield row_num, cells
                el.clear()


def parse_number_smart(val: str, col_name: str = ""):
    """Parse angka mentah dari XML Excel (biasanya float US) atau string berformat."""
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.upper() in ("N/A", "NA", "-", "NULL", "NONE") or s.startswith("#"):
        return None
    # Hapus prefix Rp / spasi / persen
    s_clean = re.sub(r"^[Rr][Pp]\.?\s*", "", s).replace("%", "").strip()
    # Direct float (paling umum dari XML Excel untuk sel bertipe numerik)
    try:
        num = float(s_clean)
        return int(num) if num.is_integer() and "." not in s_clean and "e" not in s_clean.lower() else num
    except ValueError:
        pass
    # Format Indonesia khusus: titik ribuan (contoh UMK: 3.487.910)
    if re.match(r"^\d{1,3}(\.\d{3})+$", s_clean):
        return int(s_clean.replace(".", ""))
    # Format koma ribuan US (contoh: 470,358 atau 1,796.97)
    if re.match(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$", s_clean):
        num = float(s_clean.replace(",", ""))
        return int(num) if num.is_integer() and "." not in s_clean else num
    # Format desimal koma Indonesia (contoh: 1,17 atau 75,58)
    if re.match(r"^-?\d+,\d+$", s_clean):
        return float(s_clean.replace(",", "."))
    return None


def export_simple_sheet(zf, ss, sheet_xml, base_name):
    rows_raw = list(iter_sheet_rows(zf, sheet_xml, ss))
    if not rows_raw:
        return 0
    max_col = max(max(c.keys()) for _, c in rows_raw)
    csv_path = os.path.join(OUT_DIR, f"{base_name}.csv")
    json_path = os.path.join(OUT_DIR, f"{base_name}.json")
    json_rows = []
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        for r_num, cells in rows_raw:
            row_list = [cells.get(i, "").strip() for i in range(max_col + 1)]
            w.writerow(row_list)
            json_rows.append({
                "row": r_num,
                "cells": {index_to_col_letters(k): v.strip() for k, v in sorted(cells.items())}
            })
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_rows, f, ensure_ascii=False, indent=2)
    return len(rows_raw)


def export_data_sheet(zf, ss):
    """Export Sheet 2 (DATA): 514 Kab/Kota dengan schema lengkap & huruf kolom Excel."""
    group_row = {}
    header_row = {}
    data_rows = []
    max_col = 0

    for r_num, cells in iter_sheet_rows(zf, "xl/worksheets/sheet2.xml", ss):
        # Stop scanning jika baris sudah jauh lewat baris 525 (hindari trailing empty formatting)
        if r_num > 525:
            break
        if r_num == 1:
            group_row = cells
        elif r_num == 2:
            header_row = cells
            max_col = max(max_col, max(cells.keys()))
        elif r_num >= 4:
            # Cek apakah baris memiliki Provinsi (col 1) & Kab/Kota (col 2)
            if 1 in cells and 2 in cells and cells[1].strip() and cells[2].strip():
                max_col = max(max_col, max(cells.keys()))
                data_rows.append((r_num, cells))

    # Bangun schema per kolom dengan carry-forward nama grup
    schema = []
    cur_group = ""
    for col_idx in range(max_col + 1):
        g = group_row.get(col_idx, "").strip()
        if g:
            cur_group = g
        h = header_row.get(col_idx, "").strip()
        letter = index_to_col_letters(col_idx)
        non_empty = 0
        sample = ""
        for _, c in data_rows:
            v = c.get(col_idx, "").strip()
            if v and v.upper() not in ("N/A", "-"):
                non_empty += 1
                if not sample:
                    sample = v
        schema.append({
            "col_index": col_idx,
            "excel_col": letter,
            "group": cur_group,
            "header": h,
            "filled": non_empty,
            "total": len(data_rows),
            "sample": sample
        })

    # Simpan schema_data_2026.json
    with open(os.path.join(OUT_DIR, "schema_data_2026.json"), "w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, indent=2)

    # Simpan CSV (header unik: [COL] Header)
    csv_path = os.path.join(OUT_DIR, "data_kabkota_2026.csv")
    col_keys = []
    for s in schema:
        label = s["header"] if s["header"] else (s["group"] if s["group"] else "UNNAMED")
        col_keys.append(f"{s['excel_col']}__{label}")

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([s["group"] for s in schema])
        w.writerow([s["excel_col"] for s in schema])
        w.writerow([s["header"] for s in schema])
        for _, cells in data_rows:
            w.writerow([cells.get(i, "").strip() for i in range(max_col + 1)])

    # Simpan JSON terstruktur (menggunakan excel_col + header agar 100% eksplisit)
    json_records = []
    for r_num, cells in data_rows:
        rec = {"excel_row": r_num}
        for s in schema:
            i = s["col_index"]
            raw = cells.get(i, "").strip()
            key = col_keys[i]
            # Kolom teks: Provinsi, Kab/Kota, Kepala, Wakil, Batas, Elevasi, Curah hujan
            if i in (1, 2, 3, 4, 15, 16, 17, 18, 19, 20):
                rec[key] = raw if raw and raw.upper() != "N/A" else None
            else:
                num = parse_number_smart(raw, s["header"])
                rec[key] = num if num is not None else (raw if raw and raw.upper() != "N/A" else None)
        json_records.append(rec)

    with open(os.path.join(OUT_DIR, "data_kabkota_2026.json"), "w", encoding="utf-8") as f:
        json.dump(json_records, f, ensure_ascii=False, indent=2)

    return schema, json_records


def export_podes_ekonomi(zf, ss, export_raw_csv=False):
    """
    Streaming Sheet 4 (podes_ekonomi):
    - Agregasi SUM per (NAMA_PROV, NAMA_KAB) untuk seluruh kolom jumlah fasilitas.
    - Khusus menambahkan grup agregasi sesuai Slide 5 PDF Koreksi Data Portal:
      restoran (BQ), minimarket (BN), industri_jasa (AJ+AM+AP+AS+AV+AY+BB),
      hotel (BW), penginapan (BZ), koperasi (P+Q+R+S), pasar (BE+BH+BK), bank (L+M+N).
    """
    headers = {}
    agg = {}
    total_villages = 0

    # Kolom yang di-SUM sesuai Slide 5 PDF + seluruh kolom "Jumlah ..."
    slide5_groups = {
        "pdf_restoran": ["BQ"],
        "pdf_minimarket": ["BN"],
        "pdf_industri_jasa": ["AJ", "AM", "AP", "AS", "AV", "AY", "BB"],
        "pdf_hotel": ["BW"],
        "pdf_penginapan": ["BZ"],
        "pdf_koperasi": ["P", "Q", "R", "S"],
        "pdf_pasar": ["BE", "BH", "BK"],
        "pdf_bank": ["L", "M", "N"],
    }
    slide5_idx = {
        k: [col_letters_to_index(c) for c in cols]
        for k, cols in slide5_groups.items()
    }

    raw_writer = None
    raw_file = None
    if export_raw_csv:
        raw_file = open(os.path.join(OUT_DIR, "podes_ekonomi_raw.csv"), "w", newline="", encoding="utf-8-sig")
        raw_writer = csv.writer(raw_file)

    numeric_sum_cols = []  # (col_idx, excel_col, header_name)

    try:
        for r_num, cells in iter_sheet_rows(zf, "xl/worksheets/sheet4.xml", ss):
            if r_num == 1:
                headers = {k: v.strip() for k, v in cells.items()}
                max_c = max(headers.keys())
                if raw_writer:
                    raw_writer.writerow([headers.get(i, "") for i in range(max_c + 1)])
                # Deteksi semua kolom "jumlah ..." (case-insensitive)
                for idx in sorted(headers.keys()):
                    h_low = headers[idx].lower()
                    if "jumlah" in h_low:
                        numeric_sum_cols.append((idx, index_to_col_letters(idx), headers[idx]))
                continue

            prov = cells.get(5, "").strip().upper()  # F: NAMA_PROV
            kab = cells.get(6, "").strip().upper()   # G: NAMA_KAB
            kode_prov = cells.get(1, "").strip().zfill(2)  # B: R101
            kode_kab = cells.get(2, "").strip().zfill(2)   # C: R102 (01-69 Kab, 71-79 Kota)
            if not prov or not kab:
                continue

            total_villages += 1
            if raw_writer:
                max_c = max(headers.keys())
                raw_writer.writerow([cells.get(i, "").strip() for i in range(max_c + 1)])

            # Gunakan (kode_prov, kode_kab) agar Kabupaten & Kota bernama sama (mis. Bandung) tidak tergabung!
            key = (kode_prov, kode_kab)
            if key not in agg:
                rec = {
                    "kode_bps": f"{kode_prov}{kode_kab}",
                    "kode_prov": kode_prov,
                    "kode_kab": kode_kab,
                    "tipe_wilayah": "KOTA" if kode_kab.isdigit() and int(kode_kab) >= 70 else "KABUPATEN",
                    "prov": prov,
                    "kabkota": kab,
                    "jumlah_desa_podes": 0,
                }
                for gk in slide5_groups:
                    rec[gk] = 0
                for _, ec, _ in numeric_sum_cols:
                    rec[f"col_{ec}"] = 0
                agg[key] = rec

            rec = agg[key]
            rec["jumlah_desa_podes"] += 1

            # Cache numeric values for this row
            for idx, ec, _ in numeric_sum_cols:
                raw_v = cells.get(idx)
                if raw_v:
                    num = parse_number_smart(raw_v)
                    if isinstance(num, (int, float)):
                        rec[f"col_{ec}"] += int(round(num))

            for gk, idxs in slide5_idx.items():
                s_val = 0
                for idx in idxs:
                    raw_v = cells.get(idx)
                    if raw_v:
                        num = parse_number_smart(raw_v)
                        if isinstance(num, (int, float)):
                            s_val += int(round(num))
                rec[gk] += s_val
    finally:
        if raw_file:
            raw_file.close()

    agg_list = sorted(agg.values(), key=lambda x: (x["prov"], x["kabkota"]))

    # Simpan schema kolom PODES
    podes_schema = {
        "total_villages": total_villages,
        "total_kabkota": len(agg_list),
        "slide5_pdf_groups": slide5_groups,
        "numeric_sum_columns": [
            {"excel_col": ec, "header": h} for _, ec, h in numeric_sum_cols
        ],
        "all_headers": {index_to_col_letters(k): v for k, v in sorted(headers.items())},
    }
    with open(os.path.join(OUT_DIR, "schema_podes_ekonomi.json"), "w", encoding="utf-8") as f:
        json.dump(podes_schema, f, ensure_ascii=False, indent=2)

    # Simpan agregasi JSON
    with open(os.path.join(OUT_DIR, "podes_ekonomi_kabkota_agg.json"), "w", encoding="utf-8") as f:
        json.dump(agg_list, f, ensure_ascii=False, indent=2)

    # Simpan agregasi CSV
    if agg_list:
        fieldnames = list(agg_list[0].keys())
        with open(os.path.join(OUT_DIR, "podes_ekonomi_kabkota_agg.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(agg_list)

    return total_villages, agg_list


def run_audit(schema, data_records, podes_agg):
    """Buat laporan audit otomatis: 5 sel Desil 2, outlier, dan spot-check PDF."""
    def get_by_col(rec, excel_col):
        prefix = excel_col + "__"
        for k, v in rec.items():
            if k.startswith(prefix):
                return v
        return None

    # 1. Cek 5 daerah Desil 2 (kolom DA) yang sebelumnya ###### di CSV
    desil2_targets = {"KOTA PADANG", "KAMPAR", "ROKAN HILIR", "GOWA", "KOTA MAKASSAR"}
    desil2_recovered = {}
    for rec in data_records:
        kab = str(get_by_col(rec, "C") or "").upper()
        if kab in desil2_targets:
            desil2_recovered[kab] = {
                "total_miskin_CY": get_by_col(rec, "CY"),
                "desil1_CZ": get_by_col(rec, "CZ"),
                "desil2_DA": get_by_col(rec, "DA"),
            }

    # 2. Outlier: Angkatan Kerja (CK) > Jumlah Penduduk (F)
    ak_outliers = []
    for rec in data_records:
        pddk = get_by_col(rec, "F")
        ak = get_by_col(rec, "CK")
        if isinstance(pddk, (int, float)) and isinstance(ak, (int, float)) and ak > pddk:
            ak_outliers.append({
                "prov": get_by_col(rec, "B"),
                "kabkota": get_by_col(rec, "C"),
                "penduduk_F": pddk,
                "angkatan_kerja_CK": ak,
            })

    # 3. Outlier Topografi: Dataran(K)+Lembah(L)+Lereng(M)+Puncak(N) != Total Desa(O)
    topo_mismatches = []
    for rec in data_records:
        vals = [get_by_col(rec, c) for c in ("K", "L", "M", "N", "O")]
        if all(isinstance(v, (int, float)) for v in vals):
            s = vals[0] + vals[1] + vals[2] + vals[3]
            if abs(s - vals[4]) > 0:
                topo_mismatches.append({
                    "kabkota": get_by_col(rec, "C"),
                    "dataran_K": vals[0],
                    "lembah_L": vals[1],
                    "lereng_M": vals[2],
                    "puncak_N": vals[3],
                    "total_desa_O": vals[4],
                    "sum_K_to_N": s,
                })

    # 4. Spot check PDF: Jakarta Timur, Kabupaten Bandung, Kabupaten Luwu
    spot_checks = {}
    for target in ("KOTA JAKARTA TIMUR", "BANDUNG", "LUWU", "ACEH SINGKIL", "BENGKULU SELATAN"):
        for rec in data_records:
            if str(get_by_col(rec, "C") or "").upper() == target:
                spot_checks[target] = {
                    "prov": get_by_col(rec, "B"),
                    "penduduk_F": get_by_col(rec, "F"),
                    "kecamatan_V": get_by_col(rec, "V"),
                    "desa_kel_W": get_by_col(rec, "W"),
                    "topografi_K_L_M_N_O": [get_by_col(rec, c) for c in ("K", "L", "M", "N", "O")],
                    "pendapatan_AJ": get_by_col(rec, "AJ"),
                    "pad_AK": get_by_col(rec, "AK"),
                    "transfer_AP": get_by_col(rec, "AP"),
                    "angkatan_kerja_CK": get_by_col(rec, "CK"),
                    "ipm_CR": get_by_col(rec, "CR"),
                    "pdrb_perkapita_CU": get_by_col(rec, "CU"),
                    "pertumbuhan_CV": get_by_col(rec, "CV"),
                    "garis_kemiskinan_DC": get_by_col(rec, "DC"),
                    "persen_miskin_DE": get_by_col(rec, "DE"),
                    "pdrb_total_DF": get_by_col(rec, "DF"),
                    "pdrb_industri_DJ": get_by_col(rec, "DJ"),
                    "indeks_p1_DY": get_by_col(rec, "DY"),
                }
                break

    # 5. Spot check PODES Jakarta Timur
    podes_jaktim = next((p for p in podes_agg if "JAKARTA TIMUR" in p["kabkota"]), None)

    report = {
        "total_data_rows": len(data_records),
        "total_data_cols": len(schema),
        "total_podes_kabkota": len(podes_agg),
        "desil2_recovered_from_xlsx": desil2_recovered,
        "angkatan_kerja_gt_penduduk_outliers": ak_outliers,
        "topografi_sum_mismatch_count": len(topo_mismatches),
        "topografi_sum_mismatch_sample": topo_mismatches[:15],
        "spot_checks_pdf": spot_checks,
        "podes_jaktim_sample": {
            k: v for k, v in (podes_jaktim or {}).items()
            if k.startswith("pdf_") or k in ("prov", "kabkota", "jumlah_desa_podes")
        },
    }
    with open(os.path.join(OUT_DIR, "audit_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    parser = argparse.ArgumentParser(description="Streaming XLSX -> CSV/JSON converter")
    parser.add_argument("--raw-podes", action="store_true", help="Also export full village-level podes_ekonomi_raw.csv")
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    t0 = time.time()
    print(f"[1/5] Opening XLSX: {XLSX_PATH}")
    with zipfile.ZipFile(XLSX_PATH, "r") as zf:
        ss = load_shared_strings(zf)
        print(f"      Loaded {len(ss):,} shared strings in {time.time() - t0:.1f}s")

        t1 = time.time()
        n_ket = export_simple_sheet(zf, ss, "xl/worksheets/sheet1.xml", "keterangan")
        n_des = export_simple_sheet(zf, ss, "xl/worksheets/sheet3.xml", "design_variabel_web")
        print(f"[2/5] Exported Keterangan ({n_ket} rows) & Design Variabel Web ({n_des} rows) in {time.time() - t1:.1f}s")

        t2 = time.time()
        schema, data_records = export_data_sheet(zf, ss)
        print(f"[3/5] Exported DATA ({len(data_records)} kab/kota x {len(schema)} cols) in {time.time() - t2:.1f}s")

        t3 = time.time()
        n_villages, podes_agg = export_podes_ekonomi(zf, ss, export_raw_csv=args.raw_podes)
        print(f"[4/5] Aggregated podes_ekonomi ({n_villages:,} desa -> {len(podes_agg)} kab/kota) in {time.time() - t3:.1f}s")

        t4 = time.time()
        report = run_audit(schema, data_records, podes_agg)
        print(f"[5/5] Audit complete in {time.time() - t4:.1f}s (total: {time.time() - t0:.1f}s)")

    print("\n=== AUDIT HIGHLIGHTS ===")
    print("Desil 2 recovered (previously ###### in CSV):")
    for k, v in report["desil2_recovered_from_xlsx"].items():
        print(f"  - {k}: {v}")
    print(f"Angkatan Kerja > Penduduk outliers: {len(report['angkatan_kerja_gt_penduduk_outliers'])}")
    for o in report["angkatan_kerja_gt_penduduk_outliers"][:10]:
        print(f"  - {o['prov']} / {o['kabkota']}: Penduduk={o['penduduk_F']}, AK={o['angkatan_kerja_CK']}")
    print(f"Topografi sum mismatches (K+L+M+N != O): {report['topografi_sum_mismatch_count']}")
    print("PODES Jakarta Timur (Slide 5 check):", report["podes_jaktim_sample"])
    print(f"\nAll outputs saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
