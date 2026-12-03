"""FastAPI REST API untuk HakKerja AI — Konsultan & Analitik Hak Kepegawaian Indonesia.

Jalankan lokal:
    uvicorn api.main:app --reload --port 8000
Swagger Docs:
    http://localhost:8000/docs
"""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.analytics import (
    DPLK_RISK_PROFILES,
    audit_payroll_dataframe,
    generate_sample_payroll_csv,
    run_dplk_monte_carlo,
)
from src.calculators import (
    JKK_RISK_TIERS,
    PHK_REASONS,
    calculate_bpjs_tk,
    calculate_pesangon,
    calculate_pkwt_compensation,
)
from src.config import APP_NAME, APP_SUBTITLE, DEFAULT_BPJS_JP_WAGE_CAP, SAMPLE_PAYROLL_CSV_PATH
from src.knowledge import load_corpus_stats, retrieve_official_passages
from src.llm_service import (
    PROVIDER_LABELS,
    extract_slip_data,
    generate_chat_reply,
    get_provider_status,
)
from src.prompts import SUGGESTED_PROMPTS

app = FastAPI(
    title=f"{APP_NAME} API",
    description=APP_SUBTITLE,
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
def root_info() -> Dict[str, Any]:
    return {
        "app": APP_NAME,
        "status": "running",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    stats = load_corpus_stats()
    return {
        "status": "ok",
        "app": APP_NAME,
        "providers": get_provider_status(),
        "provider_labels": PROVIDER_LABELS,
        "corpus": {
            "total_pdf_documents": stats.get("total_pdf_documents", 0),
            "total_pages": stats.get("total_pages", 0),
            "total_chunks": stats.get("total_chunks", 0),
        },
        "suggested_prompts": SUGGESTED_PROMPTS,
        "phk_reasons": list(PHK_REASONS.keys()),
        "jkk_tiers": JKK_RISK_TIERS,
        "dplk_risk_profiles": list(DPLK_RISK_PROFILES.keys()),
    }


# ---------------------------------------------------------------------------
# Jalur 1: Konsultasi AI + TF-IDF RAG + Tool Calling
# ---------------------------------------------------------------------------

@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest) -> Dict[str, Any]:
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

    attached = {
        "name": file.filename or "slip",
        "bytes": raw_bytes,
        "mime": file.content_type or "application/octet-stream",
    }
    try:
        slip_data, provider_used = extract_slip_data(attached, provider=provider)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    upah_pokok = float(slip_data.get("upah_pokok") or 0)
    tunj_tetap = float(slip_data.get("tunjangan_tetap") or 0)
    upah_tetap = upah_pokok + tunj_tetap
    masa_bln = int(slip_data.get("masa_kerja_bulan") or 12)
    pot_bpjs = float(slip_data.get("potongan_bpjs_tk_di_slip") or 0)
    komp_dibayar = float(slip_data.get("nominal_kompensasi_dibayar") or 0)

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
def monte_carlo_endpoint(payload: MonteCarloRequest) -> Dict[str, Any]:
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
def bpjs_tk_endpoint(payload: BpjsTkRequest) -> Dict[str, Any]:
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
def pesangon_endpoint(payload: PesangonRequest) -> Dict[str, Any]:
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
def pkwt_endpoint(payload: PkwtRequest) -> Dict[str, Any]:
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

def _format_audit_response(df: pd.DataFrame) -> Dict[str, Any]:
    summary = audit_payroll_dataframe(df)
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
        "rows": summary.audited_df.to_dict(orient="records"),
    }


@app.get("/api/audit-csv/sample")
def audit_sample_csv_endpoint() -> Dict[str, Any]:
    df = (
        pd.read_csv(SAMPLE_PAYROLL_CSV_PATH)
        if SAMPLE_PAYROLL_CSV_PATH.exists()
        else generate_sample_payroll_csv(SAMPLE_PAYROLL_CSV_PATH)
    )
    return _format_audit_response(df)


@app.post("/api/audit-csv")
async def audit_csv_endpoint(file: UploadFile = File(...)) -> Dict[str, Any]:
    raw = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw))
        return _format_audit_response(df)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"CSV tidak valid: {exc}") from exc


@app.get("/api/corpus/stats")
def corpus_stats_endpoint() -> Dict[str, Any]:
    return load_corpus_stats()


@app.get("/api/corpus/search")
def corpus_search_endpoint(
    q: str = Query(..., min_length=2),
    top_k: int = Query(default=5, ge=1, le=15),
) -> Dict[str, Any]:
    hits = retrieve_official_passages(q, top_k=top_k)
    return {"query": q, "total_hits": len(hits), "hits": hits}
