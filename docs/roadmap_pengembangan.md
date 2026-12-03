# Roadmap Pengembangan Berikutnya (`dev-daffa`)

Catatan fitur yang sudah direncanakan untuk pengembangan tahap selanjutnya:

## 1. Multi-Provider LLM Auto-Fallback & Model Switcher
- **Tujuan**: Mencegah aplikasi error saat kuota/token Gemini habis (`429 ResourceExhausted`).
- **Arsitektur**:
  - **Primary**: Google Gemini (`gemini-3.5-flash-lite`) — untuk Chat + OCR Vision.
  - **Fallback / Switcher**: OpenRouter (`openrouter.ai/api/v1`) dan/atau NVIDIA NIM (`integrate.api.nvidia.com/v1`) menggunakan `ChatOpenAI` (*OpenAI-compatible API*).
  - Untuk cadangan OCR slip gaji, prioritaskan model berlabel **Vision / Multimodal** (misalnya `qwen/qwen2.5-vl-72b-instruct:free`, `google/gemini-2.0-flash-exp:free`, atau `nvidia/nemotron-nano-12b-v2-vl`).
- **Status**: Menunggu API key OpenRouter / NVIDIA NIM.

## 2. Sistem Langganan (Free vs Pro) & Batch Multi-PDF Audit
- **Tujuan**: Model bisnis Freemium SaaS untuk pekerja individu (Free) dan HRD/konsultan (Pro).
- **Rancangan Tier**:
  - **Free Tier**: Konsultasi AI, Kalkulator & Monte Carlo DPLK, serta upload maksimal **1 dokumen** per sesi.
  - **Pro / HRD Tier (Langganan)**:
    - **Batch Multi-PDF Audit**: Upload banyak PDF slip gaji / kontrak PKWT sekaligus → ekstraksi otomatis ke JSON → rekap dalam 1 tabel + deteksi anomali + ekspor CSV.
    - **Audit Massal CSV tanpa batas baris** & akses prioritas model cadangan.
- **Status**: Dicatat untuk diimplementasikan di `dev-daffa`.
