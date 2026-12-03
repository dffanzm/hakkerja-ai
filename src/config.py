"""Konfigurasi terpusat untuk aplikasi Konsultan AI Hak Kepegawaian."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_REGULATIONS_DIR = DATA_DIR / "raw_regulations"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
CORPUS_CHUNKS_PATH = PROCESSED_DATA_DIR / "regulasi_chunks.json"
CORPUS_STATS_PATH = PROCESSED_DATA_DIR / "corpus_stats.json"
KNOWLEDGE_BASE_PATH = DATA_DIR / "knowledge_base" / "regulasi_ketenagakerjaan.json"
SAMPLE_PAYROLL_CSV_PATH = DATA_DIR / "sample_payroll_audit.csv"
ASSETS_DIR = BASE_DIR / "assets"
SAMPLE_SLIP_PATH = ASSETS_DIR / "sample_slip_pkwt.png"

# Muat file .env dari root project
load_dotenv(BASE_DIR / ".env")

APP_NAME = "HakKerja AI"
APP_SUBTITLE = "Konsultan AI Hak Kepegawaian: DPLK, Dana Pensiun, BPJS TK & Pesangon"

# Konfigurasi LLM (temperature rendah agar akurat untuk regulasi & hitungan finansial)
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
DEFAULT_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.3"))

# Acuan batas upah maksimal perhitungan JP BPJS TK (diperbarui berkala oleh BPJS TK)
DEFAULT_BPJS_JP_WAGE_CAP = 10_547_400


def get_api_key() -> str | None:
    """Ambil API key Gemini dari environment variable (.env) atau Streamlit Secrets."""
    key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        try:
            import streamlit as st

            key = st.secrets.get("GOOGLE_API_KEY") or st.secrets.get("GEMINI_API_KEY")
        except Exception:
            key = None
    if key and not str(key).startswith("your_"):
        return str(key).strip()
    return None
