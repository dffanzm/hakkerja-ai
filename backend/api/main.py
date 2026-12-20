"""FastAPI REST API untuk HakKerja AI — Konsultan & Analitik Hak Kepegawaian Indonesia.

Jalankan lokal:
    uvicorn api.main:app --reload --port 8000
Swagger Docs:
    http://localhost:8000/docs
"""

from __future__ import annotations

import io
import math
import os
import re
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.calculators import (
    JKK_RISK_TIERS,
    PHK_REASONS,
    calculate_bpjs_tk,
    calculate_pesangon,
    calculate_pkwt_compensation,
)
from src.config import (
    APP_NAME,
    APP_SUBTITLE,
    DEEPSEEK_MODEL,
    DEFAULT_BPJS_JP_WAGE_CAP,
    DEFAULT_MODEL,
    SAMPLE_PAYROLL_CSV_PATH,
    get_api_key,
    get_deepseek_api_key,
    get_nvidia_api_key,
)
from src.knowledge import load_corpus_stats
from src.prompts import SUGGESTED_PROMPTS

if TYPE_CHECKING:
    import pandas as pd

_PROVIDER_LABELS: Dict[str, str] = {
    "auto": "Auto (Gemini → NVIDIA → DeepSeek)",
    "gemini": f"Google Gemini ({DEFAULT_MODEL})",
    "nvidia": "NVIDIA NIM (Nemotron 3.5)",
    "deepseek": f"DeepSeek ({DEEPSEEK_MODEL})",
}

_DPLK_PROFILE_LABELS = [
    "Konservatif (Pasar Uang — ~5,0% ± 1,5%)",
    "Moderat (Pendapatan Tetap/Campuran — ~7,0% ± 5,5%)",
    "Agresif (Saham — ~9,5% ± 12,0%)",
]

app = FastAPI(
    title=f"{APP_NAME} API",
    description=APP_SUBTITLE,
    version="1.0.0",
)

_default_origins = [
    "https://hakkerja-ai.1slabs.my.id",
    "https://www.hakkerja-ai.1slabs.my.id",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
]
_env_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_env_origins or _default_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _parse_money(value: Any, default: float = 0.0) -> float:
    """Parse numeric or Indonesian currency strings like 'Rp7.500.000' safely."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else default
    cleaned = re.sub(r"[^\d,.\-]", "", str(value).strip())
    if not cleaned:
        return default
    if cleaned.count(".") > 1 or ("," not in cleaned and re.search(r"\.\d{3}$", cleaned)):
        cleaned = cleaned.replace(".", "")
    cleaned = cleaned.replace(",", ".")
    try:
        parsed = float(cleaned)
        return parsed if math.isfinite(parsed) else default
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class ChatHistoryItem(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    text: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    history: List[ChatHistoryItem] = Field(default_factory=list)
    provider: str = Field(default="auto")


class MonteCarloRequest(BaseModel):
    saldo_awal: float = Field(default=10_000_000, ge=0)
    iuran_pekerja_bulanan: float = Field(default=250_000, ge=0)
    iuran_perusahaan_bulanan: float = Field(default=250_000, ge=0)
    lama_tahun: int = Field(default=20, ge=1, le=45)
    profil_risiko: str = Field(default="moderat")
    inflasi_tahunan_pct: float = Field(default=3.5, ge=0.0, le=15.0)
    target_dana: float = Field(default=300_000_000, ge=0)
    n_simulations: int = Field(default=1000, ge=100, le=5000)


class BpjsTkRequest(BaseModel):
    upah_tetap: float = Field(..., ge=0)
    jkk_rate: float = Field(default=0.0024, ge=0.0, le=0.05)
    ikut_jp: bool = True
    jp_wage_cap: float = Field(default=DEFAULT_BPJS_JP_WAGE_CAP, ge=0)


class PesangonRequest(BaseModel):
    upah_tetap: float = Field(..., ge=0)
    masa_kerja_tahun: float = Field(..., ge=0, le=50)
    alasan_phk: str = Field(default="Efisiensi untuk Mencegah Kerugian")
    nominal_uph: float = Field(default=0.0, ge=0)


class PkwtRequest(BaseModel):
    upah_pokok: float = Field(..., ge=0)
    tunjangan_tetap: float = Field(default=0.0, ge=0)
    masa_kerja_bulan: int = Field(default=12, ge=1, le=120)
    nominal_transfer: float = Field(default=0.0, ge=0)


# ---------------------------------------------------------------------------
# Health & Metadata
# ---------------------------------------------------------------------------

@app.get("/")
async def root_info() -> Dict[str, Any]:
    return {
        "app": APP_NAME,
        "status": "running",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
async def health_check() -> Dict[str, Any]:
    stats = load_corpus_stats()
    return {
        "status": "ok",
        "app": APP_NAME,
        "providers": {
            "gemini": bool(get_api_key()),
            "nvidia": bool(get_nvidia_api_key()),
            "deepseek": bool(get_deepseek_api_key()),
        },
        "provider_labels": _PROVIDER_LABELS,
        "corpus": {
            "total_pdf_documents": stats.get("total_pdf_documents", 0),
            "total_pages": stats.get("total_pages", 0),
            "total_chunks": stats.get("total_chunks", 0),
        },
        "suggested_prompts": SUGGESTED_PROMPTS,
        "phk_reasons": list(PHK_REASONS.keys()),
        "jkk_tiers": JKK_RISK_TIERS,
        "dplk_risk_profiles": _DPLK_PROFILE_LABELS,
    }


# ---------------------------------------------------------------------------
# Jalur 1: Konsultasi AI + TF-IDF RAG + Tool Calling
# ---------------------------------------------------------------------------

@app.post("/api/chat")
async def chat_endpoint(payload: ChatRequest) -> Dict[str, Any]:
    from src.llm_service import generate_chat_reply

    history = [{"role": item.role, "text": item.text} for item in payload.history]
    history.append({"role": "user", "text": payload.message})

    try:
        reply, refs, tools_used, provider_used = generate_chat_reply(
            chat_history=history,
            latest_query=payload.message,
            provider=payload.provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    citations = [
        {
            "regulation_id": d.get("regulation_id", ""),
            "regulation_title": d.get("regulation_title", ""),
            "pasal": d.get("pasal", ""),
            "section": d.get("section", ""),
            "page": d.get("page"),
            "similarity_score": d.get("similarity_score", 0.0),
            "detail_url": d.get("detail_url", ""),
        }
        for d in refs
    ]
    return {
        "reply": reply,
        "provider_used": provider_used,
        "tools_used": tools_used,
        "citations": citations,
    }


# ---------------------------------------------------------------------------
# Jalur 2: Ekstraksi Slip Gaji (OCR JSON) & Kalkulator + Monte Carlo
# ---------------------------------------------------------------------------

@app.post("/api/slip/extract")
async def extract_slip_endpoint(
    file: UploadFile = File(...),
    provider: str = Form(default="auto"),
) -> Dict[str, Any]:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Berkas yang diunggah kosong.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran berkas maksimal 10 MB.")

    attached = {
        "name": file.filename or "slip",
        "bytes": raw_bytes,
        "mime": file.content_type or "application/octet-stream",
    }
    try:
        from src.llm_service import extract_slip_data

        slip_data, provider_used = extract_slip_data(attached, provider=provider)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    upah_pokok = max(0.0, _parse_money(slip_data.get("upah_pokok"), 0.0))
    tunj_tetap = max(0.0, _parse_money(slip_data.get("tunjangan_tetap"), 0.0))
    upah_tetap = upah_pokok + tunj_tetap
    masa_bln = max(1, int(round(_parse_money(slip_data.get("masa_kerja_bulan"), 12.0))))
    pot_bpjs = max(0.0, _parse_money(slip_data.get("potongan_bpjs_tk_di_slip"), 0.0))
    komp_dibayar = max(0.0, _parse_money(slip_data.get("nominal_kompensasi_dibayar"), 0.0))
    slip_data["upah_pokok"] = round(upah_pokok)
    slip_data["tunjangan_tetap"] = round(tunj_tetap)
    slip_data["tunjangan_tidak_tetap"] = round(max(0.0, _parse_money(slip_data.get("tunjangan_tidak_tetap"), 0.0)))
    slip_data["masa_kerja_bulan"] = masa_bln
    slip_data["potongan_bpjs_tk_di_slip"] = round(pot_bpjs)
    slip_data["iuran_dplk_bulanan"] = round(max(0.0, _parse_money(slip_data.get("iuran_dplk_bulanan"), 0.0)))
    slip_data["nominal_kompensasi_dibayar"] = round(komp_dibayar)

    bpjs_check = calculate_bpjs_tk(upah_tetap=upah_tetap)
    pkwt_check = calculate_pkwt_compensation(
        upah_pokok=upah_pokok,
        tunjangan_tetap=tunj_tetap,
        masa_kerja_bulan=max(1, masa_bln),
    )

    return {
        "provider_used": provider_used,
        "extracted": slip_data,
        "deterministic_audit": {
            "upah_tetap": upah_tetap,
            "bpjs_potongan_seharusnya": round(bpjs_check.total_potongan_pekerja_bulanan),
            "bpjs_selisih": round(pot_bpjs - bpjs_check.total_potongan_pekerja_bulanan) if pot_bpjs > 0 else 0,
            "pkwt_kompensasi_seharusnya": round(pkwt_check.uang_kompensasi),
            "pkwt_selisih": round(komp_dibayar - pkwt_check.uang_kompensasi) if komp_dibayar > 0 else 0,
        },
    }


@app.post("/api/calculators/monte-carlo")
async def monte_carlo_endpoint(payload: MonteCarloRequest) -> Dict[str, Any]:
    from src.analytics import run_dplk_monte_carlo

    prof_low = payload.profil_risiko.lower()
    if "konservatif" in prof_low or "pasar uang" in prof_low:
        mean_ret, vol = 0.050, 0.015
    elif "agresif" in prof_low or "saham" in prof_low:
        mean_ret, vol = 0.095, 0.120
    else:
        mean_ret, vol = 0.070, 0.055

    res = run_dplk_monte_carlo(
        saldo_awal=payload.saldo_awal,
        iuran_pekerja_bulanan=payload.iuran_pekerja_bulanan,
        iuran_perusahaan_bulanan=payload.iuran_perusahaan_bulanan,
        lama_tahun=payload.lama_tahun,
        mean_return=mean_ret,
        volatility=vol,
        inflasi_tahunan=payload.inflasi_tahunan_pct / 100.0,
        target_dana=payload.target_dana,
        n_simulations=payload.n_simulations,
    )
    return {
        "n_simulations": res.n_simulations,
        "lama_tahun": res.lama_tahun,
        "total_pokok_setoran": round(res.total_pokok_setoran),
        "p10_nominal": round(res.p10_nominal),
        "p50_nominal": round(res.p50_nominal),
        "p90_nominal": round(res.p90_nominal),
        "p10_riil": round(res.p10_riil),
        "p50_riil": round(res.p50_riil),
        "p90_riil": round(res.p90_riil),
        "probabilitas_capai_target_pct": round(res.probabilitas_capai_target_pct, 2),
        "pph21_p50": round(res.pph21_p50),
        "p50_neto_lumpsum": round(res.p50_neto_lumpsum),
        "wajib_anuitas_p50": res.wajib_anuitas_p50,
        "yearly_percentiles": res.yearly_percentiles.to_dict(orient="records"),
    }


@app.post("/api/calculators/bpjs-tk")
async def bpjs_tk_endpoint(payload: BpjsTkRequest) -> Dict[str, Any]:
    res = calculate_bpjs_tk(
        upah_tetap=payload.upah_tetap,
        jkk_rate=payload.jkk_rate,
        ikut_jp=payload.ikut_jp,
        jp_wage_cap=payload.jp_wage_cap,
    )
    return {
        "upah_dasar": round(res.upah_dasar),
        "upah_dasar_jp": round(res.upah_dasar_jp),
        "jht_perusahaan": round(res.jht_perusahaan),
        "jht_pekerja": round(res.jht_pekerja),
        "jp_perusahaan": round(res.jp_perusahaan),
        "jp_pekerja": round(res.jp_pekerja),
        "jkk_perusahaan": round(res.jkk_perusahaan),
        "jkm_perusahaan": round(res.jkm_perusahaan),
        "total_potongan_pekerja_bulanan": round(res.total_potongan_pekerja_bulanan),
        "total_tanggungan_perusahaan_bulanan": round(res.total_tanggungan_perusahaan_bulanan),
        "akumulasi_jht_tahunan_pokok": round(res.akumulasi_jht_tahunan_pokok),
    }


@app.post("/api/calculators/pesangon")
async def pesangon_endpoint(payload: PesangonRequest) -> Dict[str, Any]:
    if payload.alasan_phk not in PHK_REASONS:
        raise HTTPException(
            status_code=400,
            detail=f"Alasan PHK tidak valid. Pilihan: {list(PHK_REASONS.keys())}",
        )
    res = calculate_pesangon(
        upah_tetap=payload.upah_tetap,
        masa_kerja_tahun=payload.masa_kerja_tahun,
        alasan_phk=payload.alasan_phk,
        nominal_uph=payload.nominal_uph,
    )
    return {
        "alasan_phk": res.alasan_phk,
        "dasar_hukum": res.dasar_hukum,
        "bulan_up_dasar": res.bulan_up_dasar,
        "bulan_upmk_dasar": res.bulan_upmk_dasar,
        "pengali_up": res.pengali_up,
        "pengali_upmk": res.pengali_upmk,
        "nominal_up": round(res.nominal_up),
        "nominal_upmk": round(res.nominal_upmk),
        "nominal_uph": round(res.nominal_uph),
        "total_bruto": round(res.total_bruto),
        "estimasi_pph21": round(res.estimasi_pph21),
        "total_neto": round(res.total_neto),
    }


@app.post("/api/calculators/pkwt")
async def pkwt_endpoint(payload: PkwtRequest) -> Dict[str, Any]:
    res = calculate_pkwt_compensation(
        upah_pokok=payload.upah_pokok,
        tunjangan_tetap=payload.tunjangan_tetap,
        masa_kerja_bulan=payload.masa_kerja_bulan,
    )
    selisih = round(payload.nominal_transfer - res.uang_kompensasi) if payload.nominal_transfer > 0 else 0
    return {
        "dasar_upah": round(res.dasar_upah),
        "masa_kerja_bulan": res.masa_kerja_bulan,
        "uang_kompensasi": round(res.uang_kompensasi),
        "selisih_transfer": selisih,
    }


# ---------------------------------------------------------------------------
# Jalur 3: Audit Massal CSV & Korpus Regulasi
# ---------------------------------------------------------------------------

def _format_audit_response(df: "pd.DataFrame") -> Dict[str, Any]:
    import numpy as np
    import pandas as pd
    from src.analytics import audit_payroll_dataframe

    summary = audit_payroll_dataframe(df)
    safe_df = summary.audited_df.replace([np.inf, -np.inf], np.nan)
    safe_df = safe_df.astype(object).where(pd.notnull(safe_df), "")
    return {
        "summary": {
            "total_karyawan": summary.total_karyawan,
            "jumlah_pkwt": summary.jumlah_pkwt,
            "jumlah_pkwtt": summary.jumlah_pkwtt,
            "rata_rata_upah_tetap": round(summary.rata_rata_upah_tetap),
            "jumlah_anomali_bpjs": summary.jumlah_anomali_bpjs,
            "jumlah_anomali_pkwt": summary.jumlah_anomali_pkwt,
            "total_karyawan_bermasalah": summary.total_karyawan_bermasalah,
            "total_selisih_bpjs_rp": round(summary.total_selisih_bpjs_rp),
            "total_kurang_bayar_pkwt_rp": round(summary.total_kurang_bayar_pkwt_rp),
        },
        "rows": safe_df.to_dict(orient="records"),
    }


def _read_csv_flexible(raw: bytes) -> "pd.DataFrame":
    """Decode CSV with utf-8-sig/latin-1 fallback and automatic ',' or ';' delimiter."""
    import pandas as pd

    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Encoding file CSV tidak dikenali.")
    first_line = text.splitlines()[0] if text.splitlines() else ""
    sep = ";" if first_line.count(";") > first_line.count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep)


@app.get("/api/audit-csv/sample")
async def audit_sample_csv_endpoint() -> Dict[str, Any]:
    import pandas as pd
    from src.analytics import generate_sample_payroll_csv

    df = (
        pd.read_csv(SAMPLE_PAYROLL_CSV_PATH)
        if SAMPLE_PAYROLL_CSV_PATH.exists()
        else generate_sample_payroll_csv(SAMPLE_PAYROLL_CSV_PATH)
    )
    return _format_audit_response(df)


@app.post("/api/audit-csv")
async def audit_csv_endpoint(file: UploadFile = File(...)) -> Dict[str, Any]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Berkas CSV kosong.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran berkas CSV maksimal 10 MB.")
    try:
        df = _read_csv_flexible(raw)
        return _format_audit_response(df)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"CSV tidak valid: {exc}") from exc


@app.get("/api/corpus/stats")
async def corpus_stats_endpoint() -> Dict[str, Any]:
    return load_corpus_stats()


@app.get("/api/corpus/search")
async def corpus_search_endpoint(
    q: str = Query(..., min_length=2),
    top_k: int = Query(default=5, ge=1, le=15),
) -> Dict[str, Any]:
    from src.knowledge import retrieve_official_passages

    hits = retrieve_official_passages(q, top_k=top_k)
    return {"query": q, "total_hits": len(hits), "hits": hits}
