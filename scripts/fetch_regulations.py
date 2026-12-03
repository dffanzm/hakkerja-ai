"""Pipeline unduh dokumen regulasi resmi ketenagakerjaan Indonesia (JDIH BPK & OJK).

Mengunduh naskah resmi PDF ke data/raw_regulations/ dan mencatat manifest sumber data
ke data/raw_regulations/manifest.json untuk dokumentasi CRISP-DM (Data Understanding).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw_regulations"
MANIFEST_PATH = RAW_DIR / "manifest.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

REGULATIONS: List[Dict[str, str]] = [
    {
        "id": "pp_35_2021",
        "filename": "PP_35_2021_PKWT_Lembur_PHK.pdf",
        "title": "PP Nomor 35 Tahun 2021 — PKWT, Alih Daya, Waktu Kerja & Istirahat, dan PHK",
        "category": "Pesangon, PKWT & Lembur",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/161904/pp-no-35-tahun-2021",
    },
    {
        "id": "pp_45_2015",
        "filename": "PP_45_2015_Jaminan_Pensiun.pdf",
        "title": "PP Nomor 45 Tahun 2015 — Penyelenggaraan Program Jaminan Pensiun (JP)",
        "category": "BPJS TK — Jaminan Pensiun",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/5613/pp-no-45-tahun-2015",
    },
    {
        "id": "pp_46_2015",
        "filename": "PP_46_2015_Jaminan_Hari_Tua.pdf",
        "title": "PP Nomor 46 Tahun 2015 — Penyelenggaraan Program Jaminan Hari Tua (JHT)",
        "category": "BPJS TK — Jaminan Hari Tua",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/5614/pp-no-46-tahun-2015",
    },
    {
        "id": "pp_60_2015",
        "filename": "PP_60_2015_Perubahan_JHT.pdf",
        "title": "PP Nomor 60 Tahun 2015 — Perubahan PP 46/2015 tentang Jaminan Hari Tua",
        "category": "BPJS TK — Jaminan Hari Tua",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/5634/pp-no-60-tahun-2015",
    },
    {
        "id": "pp_44_2015",
        "filename": "PP_44_2015_JKK_JKM.pdf",
        "title": "PP Nomor 44 Tahun 2015 — Penyelenggaraan Program JKK dan JKM",
        "category": "BPJS TK — JKK & JKM",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/5612/pp-no-44-tahun-2015",
    },
    {
        "id": "pp_37_2021",
        "filename": "PP_37_2021_Jaminan_Kehilangan_Pekerjaan.pdf",
        "title": "PP Nomor 37 Tahun 2021 — Penyelenggaraan Program Jaminan Kehilangan Pekerjaan (JKP)",
        "category": "BPJS TK — JKP",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/161919/pp-no-37-tahun-2021",
    },
    {
        "id": "pp_6_2025",
        "filename": "PP_6_2025_Perubahan_JKP.pdf",
        "title": "PP Nomor 6 Tahun 2025 — Perubahan PP 37/2021 tentang Program JKP",
        "category": "BPJS TK — JKP",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/314623/pp-no-6-tahun-2025",
    },
    {
        "id": "pp_68_2009",
        "filename": "PP_68_2009_PPh21_Pesangon_Pensiun_JHT.pdf",
        "title": "PP Nomor 68 Tahun 2009 — Tarif PPh 21 Final Pesangon, Manfaat Pensiun, THT, dan JHT",
        "category": "Pajak Pesangon, DPLK & JHT",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/4994/pp-no-68-tahun-2009",
    },
    {
        "id": "uu_11_1992",
        "filename": "UU_11_1992_Dana_Pensiun.pdf",
        "title": "UU Nomor 11 Tahun 1992 — Dana Pensiun (DPLK & DPPK)",
        "category": "DPLK & Dana Pensiun",
        "source": "JDIH BPK RI",
        "detail_url": "https://peraturan.bpk.go.id/Details/46603/uu-no-11-tahun-1992",
    },
    {
        "id": "pojk_27_2023",
        "filename": "POJK_27_2023_Dana_Pensiun.pdf",
        "title": "POJK Nomor 27 Tahun 2023 — Penyelenggaraan Usaha Dana Pensiun",
        "category": "DPLK & Dana Pensiun",
        "source": "OJK RI",
        "ojk_page_url": "https://ojk.go.id/id/regulasi/Pages/Penyelenggaraan-Usaha-Dana-Pensiun.aspx",
    },
]


def _extract_bpk_pdf_url(session: requests.Session, detail_url: str) -> Optional[str]:
    resp = session.get(detail_url, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/Download/" in href and href.lower().endswith(".pdf"):
            return urljoin("https://peraturan.bpk.go.id", href)
    match = re.search(r'(/Download/\d+/[^"\'\s<>]+\.pdf)', resp.text, re.IGNORECASE)
    if match:
        return urljoin("https://peraturan.bpk.go.id", match.group(1))
    return None


def _extract_ojk_pdf_url(session: requests.Session, page_url: str) -> Optional[str]:
    resp = session.get(page_url, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    candidates: List[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.lower().endswith(".pdf"):
            full = urljoin(page_url, href)
            candidates.append(full)
    # Prioritaskan salinan POJK 27/2023 (bukan sekadar abstrak/FAQ)
    for url in candidates:
        low = url.lower()
        if "pojk" in low and "27" in low and "abstrak" not in low and "faq" not in low:
            return url
    for url in candidates:
        if "27" in url.lower() and "faq" not in url.lower():
            return url
    return candidates[0] if candidates else None


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # Bersihkan PDF lama agar selalu sinkron dengan manifest
    for old_pdf in RAW_DIR.glob("*.pdf"):
        old_pdf.unlink()

    session = requests.Session()
    session.headers.update(HEADERS)

    manifest_items: List[Dict[str, object]] = []

    for reg in REGULATIONS:
        reg_id = reg["id"]
        out_path = RAW_DIR / reg["filename"]
        print(f"\n[{reg_id}] {reg['title']}")

        try:
            detail_url = reg.get("detail_url") or reg.get("ojk_page_url", "")
            if reg.get("detail_url"):
                pdf_url = _extract_bpk_pdf_url(session, reg["detail_url"])
            else:
                pdf_url = _extract_ojk_pdf_url(session, reg["ojk_page_url"])

            if not pdf_url:
                print(f"  WARN: Tautan PDF tidak ditemukan di {detail_url}")
                continue

            print(f"  PDF URL: {pdf_url}")
            pdf_resp = session.get(pdf_url, timeout=60)
            pdf_resp.raise_for_status()

            content = pdf_resp.content
            if not content.startswith(b"%PDF"):
                print(f"  WARN: Respons bukan PDF valid (awal: {content[:40]!r})")
                continue

            out_path.write_bytes(content)
            size_kb = round(len(content) / 1024, 1)
            print(f"  OK: Tersimpan {out_path.name} ({size_kb} KB)")

            manifest_items.append(
                {
                    "id": reg_id,
                    "title": reg["title"],
                    "category": reg["category"],
                    "source": reg["source"],
                    "filename": reg["filename"],
                    "detail_url": detail_url,
                    "pdf_url": pdf_url,
                    "size_bytes": len(content),
                    "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                }
            )
        except Exception as exc:
            print(f"  ERROR: Gagal mengunduh {reg_id}: {exc}")

    manifest = {
        "description": "Manifest naskah resmi regulasi ketenagakerjaan & dana pensiun Indonesia",
        "total_documents": len(manifest_items),
        "documents": manifest_items,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSelesai! Total dokumen PDF resmi terunduh: {len(manifest_items)}/{len(REGULATIONS)}")


if __name__ == "__main__":
    main()
