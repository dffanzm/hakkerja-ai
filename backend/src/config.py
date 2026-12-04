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

# Konfigurasi Multi-Provider LLM
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
NVIDIA_CHAT_MODEL = os.getenv("NVIDIA_CHAT_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
NVIDIA_VISION_MODEL = os.getenv("NVIDIA_VISION_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEFAULT_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.3"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))

# Acuan batas upah maksimal perhitungan JP BPJS TK (diperbarui berkala oleh BPJS TK)
DEFAULT_BPJS_JP_WAGE_CAP = 10_547_400


def _read_secret_or_env(*names: str) -> str | None:
    """Ambil nilai key dari environment variable (.env) atau Streamlit Secrets."""
    for name in names:
        val = os.getenv(name)
        if val and not str(val).startswith("your_"):
            return str(val).strip()
    try:
        import streamlit as st

        for name in names:
            val = st.secrets.get(name)
            if val and not str(val).startswith("your_"):
                return str(val).strip()
    except Exception:
        pass
    return None


def get_gemini_api_keys() -> list[str]:
    """Ambil semua API key Google Gemini yang tersedia (untuk rotasi/fallback)."""
    raw_values: list[str] = []
    for name in ("GEMINI_API_KEYS", "GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY_2", "GEMINI_API_KEY_2"):
        val = _read_secret_or_env(name)
        if not val:
            continue
        if name == "GEMINI_API_KEYS":
            raw_values.extend(part.strip() for part in val.split(",") if part.strip())
        else:
            raw_values.append(val)

    unique_keys: list[str] = []
    for key in raw_values:
        if key and not key.startswith("your_") and key not in unique_keys:
            unique_keys.append(key)
    return unique_keys


def get_api_key() -> str | None:
    """Ambil API key Google Gemini utama."""
    keys = get_gemini_api_keys()
    return keys[0] if keys else None


def get_nvidia_api_key() -> str | None:
    """Ambil API key NVIDIA NIM."""
    return _read_secret_or_env("NVIDIA_API_KEY")


def get_deepseek_api_key() -> str | None:
    """Ambil API key DeepSeek."""
    return _read_secret_or_env("DEEPSEEK_API_KEY")
