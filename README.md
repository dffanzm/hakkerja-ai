# HakKerja AI — Konsultan Hak Kepegawaian & Ketenagakerjaan Indonesia

Proyek UAS Mata Kuliah **Sains Data**: asisten cerdas dan simulator hak kepegawaian berbasis **Google Gemini**, **LangChain**, **basis pengetahuan regulasi terstruktur**, dan **Streamlit**.

## Latar Belakang & Permasalahan (Real Case)
Banyak pekerja di Indonesia masih kesulitan memahami dan menghitung hak-hak kepegawaian serta manfaat purna kerja, terutama:
- **DPLK (Dana Pensiun Lembaga Keuangan)** & Dana Pensiun: cara kerja iuran pasti, proyeksi saldo majemuk, pajak PPh 21 Final (PP 68/2009), serta aturan pencairan 20% sekaligus vs 80% anuitas (POJK 27/2023).
- **BPJS Ketenagakerjaan (BPJS TK)**: rincian potongan pekerja vs tanggungan perusahaan untuk JHT, JP (termasuk batas atas upah JP), JKK, JKM, dan JKP.
- **Pesangon & Hak PHK**: perhitungan Uang Pesangon (UP), UPMK, UPH, dan pajak pesangon berdasarkan alasan PHK (UU Cipta Kerja & PP 35/2021).
- **Uang Kompensasi PKWT & Audit Slip**: memeriksa apakah nominal yang tertera di slip gaji atau slip kompensasi sudah sesuai regulasi.

## Fitur Utama
1. **Konsultasi AI Berbasis Basis Pengetahuan (Lightweight RAG)**
   - Mengambil konteks regulasi relevan dari `data/knowledge_base/regulasi_ketenagakerjaan.json` sebelum dikirim ke Gemini agar jawaban akurat, terstruktur, dan mencantumkan dasar hukum.
2. **Audit Dokumen Multimodal**
   - Mendukung lampiran gambar (`PNG/JPG/WEBP`), `PDF`, dan `TXT` (slip gaji, mutasi DPLK/JHT, surat kontrak PKWT/PHK).
3. **Kalkulator Hak Kepegawaian Deterministik**
   - Simulasi proyeksi **DPLK** + grafik pertumbuhan saldo + estimasi pajak & status anuitas.
   - Kalkulator iuran **BPJS Ketenagakerjaan** (JHT, JP, JKK, JKM).
   - Kalkulator **Pesangon PHK** (UP, UPMK, UPH, PPh 21 Final).
   - Kalkulator **Kompensasi PKWT** + cek selisih nominal transfer.

## Struktur Proyek
```text
uas-sains-data/
├── .streamlit/
│   └── config.toml                          # Konfigurasi tema Streamlit
├── assets/
│   └── sample_slip_pkwt.png                 # Contoh berkas untuk uji audit multimodal
├── data/
│   └── knowledge_base/
│       └── regulasi_ketenagakerjaan.json    # Basis pengetahuan regulasi terstruktur
├── docs/
│   └── lembar_kerja_uas_sains_data.docx     # Lembar kerja CRISP-DM UAS
├── src/
│   ├── __init__.py
│   ├── config.py                            # Konfigurasi env, path, dan konstanta
│   ├── calculators.py                       # Kalkulator DPLK, BPJS TK, Pesangon, PKWT
│   ├── knowledge.py                         # Loader & retriever basis pengetahuan
│   ├── prompts.py                           # System prompt & contoh pertanyaan cepat
│   └── llm_service.py                       # Layanan LangChain + Gemini multimodal
├── app.py                                   # Entry point aplikasi Streamlit
├── .env.example                             # Template environment variable
├── requirements.txt                         # Daftar dependensi Python
└── README.md
```

## Cara Menjalankan

1. **Aktifkan virtual environment & instal dependensi:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Siapkan `.env`:**
   Salin `.env.example` menjadi `.env` lalu isi `GOOGLE_API_KEY` dan `GEMINI_API_KEY`.

3. **Jalankan aplikasi:**
   ```powershell
   streamlit run app.py
   ```

## Deploy Gratis ke Streamlit Community Cloud

1. **Push repositori ke GitHub** (pastikan file `.env` tidak ikut ter-upload karena sudah ada di `.gitignore`).
2. Buka [share.streamlit.io](https://share.streamlit.io) dan login dengan akun GitHub Anda.
3. Klik **Create app** → pilih repositori `uas-sains-data`, branch `main`, dan main file path `app.py`.
4. Buka **Advanced settings** → bagian **Secrets**, lalu isi:
   ```toml
   GOOGLE_API_KEY = "MASUKKAN_API_KEY_GEMINI_ANDA"
   ```
5. Klik **Deploy!** — aplikasi akan langsung aktif dengan URL publik `https://....streamlit.app`.

> **Catatan:** Aplikasi ini dibuat untuk tujuan edukasi dan simulasi awal. Untuk keputusan hukum atau perpajakan final, tetap verifikasi bersama HRD, pengelola DPLK, atau BPJS Ketenagakerjaan.
