"""Layanan integrasi LangChain + Google Gemini dengan Tool Calling & Ekstraksi Slip JSON."""

from __future__ import annotations

import base64
import json
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

from src.analytics import run_dplk_monte_carlo
from src.calculators import (
    PHK_REASONS,
    calculate_bpjs_tk,
    calculate_pesangon,
    calculate_pkwt_compensation,
    format_rupiah,
)
from src.config import DEFAULT_MODEL, DEFAULT_TEMPERATURE, get_api_key
from src.knowledge import (
    format_context_for_prompt,
    retrieve_official_passages,
    retrieve_summary_cards,
)
from src.prompts import SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Tool Calling Deterministik (Gemini memanggil Python untuk semua hitungan)
# ---------------------------------------------------------------------------

@tool
def hitung_dplk_dan_monte_carlo(
    saldo_awal: float = 0.0,
    iuran_pekerja_bulanan: float = 250_000.0,
    iuran_perusahaan_bulanan: float = 250_000.0,
    lama_tahun: int = 20,
    profil_risiko: str = "moderat",
    inflasi_tahunan_pct: float = 3.5,
) -> str:
    """Hitung proyeksi dana pensiun DPLK dengan simulasi Monte Carlo (1.000 skenario) dan aturan pajak/anuitas."""
    profil = profil_risiko.lower()
    if "konservatif" in profil or "pasar uang" in profil:
        mean_ret, vol = 0.050, 0.015
    elif "agresif" in profil or "saham" in profil:
        mean_ret, vol = 0.095, 0.120
    else:
        mean_ret, vol = 0.070, 0.055

    res = run_dplk_monte_carlo(
        saldo_awal=saldo_awal,
        iuran_pekerja_bulanan=iuran_pekerja_bulanan,
        iuran_perusahaan_bulanan=iuran_perusahaan_bulanan,
        lama_tahun=lama_tahun,
        mean_return=mean_ret,
        volatility=vol,
        inflasi_tahunan=inflasi_tahunan_pct / 100.0,
    )
    status_anuitas = (
        "Wajib anuitas/berkala untuk 80% saldo karena > Rp500 juta (maks. ambil 20% sekaligus)"
        if res.wajib_anuitas_p50
        else "Dapat dicairkan sekaligus (lumpsum) karena 80% saldo <= Rp500 juta"
    )
    return json.dumps(
        {
            "total_setoran_pokok": format_rupiah(res.total_pokok_setoran),
            "proyeksi_pesimis_p10": format_rupiah(res.p10_nominal),
            "proyeksi_normal_p50": format_rupiah(res.p50_nominal),
            "proyeksi_optimis_p90": format_rupiah(res.p90_nominal),
            "nilai_riil_p50_setelah_inflasi": format_rupiah(res.p50_riil),
            "estimasi_pph21_final_p50": format_rupiah(res.pph21_p50),
            "estimasi_terima_bersih_p50": format_rupiah(res.p50_neto_lumpsum),
            "status_pencairan_pojk_27_2023": status_anuitas,
        },
        ensure_ascii=False,
    )


@tool
def hitung_bpjs_ketenagakerjaan(
    upah_tetap_bulanan: float,
    ikut_jp: bool = True,
) -> str:
    """Hitung rincian potongan BPJS Ketenagakerjaan pekerja (JHT 2% + JP 1% dengan batas atas) dan porsi perusahaan."""
    res = calculate_bpjs_tk(upah_tetap=upah_tetap_bulanan, ikut_jp=ikut_jp)
    return json.dumps(
        {
            "upah_dasar": format_rupiah(res.upah_dasar),
            "upah_dasar_jp_terbatas_cap": format_rupiah(res.upah_dasar_jp),
            "potongan_jht_pekerja_2_pct": format_rupiah(res.jht_pekerja),
            "potongan_jp_pekerja_1_pct": format_rupiah(res.jp_pekerja),
            "total_potongan_gaji_pekerja": format_rupiah(res.total_potongan_pekerja_bulanan),
            "tanggungan_perusahaan_bulanan": format_rupiah(res.total_tanggungan_perusahaan_bulanan),
            "akumulasi_pokok_jht_per_tahun": format_rupiah(res.akumulasi_jht_tahunan_pokok),
        },
        ensure_ascii=False,
    )


@tool
def hitung_pesangon_phk(
    upah_tetap_bulanan: float,
    masa_kerja_tahun: float,
    alasan_phk: str = "Efisiensi untuk Mencegah Kerugian",
) -> str:
    """Hitung Uang Pesangon (UP), UPMK, dan PPh 21 Final Pesangon sesuai PP 35/2021 & PP 68/2009."""
    matched_reason = alasan_phk
    if alasan_phk not in PHK_REASONS:
        low = alasan_phk.lower()
        if "pensiun" in low:
            matched_reason = "Memasuki Usia Pensiun"
        elif "rugi" in low or "kerugian" in low:
            matched_reason = "Efisiensi karena Perusahaan Merugi"
        elif "tutup" in low:
            matched_reason = "Perusahaan Tutup karena Kerugian / Force Majeure"
        elif "meninggal" in low:
            matched_reason = "Pekerja Meninggal Dunia"
        elif "resign" in low or "mengundurkan" in low:
            matched_reason = "Mengundurkan Diri Atas Kemauan Sendiri (Resign)"
        else:
            matched_reason = "Efisiensi untuk Mencegah Kerugian"

    res = calculate_pesangon(
        upah_tetap=upah_tetap_bulanan,
        masa_kerja_tahun=masa_kerja_tahun,
        alasan_phk=matched_reason,
    )
    return json.dumps(
        {
            "alasan_phk": res.alasan_phk,
            "dasar_hukum": res.dasar_hukum,
            "uang_pesangon": format_rupiah(res.nominal_up),
            "uang_penghargaan_masa_kerja": format_rupiah(res.nominal_upmk),
            "total_bruto_tanpa_uph": format_rupiah(res.total_bruto),
            "pph21_final_pesangon": format_rupiah(res.estimasi_pph21),
            "estimasi_terima_bersih": format_rupiah(res.total_neto),
        },
        ensure_ascii=False,
    )


@tool
def hitung_kompensasi_pkwt(
    upah_pokok: float,
    tunjangan_tetap: float = 0.0,
    masa_kerja_bulan: int = 12,
) -> str:
    """Hitung Uang Kompensasi pekerja kontrak (PKWT) sesuai Pasal 16 PP 35/2021."""
    res = calculate_pkwt_compensation(
        upah_pokok=upah_pokok,
        tunjangan_tetap=tunjangan_tetap,
        masa_kerja_bulan=masa_kerja_bulan,
    )
    return json.dumps(
        {
            "dasar_upah_pokok_plus_tetap": format_rupiah(res.dasar_upah),
            "masa_kerja_bulan": res.masa_kerja_bulan,
            "uang_kompensasi_pkwt": format_rupiah(res.uang_kompensasi),
        },
        ensure_ascii=False,
    )


CALCULATOR_TOOLS = [
    hitung_dplk_dan_monte_carlo,
    hitung_bpjs_ketenagakerjaan,
    hitung_pesangon_phk,
    hitung_kompensasi_pkwt,
]
TOOL_MAP = {t.name: t for t in CALCULATOR_TOOLS}


def extract_clean_text(content: Any) -> str:
    """Ekstrak teks bersih dari berbagai format output LangChain / Gemini."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for part in content:
            if isinstance(part, dict) and "text" in part:
                parts.append(str(part["text"]))
            elif isinstance(part, str):
                parts.append(part)
            elif hasattr(part, "text"):
                parts.append(str(getattr(part, "text")))
            else:
                parts.append(str(part))
        return "\n\n".join(parts)
    if hasattr(content, "text"):
        return str(content.text)
    return str(content)


def _build_human_message(text: str, attached_file: Optional[Dict[str, Any]]) -> HumanMessage:
    """Bangun HumanMessage yang mendukung teks, gambar, PDF, dan file TXT."""
    if not attached_file:
        return HumanMessage(content=text)

    mime = (attached_file.get("mime") or "").lower()
    raw_bytes: bytes = attached_file["bytes"]
    file_name: str = attached_file.get("name", "dokumen")

    if mime.startswith("image/") or mime == "application/pdf":
        b64_data = base64.b64encode(raw_bytes).decode("utf-8")
        return HumanMessage(
            content=[
                {"type": "text", "text": text},
                {"type": "media", "mime_type": mime, "data": b64_data},
            ]
        )

    try:
        decoded_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded_text = raw_bytes.decode("latin-1", errors="replace")

    combined = (
        f"{text}\n\n"
        f"[Lampiran Berkas Teks: {file_name}]\n"
        f"```\n{decoded_text[:15000]}\n```"
    )
    return HumanMessage(content=combined)


def generate_chat_reply(
    chat_history: List[Dict[str, Any]],
    latest_query: str,
    model_name: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
) -> tuple[str, List[Dict[str, Any]], List[str]]:
    """Kirim percakapan ke Gemini dengan RAG pasal resmi + Tool Calling kalkulator Python.

    Returns:
        Tuple (clean_reply_text, official_passages, tools_used)
    """
    api_key = get_api_key()
    if not api_key:
        raise ValueError("GOOGLE_API_KEY / GEMINI_API_KEY belum terpasang di file .env.")

    official_passages = retrieve_official_passages(latest_query, top_k=4)
    summary_cards = retrieve_summary_cards(latest_query, top_k=2)
    kb_context = format_context_for_prompt(official_passages, summary_cards)

    tool_instruction = (
        "\n\n[ATURAN HITUNGAN WAJIB]\n"
        "Jika pengguna menyebutkan angka gaji, iuran DPLK, masa kerja, atau meminta hitung "
        "pesangon/BPJS TK/PKWT/DPLK, WAJIB panggil tool kalkulator Python yang tersedia "
        "(`hitung_dplk_dan_monte_carlo`, `hitung_bpjs_ketenagakerjaan`, `hitung_pesangon_phk`, "
        "`hitung_kompensasi_pkwt`) agar angkanya presisi, bukan dihitung manual di teks."
    )
    full_system_prompt = (
        f"{SYSTEM_PROMPT}{tool_instruction}\n\n{kb_context}"
        if kb_context
        else f"{SYSTEM_PROMPT}{tool_instruction}"
    )

    messages: List[BaseMessage] = [SystemMessage(content=full_system_prompt)]
    for item in chat_history:
        role = item.get("role")
        if role == "user":
            messages.append(_build_human_message(item.get("text", ""), item.get("file")))
        elif role == "assistant":
            messages.append(AIMessage(content=item.get("text", "")))

    llm = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=temperature,
    )
    llm_with_tools = llm.bind_tools(CALCULATOR_TOOLS)

    tools_used: List[str] = []
    response = llm_with_tools.invoke(messages)

    # Eksekusi tool calling maksimal 3 putaran
    for _ in range(3):
        tool_calls = getattr(response, "tool_calls", None) or []
        if not tool_calls:
            break
        messages.append(response)
        for call in tool_calls:
            tname = call["name"]
            targs = call.get("args", {})
            tools_used.append(tname)
            tool_fn = TOOL_MAP.get(tname)
            if tool_fn is not None:
                try:
                    output = tool_fn.invoke(targs)
                except Exception as exc:
                    output = f"Error eksekusi tool {tname}: {exc}"
            else:
                output = f"Tool {tname} tidak ditemukan."
            messages.append(ToolMessage(content=str(output), tool_call_id=call["id"]))
        response = llm_with_tools.invoke(messages)

    return extract_clean_text(response.content), official_passages, list(dict.fromkeys(tools_used))


def extract_slip_data(
    attached_file: Dict[str, Any],
    model_name: str = DEFAULT_MODEL,
) -> Dict[str, Any]:
    """Ekstrak angka kunci dari foto/PDF/teks slip gaji atau slip PKWT ke JSON terstruktur."""
    api_key = get_api_key()
    if not api_key:
        raise ValueError("GOOGLE_API_KEY / GEMINI_API_KEY belum terpasang di file .env.")

    extraction_prompt = """Anda adalah mesin OCR & ekstraksi data keuangan slip gaji/kontrak kerja Indonesia.
Baca dokumen yang dilampirkan dan kembalikan HANYA JSON valid (tanpa markdown, tanpa penjelasan lain) dengan schema persis berikut:
{
  "nama_karyawan": string atau null,
  "status_kontrak": "PKWT" atau "PKWTT" atau null,
  "upah_pokok": number (integer rupiah, 0 jika tidak ada),
  "tunjangan_tetap": number (integer rupiah, 0 jika tidak ada),
  "tunjangan_tidak_tetap": number (integer rupiah, 0 jika tidak ada),
  "masa_kerja_bulan": number (integer bulan, estimasi dari tanggal bila ada, 12 jika tidak jelas),
  "potongan_bpjs_tk_di_slip": number (total potongan JHT+JP pekerja di slip, 0 jika tidak tercantum),
  "iuran_dplk_bulanan": number (total iuran DPLK jika tercantum, 0 jika tidak ada),
  "nominal_kompensasi_dibayar": number (nominal kompensasi/pesangon yang ditransfer jika ini slip kompensasi/PHK, 0 jika bukan),
  "ringkasan_dokumen": string (1-2 kalimat singkat isi dokumen)
}"""

    llm = ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key, temperature=0.0)
    msg = _build_human_message(extraction_prompt, attached_file)
    raw = extract_clean_text(llm.invoke([msg]).content).strip()

    # Bersihkan blok kode ```json ... ``` jika model tetap membungkusnya
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
    data = json.loads(cleaned)
    return data
