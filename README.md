# UAS Sains Data: Konsultan AI Ketenagakerjaan & Hukum Perburuhan Indonesia

Aplikasi asisten cerdas berbasis AI generatif (**Google Gemini**, **LangChain**, dan **Streamlit**) yang dirancang untuk membantu konsultasi seputar regulasi dan hukum ketenagakerjaan Indonesia (UU Cipta Kerja, PP 35/2021, PP 36/2021 jo PP 51/2023, UU 13/2003).

Aplikasi ini juga dilengkapi fitur multimodal untuk menganalisis slip gaji, dokumen kontrak kerja (PKWT), atau berkas lainnya.

---

## 🚀 Fitur Utama
- **Tanya Jawab Regulasi & Hukum Kerja**: Memberikan analisis dan jawaban berbasis landasan hukum ketenagakerjaan resmi Indonesia.
- **Analisis Dokumen / Slip Gaji (Multimodal)**: Mampu membaca dan menganalisis berkas gambar (slip gaji, surat kontrak kerja) secara langsung.
- **Kalkulasi & Simulasi**: Membantu pemahaman rumus uang kompensasi PKWT, upah lembur, pesangon, dan alur perselisihan kerja (Bipartit, Tripartit, PHI).
- **Antarmuka Interaktif**: Menggunakan antarmuka Streamlit yang bersih, responsif, dan mudah digunakan.

---

## 🛠️ Instalasi & Menjalankan Aplikasi

1. **Clone repositori ini:**
   ```bash
   git clone https://github.com/joelaey/uas-sains-data.git
   cd uas-sains-data
   ```

2. **Buat dan aktifkan virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # macOS / Linux
   # atau untuk Windows: .venv\Scripts\activate
   ```

3. **Install dependensi:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Konfigurasi API Key:**
   Salin berkas `.env.example` menjadi `.env`:
   ```bash
   cp .env.example .env
   ```
   Lalu masukkan Google Gemini API Key Anda:
   ```env
   GOOGLE_API_KEY=your_actual_api_key
   ```

5. **Jalankan aplikasi:**
   ```bash
   streamlit run app.py
   ```

