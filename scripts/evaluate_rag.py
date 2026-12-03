"""Evaluasi retrieval TF-IDF + Cosine Similarity atas korpus regulasi resmi."""

from __future__ import annotations

import glob
import py_compile
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.knowledge import load_corpus_stats, retrieve_official_passages  # noqa: E402

TEST_QUERIES = [
    ("dplk_anuitas", "pojk_27_2023", "Bagaimana aturan pencairan manfaat pensiun DPLK 20% sekaligus dan anuitas?"),
    ("pph21_pesangon_pensiun", "pp_68_2009", "Berapa tarif pajak PPh 21 final atas uang pesangon dan manfaat pensiun sekaligus?"),
    ("bpjs_jht_jp", "pp_45_2015", "Berapa persentase iuran Jaminan Pensiun BPJS Ketenagakerjaan?"),
    ("kompensasi_pkwt", "pp_35_2021", "Bagaimana rumus uang kompensasi pekerja kontrak PKWT dan uang pesangon PHK?"),
    ("jkp_2025", "pp_6_2025", "Apa perubahan manfaat uang tunai JKP terbaru tahun 2025?"),
]


def main() -> None:
    for path in ["app.py"] + glob.glob("src/*.py") + glob.glob("scripts/*.py"):
        py_compile.compile(path, doraise=True)

    stats = load_corpus_stats()
    print(
        f"Korpus Resmi: {stats['total_pdf_documents']} PDF | "
        f"{stats['total_pages']} halaman | {stats['total_chunks']} chunks pasal\n"
    )

    hits_at_3 = 0
    for name, expected_reg, query in TEST_QUERIES:
        results = retrieve_official_passages(query, top_k=3)
        matched = any(r["regulation_id"] == expected_reg for r in results)
        hits_at_3 += int(matched)
        status = "PASS" if matched else "MISS"
        print(f"[{status}] {name} (target: {expected_reg})")
        print(f"  Q: {query}")
        for r in results:
            snippet = r["text"][:100].replace("\n", " ")
            print(f"    - ({r['similarity_score']:.3f}) {r['regulation_id']} | {r['pasal']} Hal.{r['page']}: {snippet}...")
        print()

    recall_at_3 = hits_at_3 / len(TEST_QUERIES) * 100
    print(f"Retrieval Hit@3: {hits_at_3}/{len(TEST_QUERIES)} ({recall_at_3:.1f}%)")


if __name__ == "__main__":
    main()
