"""Layanan Multi-Provider LLM (Google Gemini, NVIDIA NIM, DeepSeek) dengan Auto-Fallback."""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from src.analytics import run_dplk_monte_carlo
from src.calculators import (
    PHK_REASONS,
    calculate_bpjs_tk,
    calculate_pesangon,
    calculate_pkwt_compensation,
    format_rupiah,
)
from src.config import (
    DEEPSEEK_MODEL,
    DEFAULT_MODEL,
    DEFAULT_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    NVIDIA_CHAT_MODEL,
    NVIDIA_VISION_MODEL,
    get_api_key,
    get_deepseek_api_key,
    get_gemini_api_keys,
    get_nvidia_api_key,
)
from src.knowledge import (
    format_context_for_prompt,
    retrieve_official_passages,
    retrieve_summary_cards,
)
from src.prompts import SYSTEM_PROMPT

PROVIDER_LABELS: Dict[str, str] = {
    "auto": "Auto (Gemini → NVIDIA → DeepSeek)",
    "gemini": f"Google Gemini ({DEFAULT_MODEL})",
    "nvidia": "NVIDIA NIM (Nemotron 3.5)",
    "deepseek": f"DeepSeek ({DEEPSEEK_MODEL})",
}


def get_provider_status() -> Dict[str, bool]:
    """Cek ketersediaan masing-masing API key."""
    return {
        "gemini": bool(get_api_key()),
        "nvidia": bool(get_nvidia_api_key()),
        "deepseek": bool(get_deepseek_api_key()),
    }


# ---------------------------------------------------------------------------
# Tool Calling Deterministik (Python menghitung semua angka & simulasi)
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


# ---------------------------------------------------------------------------
# Helper Pesan & Ekstraksi Konteks
# ---------------------------------------------------------------------------

def extract_clean_text(content: Any) -> str:
    """Ekstrak teks bersih dari berbagai format output LangChain / Gemini / OpenAI."""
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


def _extract_pdf_text_fallback(raw_bytes: bytes) -> str:
    """Ekstrak teks PDF lokal via pypdf untuk model yang tidak menerima PDF biner."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        pages_text = [p.extract_text() or "" for p in reader.pages]
        return "\n\n".join(t.strip() for t in pages_text if t.strip())
    except Exception:
        return ""


def _resolve_mime(file_name: str, raw_mime: str) -> str:
    """Resolve MIME type using filename extension fallback when browser omits it."""
    mime = (raw_mime or "").lower().strip()
    if mime and mime != "application/octet-stream":
        return mime
    low = (file_name or "").lower()
    if low.endswith(".png"):
        return "image/png"
    if low.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".pdf"):
        return "application/pdf"
    if low.endswith((".txt", ".csv")):
        return "text/plain"
    return mime


def _build_human_message(
    text: str,
    attached_file: Optional[Dict[str, Any]],
    provider: str,
) -> HumanMessage:
    """Bangun HumanMessage sesuai format multimodal masing-masing provider."""
    if not attached_file:
        return HumanMessage(content=text)

    file_name: str = attached_file.get("name", "dokumen")
    mime = _resolve_mime(file_name, attached_file.get("mime") or "")
    raw_bytes: bytes = attached_file["bytes"]

    if provider == "gemini" and (mime.startswith("image/") or mime == "application/pdf"):
        b64_data = base64.b64encode(raw_bytes).decode("utf-8")
        return HumanMessage(
            content=[
                {"type": "text", "text": text},
                {"type": "media", "mime_type": mime, "data": b64_data},
            ]
        )

    if provider == "nvidia" and mime.startswith("image/"):
        b64_data = base64.b64encode(raw_bytes).decode("utf-8")
        return HumanMessage(
            content=[
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_data}"}},
            ]
        )

    if mime == "application/pdf":
        pdf_text = _extract_pdf_text_fallback(raw_bytes)
        if pdf_text:
            return HumanMessage(
                content=f"{text}\n\n[Isi PDF: {file_name}]\n```\n{pdf_text[:15000]}\n```"
            )
        raise ValueError(f"Provider '{provider}' tidak mendukung PDF hasil scan gambar secara langsung.")

    if mime.startswith("image/"):
        raise ValueError(f"Provider '{provider}' tidak mendukung input gambar untuk OCR.")

    try:
        decoded_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded_text = raw_bytes.decode("latin-1", errors="replace")

    return HumanMessage(
        content=f"{text}\n\n[Lampiran Berkas Teks: {file_name}]\n```\n{decoded_text[:15000]}\n```"
    )


def _create_llm(
    provider: str,
    has_image: bool,
    temperature: float,
    api_key_override: Optional[str] = None,
) -> tuple[Any, str]:
    """Buat instance LangChain ChatModel untuk provider tertentu."""
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        api_key = api_key_override or get_api_key()
        if not api_key:
            raise ValueError("GOOGLE_API_KEY / GEMINI_API_KEY belum terpasang.")
        kwargs: Dict[str, Any] = {
            "model": DEFAULT_MODEL,
            "google_api_key": api_key,
            "timeout": LLM_TIMEOUT_SECONDS,
            "max_retries": 1,
        }
        if not DEFAULT_MODEL.startswith("gemini-3.5"):
            kwargs["temperature"] = temperature
        llm = ChatGoogleGenerativeAI(**kwargs)
        return llm, f"Google Gemini ({DEFAULT_MODEL})"

    if provider == "nvidia":
        from langchain_openai import ChatOpenAI

        api_key = get_nvidia_api_key()
        if not api_key:
            raise ValueError("NVIDIA_API_KEY belum terpasang.")
        model_id = NVIDIA_VISION_MODEL if has_image else NVIDIA_CHAT_MODEL
        llm = ChatOpenAI(
            model=model_id,
            api_key=api_key,
            base_url="https://integrate.api.nvidia.com/v1",
            temperature=temperature,
            max_tokens=2048,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=1,
        )
        return llm, f"NVIDIA NIM ({model_id})"

    if provider == "deepseek":
        from langchain_openai import ChatOpenAI

        api_key = get_deepseek_api_key()
        if not api_key:
            raise ValueError("DEEPSEEK_API_KEY belum terpasang.")
        llm = ChatOpenAI(
            model=DEEPSEEK_MODEL,
            api_key=api_key,
            base_url="https://api.deepseek.com",
            temperature=temperature,
            max_tokens=2048,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=1,
        )
        return llm, f"DeepSeek ({DEEPSEEK_MODEL})"

    raise ValueError(f"Provider tidak dikenal: {provider}")


def _invoke_with_tools(
    llm: Any,
    messages: List[BaseMessage],
) -> tuple[str, List[str]]:
    """Jalankan LLM dengan Tool Calling kalkulator Python (fallback tanpa tools jika ditolak)."""
    tools_used: List[str] = []
    try:
        llm_with_tools = llm.bind_tools(CALCULATOR_TOOLS)
        response = llm_with_tools.invoke(messages)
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
        text = extract_clean_text(response.content).strip()
        if text:
            return text, list(dict.fromkeys(tools_used))
    except Exception as exc:
        # Jika error khusus karena model/provider tidak mendukung tool calling, coba sekali tanpa bind_tools
        err_low = str(exc).lower()
        if "tool" not in err_low and "function" not in err_low:
            raise

    response = llm.invoke(messages)
    return extract_clean_text(response.content).strip(), []


def _iter_provider_attempts(candidates: List[str]) -> List[tuple[str, Optional[str]]]:
    """Ekspansi kandidat provider agar mendukung banyak API key Gemini sekaligus."""
    attempts: List[tuple[str, Optional[str]]] = []
    for prov in candidates:
        if prov == "gemini":
            gkeys = get_gemini_api_keys()
            if not gkeys:
                attempts.append(("gemini", None))
            else:
                for gk in gkeys:
                    attempts.append(("gemini", gk))
        else:
            attempts.append((prov, None))
    return attempts


_DOMAIN_KEYWORDS = {
    "gaji", "upah", "tunjangan", "kontrak", "kerja", "karyawan", "pegawai", "pekerja",
    "perusahaan", "kantor", "hrd", "pkwt", "pkwtt", "phk", "resign", "mundur", "pensiun",
    "dplk", "dppk", "bpjs", "jht", "jp", "jkk", "jkm", "jkp", "pesangon", "upmk", "uph",
    "lembur", "cuti", "slip", "pajak", "pph", "thr", "umr", "umk", "ump", "anuitas",
    "lumpsum", "regulasi", "pasal", "uu", "pp", "pojk", "ojk", "hukum", "hak", "iuran",
    "potongan", "kompensasi", "denda", "masa", "saldo", "cair", "klaim", "manfaat",
    "ketenagakerjaan", "kepegawaian", "cipta", "mutasi", "pisah", "keluar", "uang",
    "pecat", "dirumahkan", "pemberhentian", "kontribusi", "npwp", "ptkp", "simulasi",
}
_GREETING_PHRASES = (
    "halo", "hai", "hello", "hi", "selamat pagi", "selamat siang", "selamat sore",
    "selamat malam", "assalamualaikum", "siapa kamu", "kamu siapa", "bisa apa",
    "hakkerja", "terima kasih", "makasih", "thanks",
)
_EXPLICIT_OOT_PHRASES = (
    "pajak kendaraan", "pajak motor", "pajak mobil", "pajak bumi", "stnk", "sim c", "sim a",
)
_ADMIN_OOT_REPLY = (
    "Mohon maaf, pertanyaan tersebut berada di luar cakupan layanan **HakKerja AI** "
    "(konsultasi hak kepegawaian, DPLK, BPJS Ketenagakerjaan, PKWT, pesangon PHK, dan audit slip gaji Indonesia).\n\n"
    "Untuk pertanyaan atau kebutuhan lain di luar topik ketenagakerjaan, silakan hubungi Admin melalui WhatsApp di "
    "**+62 815-7369-1601** (https://wa.me/6281573691601)."
)


def _is_out_of_domain_query(
    query: str,
    chat_history: List[Dict[str, Any]],
    official_passages: List[Dict[str, Any]],
) -> bool:
    """Deteksi pertanyaan di luar domain sebelum memanggil LLM agar hemat token API."""
    if any(item.get("file") for item in chat_history):
        return False
    user_turns = [item for item in chat_history if item.get("role") == "user"]
    if len(user_turns) > 1:
        return False

    q_low = (query or "").lower().strip()
    if not q_low:
        return False
    if any(phrase in q_low for phrase in _EXPLICIT_OOT_PHRASES):
        return True

    tokens = set(re.findall(r"[a-z0-9]+", q_low))
    if not tokens:
        return False
    if tokens & _DOMAIN_KEYWORDS:
        return False
    if len(tokens) <= 4 and any(g in q_low for g in _GREETING_PHRASES):
        return False

    max_score = max((float(p.get("similarity_score", 0.0)) for p in official_passages), default=0.0)
    return max_score < 0.22


def generate_chat_reply(
    chat_history: List[Dict[str, Any]],
    latest_query: str,
    provider: str = "auto",
    temperature: float = DEFAULT_TEMPERATURE,
) -> tuple[str, List[Dict[str, Any]], List[str], str]:
    """Kirim percakapan ke LLM dengan RAG pasal resmi + Tool Calling + Auto-Fallback.

    Returns:
        Tuple (clean_reply_text, official_passages, tools_used, provider_used_label)
    """
    official_passages = retrieve_official_passages(latest_query, top_k=4)
    if _is_out_of_domain_query(latest_query, chat_history, official_passages):
        return _ADMIN_OOT_REPLY, [], [], "Guardrail Lokal (0 Token)"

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

    recent_history = chat_history[-16:]
    has_image = any(
        _resolve_mime((item.get("file") or {}).get("name", ""), (item.get("file") or {}).get("mime", "")).startswith("image/")
        for item in recent_history
        if item.get("role") == "user"
    )

    candidates = ["gemini", "deepseek", "nvidia"] if provider == "auto" else [provider]
    errors: List[str] = []

    for prov, key_override in _iter_provider_attempts(candidates):
        try:
            llm, label = _create_llm(prov, has_image=has_image, temperature=temperature, api_key_override=key_override)
            messages: List[BaseMessage] = [SystemMessage(content=full_system_prompt)]
            for item in recent_history:
                role = item.get("role")
                if role == "user":
                    messages.append(_build_human_message(item.get("text", ""), item.get("file"), prov))
                elif role == "assistant":
                    messages.append(AIMessage(content=item.get("text", "")))

            reply_text, tools_used = _invoke_with_tools(llm, messages)
            if not reply_text:
                raise ValueError(f"Respons kosong dari {label}")
            return reply_text, official_passages, tools_used, label
        except Exception as exc:
            errors.append(f"{prov}: {exc}")

    raise RuntimeError("Semua provider LLM gagal merespons:\n- " + "\n- ".join(errors))


def extract_slip_data(
    attached_file: Dict[str, Any],
    provider: str = "auto",
) -> tuple[Dict[str, Any], str]:
    """Ekstrak angka kunci dari foto/PDF/teks slip gaji ke JSON terstruktur (Gemini / NVIDIA Vision)."""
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

    resolved_mime = _resolve_mime(attached_file.get("name", ""), attached_file.get("mime") or "")
    is_image = resolved_mime.startswith("image/")
    if provider == "auto":
        candidates = ["gemini", "nvidia"]
    elif provider == "deepseek" and is_image:
        # DeepSeek tidak mendukung input gambar, otomatis arahkan ke Vision provider
        candidates = ["gemini", "nvidia"]
    else:
        candidates = [provider]

    errors: List[str] = []
    for prov, key_override in _iter_provider_attempts(candidates):
        try:
            llm, label = _create_llm(prov, has_image=True, temperature=0.0, api_key_override=key_override)
            msg = _build_human_message(extraction_prompt, attached_file, prov)
            raw = extract_clean_text(llm.invoke([msg]).content).strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            # Ambil blok JSON terluar jika ada teks tambahan
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(0)
            data = json.loads(cleaned)
            return data, label
        except Exception as exc:
            errors.append(f"{prov}: {exc}")

    raise RuntimeError("Gagal mengekstrak dokumen:\n- " + "\n- ".join(errors))
