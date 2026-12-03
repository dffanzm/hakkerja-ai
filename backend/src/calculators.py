"""Kalkulator deterministik hak kepegawaian Indonesia.

Mencakup simulasi:
1. DPLK & Dana Pensiun (PPIP + estimasi PPh 21 Final PP 68/2009)
2. Iuran BPJS Ketenagakerjaan (JHT, JP, JKK, JKM)
3. Pesangon PHK (PP 35/2021 + PPh 21 Final Pesangon PP 68/2009)
4. Uang Kompensasi PKWT (PP 35/2021 Pasal 16)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from src.config import DEFAULT_BPJS_JP_WAGE_CAP


def format_rupiah(amount: float) -> str:
    """Format angka ke mata uang Rupiah (contoh: Rp7.500.000)."""
    rounded = round(amount)
    sign = "-" if rounded < 0 else ""
    return f"{sign}Rp{abs(rounded):,}".replace(",", ".")


# ---------------------------------------------------------------------------
# 1. Simulasi DPLK & Dana Pensiun (PPIP)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DplkResult:
    saldo_awal: float
    iuran_bulanan_total: float
    lama_tahun: int
    estimasi_return_tahunan_pct: float
    total_pokok_setoran: float
    total_hasil_pengembangan: float
    saldo_akhir_bruto: float
    estimasi_pph21_lumpsum: float
    saldo_akhir_neto_lumpsum: float
    porsi_tunai_20_pct: float
    porsi_anuitas_80_pct: float
    wajib_anuitas: bool
    proyeksi_tahunan: List[Dict[str, float]]


def calculate_pph21_manfaat_pensiun(bruto: float) -> float:
    """Tarif PPh 21 Final manfaat pensiun / JHT / THT sekaligus (PP 68/2009).

    - s.d. Rp50.000.000 : 0%
    - > Rp50.000.000    : 5%
    """
    if bruto <= 50_000_000:
        return 0.0
    return (bruto - 50_000_000) * 0.05


def calculate_dplk(
    saldo_awal: float,
    iuran_pekerja_bulanan: float,
    iuran_perusahaan_bulanan: float,
    lama_tahun: int,
    estimasi_return_tahunan_pct: float = 6.0,
) -> DplkResult:
    """Hitung proyeksi akumulasi saldo DPLK dengan compounding bulanan."""
    iuran_bulanan_total = max(0.0, iuran_pekerja_bulanan) + max(0.0, iuran_perusahaan_bulanan)
    lama_tahun = max(1, int(lama_tahun))
    monthly_rate = (estimasi_return_tahunan_pct / 100.0) / 12.0

    saldo = max(0.0, saldo_awal)
    total_setoran = max(0.0, saldo_awal)
    proyeksi_tahunan: List[Dict[str, float]] = [
        {
            "tahun": 0,
            "total_setoran": round(total_setoran),
            "hasil_pengembangan": 0,
            "saldo_akhir": round(saldo),
        }
    ]

    for tahun in range(1, lama_tahun + 1):
        for _ in range(12):
            saldo = saldo * (1.0 + monthly_rate) + iuran_bulanan_total
            total_setoran += iuran_bulanan_total
        proyeksi_tahunan.append(
            {
                "tahun": tahun,
                "total_setoran": round(total_setoran),
                "hasil_pengembangan": round(max(0.0, saldo - total_setoran)),
                "saldo_akhir": round(saldo),
            }
        )

    hasil_pengembangan = max(0.0, saldo - total_setoran)
    pajak = calculate_pph21_manfaat_pensiun(saldo)
    neto = saldo - pajak
    porsi_20 = saldo * 0.20
    porsi_80 = saldo * 0.80
    # Acuan umum batas anuitas (saldo setelah diambil 20% > Rp500 juta)
    wajib_anuitas = porsi_80 > 500_000_000

    return DplkResult(
        saldo_awal=saldo_awal,
        iuran_bulanan_total=iuran_bulanan_total,
        lama_tahun=lama_tahun,
        estimasi_return_tahunan_pct=estimasi_return_tahunan_pct,
        total_pokok_setoran=total_setoran,
        total_hasil_pengembangan=hasil_pengembangan,
        saldo_akhir_bruto=saldo,
        estimasi_pph21_lumpsum=pajak,
        saldo_akhir_neto_lumpsum=neto,
        porsi_tunai_20_pct=porsi_20,
        porsi_anuitas_80_pct=porsi_80,
        wajib_anuitas=wajib_anuitas,
        proyeksi_tahunan=proyeksi_tahunan,
    )


# ---------------------------------------------------------------------------
# 2. Kalkulator Iuran BPJS Ketenagakerjaan (Segmen Penerima Upah)
# ---------------------------------------------------------------------------

JKK_RISK_TIERS: Dict[str, float] = {
    "Sangat Rendah (0,24%) — Perkantoran, Jasa, IT": 0.0024,
    "Rendah (0,54%) — Perdagangan, Pendidikan": 0.0054,
    "Sedang (0,89%) — Manufaktur Ringan, Logistik": 0.0089,
    "Tinggi (1,27%) — Konstruksi, Perkebunan": 0.0127,
    "Sangat Tinggi (1,74%) — Pertambangan, Minyak & Gas": 0.0174,
}


@dataclass(frozen=True)
class BpjsTkResult:
    upah_dasar: float
    upah_dasar_jp: float
    jht_perusahaan: float
    jht_pekerja: float
    jp_perusahaan: float
    jp_pekerja: float
    jkk_perusahaan: float
    jkm_perusahaan: float
    total_potongan_pekerja_bulanan: float
    total_tanggungan_perusahaan_bulanan: float
    total_iuran_bulanan: float
    akumulasi_jht_tahunan_pokok: float


def calculate_bpjs_tk(
    upah_tetap: float,
    jkk_rate: float = 0.0024,
    ikut_jp: bool = True,
    jp_wage_cap: float = DEFAULT_BPJS_JP_WAGE_CAP,
) -> BpjsTkResult:
    """Hitung rincian iuran bulanan BPJS Ketenagakerjaan (porsi pekerja vs perusahaan)."""
    upah_tetap = max(0.0, upah_tetap)
    upah_jp = min(upah_tetap, jp_wage_cap) if ikut_jp else 0.0

    jht_perusahaan = upah_tetap * 0.037
    jht_pekerja = upah_tetap * 0.020
    jp_perusahaan = upah_jp * 0.020
    jp_pekerja = upah_jp * 0.010
    jkk_perusahaan = upah_tetap * jkk_rate
    jkm_perusahaan = upah_tetap * 0.003

    potongan_pekerja = jht_pekerja + jp_pekerja
    tanggungan_perusahaan = jht_perusahaan + jp_perusahaan + jkk_perusahaan + jkm_perusahaan

    return BpjsTkResult(
        upah_dasar=upah_tetap,
        upah_dasar_jp=upah_jp,
        jht_perusahaan=jht_perusahaan,
        jht_pekerja=jht_pekerja,
        jp_perusahaan=jp_perusahaan,
        jp_pekerja=jp_pekerja,
        jkk_perusahaan=jkk_perusahaan,
        jkm_perusahaan=jkm_perusahaan,
        total_potongan_pekerja_bulanan=potongan_pekerja,
        total_tanggungan_perusahaan_bulanan=tanggungan_perusahaan,
        total_iuran_bulanan=potongan_pekerja + tanggungan_perusahaan,
        akumulasi_jht_tahunan_pokok=(jht_perusahaan + jht_pekerja) * 12,
    )


# ---------------------------------------------------------------------------
# 3. Kalkulator Pesangon PHK (PP 35/2021 + PPh 21 PP 68/2009)
# ---------------------------------------------------------------------------

PHK_REASONS: Dict[str, Tuple[float, float, str]] = {
    "Memasuki Usia Pensiun": (1.75, 1.0, "Pasal 56 PP 35/2021 (1,75x UP + 1x UPMK + UPH)"),
    "Efisiensi untuk Mencegah Kerugian": (1.0, 1.0, "Pasal 43 ayat (2) PP 35/2021 (1x UP + 1x UPMK + UPH)"),
    "Efisiensi karena Perusahaan Merugi": (0.5, 1.0, "Pasal 43 ayat (1) PP 35/2021 (0,5x UP + 1x UPMK + UPH)"),
    "Perusahaan Tutup karena Kerugian / Force Majeure": (0.5, 1.0, "Pasal 44 ayat (1) PP 35/2021 (0,5x UP + 1x UPMK + UPH)"),
    "Pekerja Meninggal Dunia": (2.0, 1.0, "Pasal 57 PP 35/2021 (2x UP + 1x UPMK + UPH)"),
    "Penggabungan / Peleburan / Pengambilalihan (Pekerja Tidak Bersedia)": (0.5, 1.0, "Pasal 41/42 PP 35/2021 (0,5x UP + 1x UPMK + UPH)"),
    "Mengundurkan Diri Atas Kemauan Sendiri (Resign)": (0.0, 0.0, "Pasal 50 PP 35/2021 (UPH + Uang Pisah sesuai PK/PP/PKB)"),
}


def get_up_months(masa_kerja_tahun: float) -> int:
    """Tabel Uang Pesangon (UP) Pasal 40 ayat (2) PP 35/2021."""
    if masa_kerja_tahun < 1:
        return 1
    if masa_kerja_tahun >= 8:
        return 9
    return int(masa_kerja_tahun) + 1


def get_upmk_months(masa_kerja_tahun: float) -> int:
    """Tabel Uang Penghargaan Masa Kerja (UPMK) Pasal 40 ayat (3) PP 35/2021."""
    if masa_kerja_tahun < 3:
        return 0
    if masa_kerja_tahun >= 24:
        return 10
    return int(masa_kerja_tahun // 3) + 1


def calculate_pph21_pesangon(bruto: float) -> float:
    """Tarif PPh 21 Final Uang Pesangon berlapis (PP 68/2009).

    - s.d. Rp50 juta        : 0%
    - > Rp50 jt - Rp100 jt  : 5%
    - > Rp100 jt - Rp500 jt : 15%
    - > Rp500 juta          : 25%
    """
    if bruto <= 50_000_000:
        return 0.0

    pajak = 0.0
    if bruto > 50_000_000:
        lapis_2 = min(bruto, 100_000_000) - 50_000_000
        pajak += lapis_2 * 0.05
    if bruto > 100_000_000:
        lapis_3 = min(bruto, 500_000_000) - 100_000_000
        pajak += lapis_3 * 0.15
    if bruto > 500_000_000:
        lapis_4 = bruto - 500_000_000
        pajak += lapis_4 * 0.25
    return pajak


@dataclass(frozen=True)
class PesangonResult:
    alasan_phk: str
    dasar_hukum: str
    upah_dasar: float
    masa_kerja_tahun: float
    bulan_up_dasar: int
    bulan_upmk_dasar: int
    pengali_up: float
    pengali_upmk: float
    nominal_up: float
    nominal_upmk: float
    nominal_uph: float
    total_bruto: float
    estimasi_pph21: float
    total_neto: float


def calculate_pesangon(
    upah_tetap: float,
    masa_kerja_tahun: float,
    alasan_phk: str,
    nominal_uph: float = 0.0,
) -> PesangonResult:
    """Hitung estimasi Pesangon, UPMK, UPH, dan PPh 21 Final sesuai PP 35/2021."""
    upah_tetap = max(0.0, upah_tetap)
    masa_kerja_tahun = max(0.0, masa_kerja_tahun)
    nominal_uph = max(0.0, nominal_uph)

    pengali_up, pengali_upmk, dasar_hukum = PHK_REASONS[alasan_phk]
    bulan_up = get_up_months(masa_kerja_tahun)
    bulan_upmk = get_upmk_months(masa_kerja_tahun)

    nominal_up = pengali_up * bulan_up * upah_tetap
    nominal_upmk = pengali_upmk * bulan_upmk * upah_tetap
    total_bruto = nominal_up + nominal_upmk + nominal_uph
    pajak = calculate_pph21_pesangon(total_bruto)
    total_neto = total_bruto - pajak

    return PesangonResult(
        alasan_phk=alasan_phk,
        dasar_hukum=dasar_hukum,
        upah_dasar=upah_tetap,
        masa_kerja_tahun=masa_kerja_tahun,
        bulan_up_dasar=bulan_up,
        bulan_upmk_dasar=bulan_upmk,
        pengali_up=pengali_up,
        pengali_upmk=pengali_upmk,
        nominal_up=nominal_up,
        nominal_upmk=nominal_upmk,
        nominal_uph=nominal_uph,
        total_bruto=total_bruto,
        estimasi_pph21=pajak,
        total_neto=total_neto,
    )


# ---------------------------------------------------------------------------
# 4. Kalkulator Kompensasi PKWT (PP 35/2021 Pasal 16)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PkwtResult:
    upah_pokok: float
    tunjangan_tetap: float
    dasar_upah: float
    masa_kerja_bulan: int
    uang_kompensasi: float


def calculate_pkwt_compensation(
    upah_pokok: float,
    tunjangan_tetap: float,
    masa_kerja_bulan: int,
) -> PkwtResult:
    """Hitung Uang Kompensasi PKWT sesuai Pasal 16 PP 35/2021."""
    upah_pokok = max(0.0, upah_pokok)
    tunjangan_tetap = max(0.0, tunjangan_tetap)
    masa_kerja_bulan = max(1, int(masa_kerja_bulan))

    dasar_upah = upah_pokok + tunjangan_tetap
    kompensasi = (masa_kerja_bulan / 12.0) * dasar_upah

    return PkwtResult(
        upah_pokok=upah_pokok,
        tunjangan_tetap=tunjangan_tetap,
        dasar_upah=dasar_upah,
        masa_kerja_bulan=masa_kerja_bulan,
        uang_kompensasi=kompensasi,
    )
