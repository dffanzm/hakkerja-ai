"""Mesin Retrieval TF-IDF + Cosine Similarity atas korpus regulasi resmi Indonesia.

Menggabungkan:
1. 1.130 chunk pasal resmi hasil ekstraksi PDF pemerintah (data/processed/regulasi_chunks.json)
2. Ringkasan rumus & panduan cepat terkurasi (data/knowledge_base/regulasi_ketenagakerjaan.json)
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from src.config import CORPUS_CHUNKS_PATH, CORPUS_STATS_PATH, KNOWLEDGE_BASE_PATH

# Ekspansi singkatan/istilah umum ketenagakerjaan agar recall TF-IDF tinggi
QUERY_EXPANSIONS: Dict[str, str] = {
    "dplk": "dplk dana pensiun lembaga keuangan iuran pasti",
    "dppk": "dppk dana pensiun pemberi kerja",
    "jht": "jht jaminan hari tua",
    "jp": "jp jaminan pensiun",
    "jkk": "jkk jaminan kecelakaan kerja",
    "jkm": "jkm jaminan kematian",
    "jkp": "jkp jaminan kehilangan pekerjaan",
    "pkwt": "pkwt perjanjian kerja waktu tertentu uang kompensasi",
    "pkwtt": "pkwtt perjanjian kerja waktu tidak tertentu pemutusan hubungan kerja",
    "phk": "phk pemutusan hubungan kerja uang pesangon",
    "upmk": "upmk uang penghargaan masa kerja",
    "uph": "uph uang penggantian hak",
    "pph": "pph pajak penghasilan pasal 21 tarif final",
    "pajak": "pajak penghasilan pasal 21 tarif final",
    "anuitas": "anuitas pembayaran berkala sekaligus dua puluh persen",
    "resign": "mengundurkan diri kemauan sendiri uang pisah",
    "lembur": "waktu kerja lembur upah kerja lembur",
}

INDONESIAN_STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "pada", "untuk", "dengan", "atau", "adalah",
    "ini", "itu", "dalam", "sebagai", "oleh", "atas", "tentang", "bahwa", "agar",
    "serta", "jika", "bila", "saya", "anda", "kita", "kami", "apa", "bagaimana",
    "berapa", "apakah", "gimana", "kalau", "bisa", "dong", "ya", "nya", "nih",
}


def _expand_query(query: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    extra: List[str] = []
    for tok in tokens:
        if tok in QUERY_EXPANSIONS:
            extra.append(QUERY_EXPANSIONS[tok])
    if extra:
        return f"{query} {' '.join(extra)}"
    return query


@lru_cache(maxsize=1)
def load_corpus_stats() -> Dict[str, Any]:
    """Muat statistik EDA korpus PDF resmi."""
    if not CORPUS_STATS_PATH.exists():
        return {"total_pdf_documents": 0, "total_pages": 0, "total_chunks": 0, "documents": []}
    return json.loads(CORPUS_STATS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_knowledge_base() -> Dict[str, Any]:
    """Muat ringkasan rumus terkurasi."""
    if not KNOWLEDGE_BASE_PATH.exists():
        return {"metadata": {}, "documents": []}
    return json.loads(KNOWLEDGE_BASE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _build_corpus_tfidf_index() -> Tuple[List[Dict[str, Any]], Any, Any]:
    """Bangun matriks TF-IDF ter-cache untuk seluruh chunk pasal PDF resmi."""
    if not CORPUS_CHUNKS_PATH.exists():
        return [], None, None

    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer

    payload = json.loads(CORPUS_CHUNKS_PATH.read_text(encoding="utf-8"))
    chunks: List[Dict[str, Any]] = payload.get("chunks", [])
    if not chunks:
        return [], None, None

    corpus_texts = [
        f"{c.get('regulation_title', '')} {c.get('category', '')} {c.get('pasal', '')}\n{c.get('text', '')}"
        for c in chunks
    ]
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        max_df=0.92,
        dtype=np.float32,
        stop_words=list(INDONESIAN_STOPWORDS),
        token_pattern=r"(?u)\b[a-zA-Z0-9]{2,}\b",
    )
    matrix = vectorizer.fit_transform(corpus_texts)
    return chunks, vectorizer, matrix


def retrieve_official_passages(
    query: str,
    top_k: int = 4,
    min_score: float = 0.05,
) -> List[Dict[str, Any]]:
    """Ambil top-k kutipan pasal resmi paling relevan menggunakan TF-IDF + Cosine Similarity."""
    chunks, vectorizer, matrix = _build_corpus_tfidf_index()
    if not chunks or vectorizer is None or matrix is None or not query.strip():
        return []

    import numpy as np
    from sklearn.metrics.pairwise import cosine_similarity

    expanded = _expand_query(query)
    q_vec = vectorizer.transform([expanded])
    scores = cosine_similarity(q_vec, matrix).flatten()

    # Prioritaskan Batang Tubuh sedikit di atas Penjelasan, dan boost bila tahun/nomor peraturan disebut eksplisit
    year_mentions = set(re.findall(r"\b(1992|2009|2015|2021|2023|2025)\b", query))
    adjusted_scores: List[float] = []
    for i, s in enumerate(scores):
        mult = 1.08 if chunks[i].get("section") == "Batang Tubuh" else 0.94
        reg_id = chunks[i].get("regulation_id", "")
        if year_mentions and any(y in reg_id for y in year_mentions):
            mult *= 1.35
        adjusted_scores.append(float(s) * mult)
    adjusted = np.array(adjusted_scores)

    top_indices = np.argsort(adjusted)[::-1]
    results: List[Dict[str, Any]] = []
    for idx in top_indices:
        raw_score = float(scores[idx])
        if raw_score < min_score:
            break
        chunk = dict(chunks[idx])
        chunk["similarity_score"] = round(raw_score, 4)
        results.append(chunk)
        if len(results) >= top_k:
            break
    return results


def retrieve_summary_cards(query: str, top_k: int = 2) -> List[Dict[str, Any]]:
    """Ambil kartu ringkasan rumus terkurasi yang relevan untuk melengkapi teks pasal."""
    kb = load_knowledge_base()
    docs = kb.get("documents", [])
    if not docs or not query.strip():
        return []

    expanded_lower = _expand_query(query).lower()
    query_tokens = set(re.findall(r"[a-z0-9]+", expanded_lower))

    scored: List[Tuple[int, Dict[str, Any]]] = []
    for doc in docs:
        score = 0
        for kw in doc.get("keywords", []):
            if kw.lower() in expanded_lower:
                score += 4 if " " in kw else 3
        title_tokens = set(re.findall(r"[a-z0-9]+", doc.get("title", "").lower()))
        score += len(query_tokens & title_tokens) * 2
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [doc for _, doc in scored[:top_k]]


def retrieve_relevant_docs(query: str, top_k: int = 4) -> List[Dict[str, Any]]:
    """Wrapper utama RAG: mengembalikan kutipan pasal resmi (dengan skor TF-IDF)."""
    return retrieve_official_passages(query, top_k=top_k)


def format_context_for_prompt(
    official_passages: List[Dict[str, Any]],
    summary_cards: List[Dict[str, Any]] | None = None,
) -> str:
    """Format konteks gabungan (kutipan pasal resmi + ringkasan rumus) untuk prompt LLM."""
    blocks: List[str] = []

    if official_passages:
        blocks.append("[KUTIPAN NASKAH REGULASI RESMI — HASIL RETRIEVAL TF-IDF]")
        for idx, p in enumerate(official_passages, start=1):
            snippet = p.get("text", "")[:1400]
            blocks.append(
                f"[{idx}] {p.get('regulation_title', '')}\n"
                f"    Lokasi: {p.get('pasal', '')} ({p.get('section', '')}, Hal. {p.get('page', '?')}) | "
                f"Sumber: {p.get('source', '')} | Skor Kemiripan TF-IDF: {p.get('similarity_score', 0):.3f}\n"
                f"    Isi Pasal:\n{snippet}"
            )

    if summary_cards:
        blocks.append("[RINGKASAN RUMUS & KONTEKS PRAKTIS TERKURASI]")
        for card in summary_cards:
            rules = "\n".join(f"  - {r}" for r in card.get("key_rules", []))
            blocks.append(
                f"- {card.get('title', '')} ({', '.join(card.get('regulations', []))})\n"
                f"  Rumus: {card.get('formula', '')}\n"
                f"{rules}"
            )

    return "\n\n".join(blocks)
