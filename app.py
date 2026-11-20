import os
import base64
import streamlit as st
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

# Load environment variable
base_dir = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(base_dir, ".env"))
api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")

st.set_page_config(
    page_title="ChatGPT",
    page_icon="💬",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# Minimal CSS: ChatGPT Light Theme
st.markdown("""
<style>
    html, body, [data-testid="stAppViewContainer"], .stApp {
        background-color: #ffffff !important;
        color: #0d0d0d !important;
    }
    .block-container { max-width: 768px !important; padding-top: 2rem !important; padding-bottom: 7rem !important; }
    [data-testid="stSidebar"] { background-color: #f9f9f9 !important; border-right: 1px solid #e5e5e5 !important; }
    .chatgpt-hero { text-align: center; margin-top: 14vh; margin-bottom: 2rem; }
    .chatgpt-hero h1 { font-size: 2rem; font-weight: 600; color: #0d0d0d; margin-bottom: 0.5rem; }
    .chatgpt-hero p { font-size: 0.95rem; color: #737373; }
    [data-testid="stChatMessage"] { background: transparent !important; padding: 1rem 0 !important; border-bottom: 1px solid #f4f4f4 !important; }
    [data-testid="stChatMessage"]:last-child { border-bottom: none !important; }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] {
        background: #f4f4f4 !important; border-radius: 20px !important; padding: 10px 18px !important;
    }
    [data-testid="stBottom"] > div { background: linear-gradient(180deg, rgba(255,255,255,0) 0%, #fff 40%) !important; }
    [data-testid="stChatInput"] { border-radius: 26px !important; border: 1px solid #e5e5e5 !important; background: #f4f4f4 !important; }
    [data-testid="stChatInput"]:focus-within { border-color: #c5c5c5 !important; background: #fff !important; box-shadow: 0 4px 16px rgba(0,0,0,0.06) !important; }
    [data-testid="stChatInput"] button { background: #0d0d0d !important; color: #fff !important; border-radius: 50% !important; border: none !important; }
</style>
""", unsafe_allow_html=True)

def extract_clean_text(content):
    if isinstance(content, str):
        return content
    elif isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict) and "text" in p:
                parts.append(p["text"])
            elif isinstance(p, str):
                parts.append(p)
            elif hasattr(p, "text"):
                parts.append(getattr(p, "text"))
            else:
                parts.append(str(p))
        return "\n\n".join(parts)
    elif hasattr(content, "text"):
        return content.text
    return str(content)

SYSTEM_PROMPT = """Anda adalah Konsultan AI Spesialis Ketenagakerjaan dan Hukum Perburuhan Indonesia yang ramah, profesional, dan solutif.
Bantu pengguna memahami hak dan kewajiban kerja secara terstruktur berlandaskan regulasi resmi Indonesia (UU Cipta Kerja, PP 35/2021, PP 36/2021 jo PP 51/2023, UU 13/2003).
Jika pengguna melampirkan gambar slip gaji atau dokumen kontrak: periksa dan analisis isi di dalamnya secara cermat."""

LOCKED_MODEL = "gemini-3.5-flash-lite"
LOCKED_TEMPERATURE = 2.0

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "selected_suggestion" not in st.session_state:
    st.session_state.selected_suggestion = None
if "pending_file" not in st.session_state:
    st.session_state.pending_file = None

# Sidebar
with st.sidebar:
    if st.button("＋ Chat baru", use_container_width=True):
        st.session_state.chat_history = []
        st.session_state.selected_suggestion = None
        st.session_state.pending_file = None
        st.rerun()

    st.divider()
    st.markdown("**📎 Lampirkan Berkas**")
    uploaded = st.file_uploader(
        "Pilih file", type=["png", "jpg", "jpeg", "webp", "pdf", "txt"],
        label_visibility="collapsed", key="sidebar_file"
    )
    if uploaded:
        st.session_state.pending_file = {
            "name": uploaded.name,
            "bytes": uploaded.getvalue(),
            "mime": uploaded.type or "application/octet-stream"
        }

# Welcome
if len(st.session_state.chat_history) == 0:
    st.markdown("""
    <div class="chatgpt-hero">
        <h1>Ada yang bisa saya bantu?</h1>
        <p>Tanyakan seputar hukum perburuhan, pesangon, upah lembur, atau lampirkan dokumen via sidebar</p>
    </div>
    """, unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("💰 Kompensasi PKWT\nRumus uang kompensasi akhir kontrak", use_container_width=True):
            st.session_state.selected_suggestion = "Bagaimana rumus resmi perhitungan uang kompensasi bagi pekerja kontrak (PKWT) yang masa kerjanya telah selesai menurut PP 35 Tahun 2021?"
        if st.button("⏱️ Upah Lembur\nBatas jam kerja dan tarif lembur", use_container_width=True):
            st.session_state.selected_suggestion = "Berapa ketentuan batas maksimal jam kerja dan rumus resmi perhitungan upah lembur menurut regulasi ketenagakerjaan di Indonesia?"
    with c2:
        if st.button("📄 PKWT vs PKWTT\nPerbandingan karyawan tetap vs kontrak", use_container_width=True):
            st.session_state.selected_suggestion = "Apa perbedaan mendasar antara perjanjian kerja waktu tertentu (PKWT) dan tidak tertentu (PKWTT) dari segi hak dan kewajiban?"
        if st.button("⚖️ Alur PHK\nBipartit, mediasi disnaker, dan PHI", use_container_width=True):
            st.session_state.selected_suggestion = "Jelaskan langkah resmi penyelesaian perselisihan PHK dari perundingan Bipartit, mediasi Tripartit Disnaker, hingga PHI."

# Render history
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        if msg.get("file"):
            f = msg["file"]
            if "image" in f.get("mime", ""):
                st.image(f["bytes"], caption=f["name"], width=320)
            else:
                st.caption(f"📎 {f['name']}")
        st.markdown(msg["text"])

# Pending file indicator
if st.session_state.pending_file:
    f = st.session_state.pending_file
    icon = "🖼️" if "image" in f["mime"] else "📄"
    st.info(f"{icon} Berkas siap dikirim: **{f['name']}** — ketik pesan lalu Enter, atau langsung Enter untuk analisis otomatis.")

# Native chat_input — simple, clean, Enter = kirim
user_query = st.chat_input("Tanyakan apa saja...")

if st.session_state.selected_suggestion:
    user_query = st.session_state.selected_suggestion
    st.session_state.selected_suggestion = None

# Jika ada file tapi user hanya tekan Enter tanpa teks
if user_query is None and st.session_state.pending_file:
    pass  # Tunggu user kirim via chat_input

if user_query:
    if not api_key:
        st.error("⚠️ GOOGLE_API_KEY belum terpasang di file .env.")
    else:
        current_file = st.session_state.pending_file
        st.session_state.pending_file = None

        st.session_state.chat_history.append({"role": "user", "text": user_query, "file": current_file})
        with st.chat_message("user"):
            if current_file:
                if "image" in current_file["mime"]:
                    st.image(current_file["bytes"], caption=current_file["name"], width=320)
                else:
                    st.caption(f"📎 {current_file['name']}")
            st.markdown(user_query)

        messages = [SystemMessage(content=SYSTEM_PROMPT)]
        for item in st.session_state.chat_history:
            if item["role"] == "user":
                if item.get("file") and "image" in item["file"].get("mime", ""):
                    b64 = base64.b64encode(item["file"]["bytes"]).decode("utf-8")
                    messages.append(HumanMessage(content=[
                        {"type": "text", "text": item["text"]},
                        {"type": "media", "mime_type": item["file"]["mime"], "data": b64}
                    ]))
                else:
                    messages.append(HumanMessage(content=item["text"]))
            elif item["role"] == "assistant":
                messages.append(AIMessage(content=item["text"]))

        with st.chat_message("assistant"):
            with st.spinner("Sedang berpikir..."):
                try:
                    llm = ChatGoogleGenerativeAI(
                        model=LOCKED_MODEL, google_api_key=api_key, temperature=LOCKED_TEMPERATURE
                    )
                    response = llm.invoke(messages)
                    clean_reply = extract_clean_text(response.content)
                    st.markdown(clean_reply)
                    st.session_state.chat_history.append({"role": "assistant", "text": clean_reply})
                    st.rerun()
                except Exception as e:
                    st.error(f"Gagal memproses: {e}")
