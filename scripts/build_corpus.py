"""Pipeline ekstraksi teks & chunking naskah PDF regulasi resmi per Pasal / halaman.

Input  : data/raw_regulations/manifest.json + *.pdf
Output :
  - data/processed/regulasi_chunks.json  (korpus teks siap indeks TF-IDF RAG)
  - data/processed/corpus_stats.json     (ringkasan EDA korpus untuk dokumentasi CRISP-DM)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw_regulations"
MANIFEST_PATH = RAW_DIR / "manifest.json"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
CHUNKS_PATH = PROCESSED_DIR / "regulasi_chunks.json"
STATS_PATH = PROCESSED_DIR / "corpus_stats.json"

# Regex deteksi header pasal resmi di dokumen hukum Indonesia ("Pasal 15", "Pasal 40A", dst.)
PASAL_PATTERN = re.compile(r"(?m)^\s*(Pasal\s+\d+[A-Z]?)\s*$")


def _clean_text(text: str) -> str:
    """Bersihkan artefak OCR/header/footer umum dari naskah PDF JDIH/OJK."""
    # Hilangkan baris penomoran halaman & watermark portal
    text = re.sub(r"(?i)www\.peraturan\.go\.id|jdih\.bpk\.go\.id|peraturan\.bpk\.go\.id", "", text)
    text = re.sub(r"(?m)^\s*-\s*\d+\s*-\s*$", "", text)
    text = re.sub(r"(?m)^\s*SK\s+No\s+\d+\s*[A-Z]?\s*$", "", text)
    text = re.sub(r"(?m)^\s*PRESIDEN\s+REPUBLIK\s+INDONESIA\s*$", "", text)
    # Normalisasi spasi berlebih
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pages(pdf_path: Path) -> List[Dict[str, Any]]:
    reader = PdfReader(str(pdf_path))
    pages: List[Dict[str, Any]] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        cleaned = _clean_text(raw)
        pages.append({"page": idx, "text": cleaned, "char_count": len(cleaned)})
    return pages


def _is_meaningful_chunk(pasal_label: str, text: str) -> bool:
    """Buang chunk kosong/boilerplate seperti 'Pasal 5 Cukup jelas.'."""
    body = re.sub(r"(?i)^\s*Pasal\s+\d+[A-Z]?\s*", "", text).strip()
    body_norm = re.sub(r"[^a-zA-Z0-9]+", " ", body).strip().lower()
    if not body_norm or body_norm == "cukup jelas":
        return False
    if len(body_norm) < 45:
        return False
    return True


def _split_into_chunks(
    doc_meta: Dict[str, Any],
    pages: List[Dict[str, Any]],
    max_chunk_chars: int = 1800,
) -> List[Dict[str, Any]]:
    """Pecah teks regulasi berdasarkan batas Pasal, dengan fallback berbasis halaman."""
    # Gabungkan teks seluruh halaman sambil menandai penanda halaman [HALAMAN X]
    page_markers: List[tuple[int, int]] = []  # (char_offset, page_num)
    full_parts: List[str] = []
    offset = 0
    for p in pages:
        if not p["text"]:
            continue
        page_markers.append((offset, p["page"]))
        full_parts.append(p["text"])
        offset += len(p["text"]) + 2  # + "\n\n"

    full_text = "\n\n".join(full_parts)
    if len(full_text) < 100:
        return []

    def _page_for_offset(pos: int) -> int:
        current_page = 1
        for marker_offset, pnum in page_markers:
            if marker_offset <= pos:
                current_page = pnum
            else:
                break
        return current_page

    matches = list(PASAL_PATTERN.finditer(full_text))
    chunks: List[Dict[str, Any]] = []

    if len(matches) >= 2:
        # Pisahkan bagian batang tubuh vs penjelasan jika ada
        for idx, m in enumerate(matches):
            start = m.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
            pasal_label = re.sub(r"\s+", " ", m.group(1).strip())
            segment = full_text[start:end].strip()
            page_num = _page_for_offset(start)

            # Deteksi apakah bagian ini termasuk "PENJELASAN"
            before_text = full_text[max(0, start - 1200) : start]
            is_penjelasan = "PENJELASAN" in before_text.upper() or (
                len(chunks) > 0 and chunks[-1].get("section") == "Penjelasan"
            )
            section = "Penjelasan" if is_penjelasan else "Batang Tubuh"

            # Jika pasal sangat panjang, potong jadi sub-chunk yang nyaman untuk konteks LLM
            if not _is_meaningful_chunk(pasal_label, segment):
                continue

            if len(segment) <= max_chunk_chars:
                chunks.append(
                    {
                        "chunk_id": f"{doc_meta['id']}_{len(chunks) + 1:04d}",
                        "regulation_id": doc_meta["id"],
                        "regulation_title": doc_meta["title"],
                        "category": doc_meta["category"],
                        "source": doc_meta["source"],
                        "detail_url": doc_meta["detail_url"],
                        "section": section,
                        "pasal": pasal_label,
                        "page": page_num,
                        "text": segment,
                    }
                )
            else:
                paragraphs = segment.split("\n\n")
                buf = ""
                part_no = 1
                for para in paragraphs:
                    if len(buf) + len(para) + 2 > max_chunk_chars and buf:
                        chunks.append(
                            {
                                "chunk_id": f"{doc_meta['id']}_{len(chunks) + 1:04d}",
                                "regulation_id": doc_meta["id"],
                                "regulation_title": doc_meta["title"],
                                "category": doc_meta["category"],
                                "source": doc_meta["source"],
                                "detail_url": doc_meta["detail_url"],
                                "section": section,
                                "pasal": f"{pasal_label} (bag. {part_no})",
                                "page": page_num,
                                "text": buf.strip(),
                            }
                        )
                        buf = f"{pasal_label} (lanjutan)\n{para}"
                        part_no += 1
                    else:
                        buf = f"{buf}\n\n{para}" if buf else para
                if buf.strip():
                    chunks.append(
                        {
                            "chunk_id": f"{doc_meta['id']}_{len(chunks) + 1:04d}",
                            "regulation_id": doc_meta["id"],
                            "regulation_title": doc_meta["title"],
                            "category": doc_meta["category"],
                            "source": doc_meta["source"],
                            "detail_url": doc_meta["detail_url"],
                            "section": section,
                            "pasal": f"{pasal_label} (bag. {part_no})" if part_no > 1 else pasal_label,
                            "page": page_num,
                            "text": buf.strip(),
                        }
                    )
    else:
        # Fallback: chunk per halaman
        for p in pages:
            if len(p["text"]) < 80:
                continue
            chunks.append(
                {
                    "chunk_id": f"{doc_meta['id']}_p{p['page']:03d}",
                    "regulation_id": doc_meta["id"],
                    "regulation_title": doc_meta["title"],
                    "category": doc_meta["category"],
                    "source": doc_meta["source"],
                    "detail_url": doc_meta["detail_url"],
                    "section": "Dokumen",
                    "pasal": f"Halaman {p['page']}",
                    "page": p["page"],
                    "text": p["text"][:max_chunk_chars],
                }
            )

    return chunks


def main() -> None:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(
            f"Manifest tidak ditemukan di {MANIFEST_PATH}. Jalankan scripts/fetch_regulations.py terlebih dahulu."
        )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    all_chunks: List[Dict[str, Any]] = []
    doc_stats: List[Dict[str, Any]] = []

    for doc in manifest.get("documents", []):
        pdf_path = RAW_DIR / doc["filename"]
        if not pdf_path.exists():
            print(f"SKIP: {pdf_path.name} tidak ditemukan.")
            continue

        pages = _extract_pages(pdf_path)
        total_chars = sum(p["char_count"] for p in pages)
        non_empty_pages = sum(1 for p in pages if p["char_count"] >= 50)
        chunks = _split_into_chunks(doc, pages)

        all_chunks.extend(chunks)
        stat = {
            "id": doc["id"],
            "title": doc["title"],
            "category": doc["category"],
            "source": doc["source"],
            "filename": doc["filename"],
            "total_pages": len(pages),
            "extracted_text_pages": non_empty_pages,
            "total_characters": total_chars,
            "total_chunks": len(chunks),
            "is_scanned_pdf": total_chars < 500,
        }
        doc_stats.append(stat)
        status = "SCANNED/LOW-TEXT" if stat["is_scanned_pdf"] else "OK"
        print(
            f"[{doc['id']}] {len(pages)} hal | {total_chars:,} kar | "
            f"{len(chunks)} chunks | {status}"
        )

    corpus_payload = {
        "total_documents": len(doc_stats),
        "total_chunks": len(all_chunks),
        "chunks": all_chunks,
    }
    CHUNKS_PATH.write_text(json.dumps(corpus_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    stats_payload = {
        "total_pdf_documents": len(doc_stats),
        "total_pages": sum(d["total_pages"] for d in doc_stats),
        "total_chunks": len(all_chunks),
        "total_characters": sum(d["total_characters"] for d in doc_stats),
        "documents": doc_stats,
    }
    STATS_PATH.write_text(json.dumps(stats_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nKorpus tersimpan di: {CHUNKS_PATH}")
    print(f"Statistik EDA korpus tersimpan di: {STATS_PATH}")
    print(f"Total chunks siap RAG: {len(all_chunks)}")


if __name__ == "__main__":
    main()
