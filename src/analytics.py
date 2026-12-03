"""Modul Data Science: Simulasi Monte Carlo DPLK & Audit Massal Dataset Payroll (CSV).

1. Simulasi Monte Carlo DPLK (`run_dplk_monte_carlo`):
   - Memodelkan ketidakpastian return tahunan DPLK + inflasi dengan NumPy (1.000+ skenario).
   - Menghasilkan jalur persentil P10 (pesimis), P50 (median), P90 (optimis),
     nilai riil setelah inflasi, probabilitas mencapai target, serta estimasi pajak & anuitas.
2. Audit Massal CSV (`audit_payroll_dataframe` & `generate_sample_payroll_csv`):
   - Melakukan EDA (ringkasan statistik, sebaran status kontrak) dan
     deteksi anomali berbasis aturan PP 35/2021 & PP 45-46/2015 pada banyak karyawan sekaligus.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from src.calculators import (
    calculate_bpjs_tk,
    calculate_pph21_manfaat_pensiun,
    calculate_pkwt_compensation,
)
from src.config import DEFAULT_BPJS_JP_WAGE_CAP

# Profil risiko paket investasi DPLK (mean return tahunan, standar deviasi tahunan)
DPLK_RISK_PROFILES: Dict[str, tuple[float, float]] = {
    "Konservatif (Pasar Uang — ~5,0% ± 1,5%)": (0.050, 0.015),
    "Moderat (Pendapatan Tetap/Campuran — ~7,0% ± 5,5%)": (0.070, 0.055),
    "Agresif (Saham — ~9,5% ± 12,0%)": (0.095, 0.120),
}


@dataclass(frozen=True)
class MonteCarloDplkResult:
    n_simulations: int
    lama_tahun: int
    inflasi_tahunan_pct: float
    target_dana: float
    total_pokok_setoran: float
    p10_nominal: float
    p50_nominal: float
    p90_nominal: float
    p10_riil: float
    p50_riil: float
    p90_riil: float
    probabilitas_capai_target_pct: float
    pph21_p50: float
    p50_neto_lumpsum: float
    wajib_anuitas_p50: bool
    yearly_percentiles: pd.DataFrame
    final_balances: np.ndarray


def run_dplk_monte_carlo(
    saldo_awal: float,
    iuran_pekerja_bulanan: float,
    iuran_perusahaan_bulanan: float,
    lama_tahun: int,
    mean_return: float = 0.07,
    volatility: float = 0.055,
    inflasi_tahunan: float = 0.035,
    target_dana: float = 300_000_000.0,
    n_simulations: int = 1000,
    seed: int = 42,
) -> MonteCarloDplkResult:
    """Jalankan simulasi Monte Carlo bulanan untuk proyeksi saldo DPLK."""
    rng = np.random.default_rng(seed)
    lama_tahun = max(1, int(lama_tahun))
    n_months = lama_tahun * 12
    iuran_bulanan = max(0.0, iuran_pekerja_bulanan) + max(0.0, iuran_perusahaan_bulanan)

    # Parameter return bulanan
    mu_m = mean_return / 12.0
    sigma_m = volatility / np.sqrt(12.0)

    # Matriks return bulanan (n_simulations x n_months), dibatasi agar tidak < -95% per bulan
    monthly_returns = np.clip(rng.normal(mu_m, sigma_m, size=(n_simulations, n_months)), -0.95, 0.95)

    balances = np.zeros((n_simulations, n_months + 1), dtype=float)
    balances[:, 0] = max(0.0, saldo_awal)

    for m in range(1, n_months + 1):
        balances[:, m] = balances[:, m - 1] * (1.0 + monthly_returns[:, m - 1]) + iuran_bulanan

    # Ambil titik tahunan (tahun 0 s.d. lama_tahun)
    year_indices = [y * 12 for y in range(lama_tahun + 1)]
    yearly_balances = balances[:, year_indices]

    p10_series = np.percentile(yearly_balances, 10, axis=0)
    p50_series = np.percentile(yearly_balances, 50, axis=0)
    p90_series = np.percentile(yearly_balances, 90, axis=0)
    pokok_series = np.array([saldo_awal + iuran_bulanan * 12 * y for y in range(lama_tahun + 1)], dtype=float)

    # Diskonto inflasi untuk nilai riil (daya beli hari ini)
    inflation_factors = np.array([(1.0 + inflasi_tahunan) ** y for y in range(lama_tahun + 1)], dtype=float)

    df_yearly = pd.DataFrame(
        {
            "Tahun": list(range(lama_tahun + 1)),
            "Setoran Pokok": np.round(pokok_series),
            "Pesimis (P10)": np.round(p10_series),
            "Normal (P50)": np.round(p50_series),
            "Optimis (P90)": np.round(p90_series),
            "P50 Nilai Riil (Pasca Inflasi)": np.round(p50_series / inflation_factors),
        }
    )

    final_vals = yearly_balances[:, -1]
    p10_final = float(p10_series[-1])
    p50_final = float(p50_series[-1])
    p90_final = float(p90_series[-1])

    final_inf = float(inflation_factors[-1])
    prob_target = float(np.mean(final_vals >= target_dana) * 100.0) if target_dana > 0 else 100.0

    pajak_p50 = calculate_pph21_manfaat_pensiun(p50_final)
    neto_p50 = p50_final - pajak_p50
    wajib_anuitas = (p50_final * 0.80) > 500_000_000

    return MonteCarloDplkResult(
        n_simulations=n_simulations,
        lama_tahun=lama_tahun,
        inflasi_tahunan_pct=inflasi_tahunan * 100.0,
        target_dana=target_dana,
        total_pokok_setoran=float(pokok_series[-1]),
        p10_nominal=p10_final,
        p50_nominal=p50_final,
        p90_nominal=p90_final,
        p10_riil=p10_final / final_inf,
        p50_riil=p50_final / final_inf,
        p90_riil=p90_final / final_inf,
        probabilitas_capai_target_pct=prob_target,
        pph21_p50=pajak_p50,
        p50_neto_lumpsum=neto_p50,
        wajib_anuitas_p50=wajib_anuitas,
        yearly_percentiles=df_yearly,
        final_balances=final_vals,
    )


# ---------------------------------------------------------------------------
# Audit Massal Dataset Payroll (CSV EDA + Deteksi Anomali)
# ---------------------------------------------------------------------------

REQUIRED_CSV_COLUMNS = [
    "nama",
    "status_kontrak",
    "upah_pokok",
    "tunjangan_tetap",
    "masa_kerja_bulan",
    "potongan_bpjs_di_slip",
    "kompensasi_pkwt_dibayar",
]


@dataclass(frozen=True)
class PayrollAuditSummary:
    total_karyawan: int
    jumlah_pkwt: int
    jumlah_pkwtt: int
    rata_rata_upah_tetap: float
    jumlah_anomali_bpjs: int
    jumlah_anomali_pkwt: int
    total_karyawan_bermasalah: int
    total_selisih_bpjs_rp: float
    total_kurang_bayar_pkwt_rp: float
    audited_df: pd.DataFrame


def audit_payroll_dataframe(
    df: pd.DataFrame,
    jp_wage_cap: float = DEFAULT_BPJS_JP_WAGE_CAP,
    tolerance_rp: float = 1000.0,
) -> PayrollAuditSummary:
    """Lakukan EDA & deteksi anomali potongan BPJS TK serta kompensasi PKWT per baris."""
    clean = df.copy()
    clean.columns = [str(c).strip().lower() for c in clean.columns]

    missing = [c for c in REQUIRED_CSV_COLUMNS if c not in clean.columns]
    if missing:
        raise ValueError(f"Kolom CSV wajib tidak ditemukan: {', '.join(missing)}")

    numeric_cols = [
        "upah_pokok",
        "tunjangan_tetap",
        "masa_kerja_bulan",
        "potongan_bpjs_di_slip",
        "kompensasi_pkwt_dibayar",
    ]
    for col in numeric_cols:
        clean[col] = pd.to_numeric(clean[col], errors="coerce").fillna(0.0)

    clean["status_kontrak"] = clean["status_kontrak"].astype(str).str.strip().str.upper()
    clean["upah_tetap"] = clean["upah_pokok"] + clean["tunjangan_tetap"]

    bpjs_seharusnya: List[float] = []
    selisih_bpjs: List[float] = []
    pkwt_seharusnya: List[float] = []
    selisih_pkwt: List[float] = []
    status_audit: List[str] = []
    catatan_list: List[str] = []

    for _, row in clean.iterrows():
        upah_tetap = float(row["upah_tetap"])
        pot_slip = float(row["potongan_bpjs_di_slip"])
        status_k = str(row["status_kontrak"])
        masa_bln = int(max(0, row["masa_kerja_bulan"]))
        komp_dibayar = float(row["kompensasi_pkwt_dibayar"])

        bpjs_res = calculate_bpjs_tk(upah_tetap=upah_tetap, ikut_jp=True, jp_wage_cap=jp_wage_cap)
        exp_bpjs = round(bpjs_res.total_potongan_pekerja_bulanan)
        diff_bpjs = round(pot_slip - exp_bpjs)

        exp_pkwt = 0.0
        diff_pkwt = 0.0
        if status_k == "PKWT" and masa_bln >= 1 and komp_dibayar > 0:
            pkwt_res = calculate_pkwt_compensation(
                upah_pokok=float(row["upah_pokok"]),
                tunjangan_tetap=float(row["tunjangan_tetap"]),
                masa_kerja_bulan=masa_bln,
            )
            exp_pkwt = round(pkwt_res.uang_kompensasi)
            diff_pkwt = round(komp_dibayar - exp_pkwt)

        issues: List[str] = []
        if abs(diff_bpjs) > tolerance_rp:
            arah = "kelebihan potong" if diff_bpjs > 0 else "kurang potong"
            issues.append(f"BPJS TK {arah} Rp{abs(diff_bpjs):,}".replace(",", "."))
        if status_k == "PKWT" and exp_pkwt > 0 and diff_pkwt < -tolerance_rp:
            issues.append(f"PKWT kurang bayar Rp{abs(diff_pkwt):,}".replace(",", "."))

        bpjs_seharusnya.append(exp_bpjs)
        selisih_bpjs.append(diff_bpjs)
        pkwt_seharusnya.append(exp_pkwt)
        selisih_pkwt.append(diff_pkwt)
        status_audit.append("ANOMALI" if issues else "SESUAI")
        catatan_list.append("; ".join(issues) if issues else "Sesuai regulasi")

    clean["bpjs_seharusnya"] = bpjs_seharusnya
    clean["selisih_bpjs"] = selisih_bpjs
    clean["pkwt_seharusnya"] = pkwt_seharusnya
    clean["selisih_pkwt"] = selisih_pkwt
    clean["status_audit"] = status_audit
    clean["catatan_audit"] = catatan_list

    anom_bpjs = int((clean["selisih_bpjs"].abs() > tolerance_rp).sum())
    anom_pkwt = int(((clean["status_kontrak"] == "PKWT") & (clean["pkwt_seharusnya"] > 0) & (clean["selisih_pkwt"] < -tolerance_rp)).sum())
    total_bermasalah = int((clean["status_audit"] == "ANOMALI").sum())
    total_selisih_bpjs = float(clean["selisih_bpjs"].abs().sum())
    total_kurang_pkwt = float(clean.loc[clean["selisih_pkwt"] < 0, "selisih_pkwt"].abs().sum())

    return PayrollAuditSummary(
        total_karyawan=len(clean),
        jumlah_pkwt=int((clean["status_kontrak"] == "PKWT").sum()),
        jumlah_pkwtt=int((clean["status_kontrak"] == "PKWTT").sum()),
        rata_rata_upah_tetap=float(clean["upah_tetap"].mean()) if len(clean) else 0.0,
        jumlah_anomali_bpjs=anom_bpjs,
        jumlah_anomali_pkwt=anom_pkwt,
        total_karyawan_bermasalah=total_bermasalah,
        total_selisih_bpjs_rp=total_selisih_bpjs,
        total_kurang_bayar_pkwt_rp=total_kurang_pkwt,
        audited_df=clean,
    )


def generate_sample_payroll_csv(output_path: Path | None = None) -> pd.DataFrame:
    """Buat dataset contoh 30 karyawan (berisi kasus normal & anomali realistis)."""
    rng = np.random.default_rng(123)
    rows: List[Dict[str, object]] = []
    first_names = [
        "Budi", "Siti", "Andi", "Dewi", "Rizky", "Putri", "Fajar", "Nadia", "Hendra", "Lestari",
        "Agus", "Rina", "Bagas", "Maya", "Dimas", "Ayu", "Taufik", "Wulan", "Ilham", "Sari",
        "Yusuf", "Fitri", "Reza", "Intan", "Bayu", "Kartika", "Arif", "Ratna", "Eko", "Tari",
    ]
    for i, name in enumerate(first_names, start=1):
        status = "PKWT" if i % 3 == 0 else "PKWTT"
        upah_pokok = int(rng.integers(5, 16) * 1_000_000)
        tunj_tetap = int(rng.integers(1, 4) * 500_000)
        upah_tetap = upah_pokok + tunj_tetap
        masa_bln = int(rng.integers(6, 24)) if status == "PKWT" else int(rng.integers(12, 120))

        exp_bpjs = round(calculate_bpjs_tk(upah_tetap, ikut_jp=True).total_potongan_pekerja_bulanan)
        pot_bpjs = exp_bpjs

        # Sengaja buat anomali realistis:
        # 1) Lupa pakai batas atas upah JP pada gaji > Rp10,54 juta
        if i in (4, 11, 19, 26) and upah_tetap > DEFAULT_BPJS_JP_WAGE_CAP:
            pot_bpjs = round(upah_tetap * 0.03)
        # 2) Salah tarif potong 2% saja (lupa potong JP 1%)
        elif i in (7, 22):
            pot_bpjs = round(upah_tetap * 0.02)

        komp_dibayar = 0
        if status == "PKWT" and i in (3, 6, 12, 18, 24, 30):
            exp_pkwt = round(calculate_pkwt_compensation(upah_pokok, tunj_tetap, masa_bln).uang_kompensasi)
            # Kasus kurang bayar (hanya pakai upah pokok, lupa masukkan tunjangan tetap)
            if i in (6, 18, 30):
                komp_dibayar = round((masa_bln / 12.0) * upah_pokok)
            else:
                komp_dibayar = exp_pkwt

        rows.append(
            {
                "id_karyawan": f"EMP-{i:03d}",
                "nama": name,
                "status_kontrak": status,
                "upah_pokok": upah_pokok,
                "tunjangan_tetap": tunj_tetap,
                "masa_kerja_bulan": masa_bln,
                "potongan_bpjs_di_slip": pot_bpjs,
                "kompensasi_pkwt_dibayar": komp_dibayar,
            }
        )

    df = pd.DataFrame(rows)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)
    return df
