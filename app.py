"""Entry point Streamlit untuk HakKerja AI — Konsultan & Analitik Hak Kepegawaian Indonesia."""

from __future__ import annotations

import pandas as pd
import streamlit as st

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
    format_rupiah,
)
from src.config import (
    APP_NAME,
    APP_SUBTITLE,
    DEFAULT_BPJS_JP_WAGE_CAP,
    SAMPLE_PAYROLL_CSV_PATH,
    SAMPLE_SLIP_PATH,
)
from src.knowledge import load_corpus_stats, retrieve_official_passages
from src.llm_service import (
    PROVIDER_LABELS,
    extract_slip_data,
    generate_chat_reply,
    get_provider_status,
)
from src.prompts import SUGGESTED_PROMPTS

st.set_page_config(
    page_title=f"{APP_NAME} — Konsultan & Analitik Hak Kepegawaian",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Baseline UI styling: flat surface, single emerald accent (#10a37f), tabular-nums for financial data
st.markdown(
    """
<style>
    .block-container { max-width: 1120px; padding-top: 1.75rem; padding-bottom: 5rem; }
    h1, h2, h3 { text-wrap: balance; letter-spacing: normal; }
    p, li { text-wrap: pretty; }
    [data-testid="stMetricValue"], table, td, th {
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 0.85rem 1rem;
    }
    [data-testid="stSidebar"] {
        border-right: 1px solid #e2e8f0;
    }
</style>
""",
    unsafe_allow_html=True,
)


def _init_session_state() -> None:
    defaults = {
        "chat_history": [],
        "selected_suggestion": None,
        "pending_file": None,
        "extracted_slip": None,
        "nav_page": "Konsultasi AI",
        "llm_provider": "auto",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _render_sidebar() -> str:
    with st.sidebar:
        st.title(APP_NAME)
        st.caption(APP_SUBTITLE)

        pages = [
            "Konsultasi AI",
            "Kalkulator & Monte Carlo",
            "Audit Massal CSV",
            "Korpus Regulasi Resmi",
        ]
        current_idx = pages.index(st.session_state.nav_page) if st.session_state.nav_page in pages else 0
        selected = st.radio("Menu Utama", options=pages, index=current_idx)
        st.session_state.nav_page = selected

        st.divider()
        st.markdown("**Model & Fallback AI**")
        provider_keys = list(PROVIDER_LABELS.keys())
        cur_prov = st.session_state.llm_provider if st.session_state.llm_provider in provider_keys else "auto"
        st.session_state.llm_provider = st.selectbox(
            "Provider LLM",
            options=provider_keys,
            index=provider_keys.index(cur_prov),
            format_func=lambda k: PROVIDER_LABELS[k],
            label_visibility="collapsed",
        )
        p_status = get_provider_status()
        status_badges = " · ".join(
            f"{name} {'✓' if ok else '✗'}"
            for name, ok in [("Gemini", p_status["gemini"]), ("NVIDIA", p_status["nvidia"]), ("DeepSeek", p_status["deepseek"])]
        )
        st.caption(f"API Aktif: {status_badges}")

        st.divider()
        if selected == "Konsultasi AI":
            if st.button("＋ Chat Baru", use_container_width=True):
                st.session_state.chat_history = []
                st.session_state.selected_suggestion = None
                st.session_state.pending_file = None
                st.rerun()

            st.markdown("**Lampirkan Slip / Dokumen**")
            st.caption("Mendukung PNG, JPG, WEBP, PDF, dan TXT.")
            uploaded = st.file_uploader(
                "Pilih berkas",
                type=["png", "jpg", "jpeg", "webp", "pdf", "txt"],
                label_visibility="collapsed",
                key="sidebar_file_uploader",
            )
            if uploaded is not None:
                st.session_state.pending_file = {
                    "name": uploaded.name,
                    "bytes": uploaded.getvalue(),
                    "mime": uploaded.type or "application/octet-stream",
                }

            if SAMPLE_SLIP_PATH.exists():
                if st.button("Muat Contoh Slip PKWT", use_container_width=True):
                    st.session_state.pending_file = {
                        "name": SAMPLE_SLIP_PATH.name,
                        "bytes": SAMPLE_SLIP_PATH.read_bytes(),
                        "mime": "image/png",
                    }
                    st.rerun()

        if st.session_state.extracted_slip:
            slip = st.session_state.extracted_slip
            st.success(
                f"Data slip aktif: **{slip.get('nama_karyawan') or 'Karyawan'}** "
                f"(Upah Pokok {format_rupiah(slip.get('upah_pokok', 0))})"
            )
            if st.button("Hapus Data Slip Aktif", use_container_width=True):
                st.session_state.extracted_slip = None
                st.rerun()

        st.divider()
        stats = load_corpus_stats()
        st.caption(
            f"Basis Data Resmi: **{stats.get('total_pdf_documents', 0)} PDF** "
            f"({stats.get('total_pages', 0)} halaman, {stats.get('total_chunks', 0)} pasal) "
            "dari JDIH BPK RI & OJK RI."
        )
    return selected


def _send_query_to_assistant(user_query: str) -> None:
    p_status = get_provider_status()
    if not any(p_status.values()):
        st.error("Belum ada API key yang terpasang (GOOGLE_API_KEY / NVIDIA_API_KEY / DEEPSEEK_API_KEY) di `.env` atau Secrets.")
        return

    current_file = st.session_state.pending_file
    st.session_state.pending_file = None

    st.session_state.chat_history.append({"role": "user", "text": user_query, "file": current_file})

    with st.chat_message("user"):
        if current_file:
            if "image" in current_file.get("mime", ""):
                st.image(current_file["bytes"], caption=current_file["name"], width=320)
            else:
                st.caption(f"Lampiran: {current_file['name']}")
        st.markdown(user_query)

    with st.chat_message("assistant"):
        with st.spinner("Mencari pasal resmi & menghitung dengan Python..."):
            try:
                reply, refs, tools_used, provider_used = generate_chat_reply(
                    chat_history=st.session_state.chat_history,
                    latest_query=user_query,
                    provider=st.session_state.llm_provider,
                )
                st.markdown(reply)
                meta_parts = [f"Model: `{provider_used}`"]
                if tools_used:
                    meta_parts.append(f"Kalkulator Python: `{', '.join(tools_used)}`")
                st.caption(" | ".join(meta_parts))

                formatted_refs = [
                    {
                        "label": f"{doc.get('regulation_title', '')} — {doc.get('pasal', '')} (Hal. {doc.get('page', '?')})",
                        "score": doc.get("similarity_score", 0.0),
                        "url": doc.get("detail_url", ""),
                    }
                    for doc in refs
                ]
                if formatted_refs:
                    with st.expander(f"Sitasi Pasal Resmi ({len(formatted_refs)} rujukan TF-IDF)"):
                        for ref in formatted_refs:
                            st.markdown(
                                f"- [{ref['label']}]({ref['url']}) — *skor kemiripan: `{ref['score']:.3f}`*"
                            )

                st.session_state.chat_history.append(
                    {
                        "role": "assistant",
                        "text": reply,
                        "refs": formatted_refs,
                        "tools": tools_used,
                        "provider": provider_used,
                    }
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Gagal memproses permintaan: {exc}")


def _render_chat_page() -> None:
    if not st.session_state.chat_history:
        st.header("Konsultasi AI Hak Kepegawaian")
        st.write(
            "Tanyakan langsung dengan angka Anda (misal: *'Gaji saya 8 juta, kerja 6 tahun, "
            "berapa pesangon & DPLK saya?'*) atau lampirkan foto/PDF slip gaji di sidebar."
        )

        col1, col2 = st.columns(2)
        for idx, item in enumerate(SUGGESTED_PROMPTS):
            target_col = col1 if idx % 2 == 0 else col2
            with target_col:
                label = f"**{item['title']}**\n\n{item['subtitle']}"
                if st.button(label, key=f"suggestion_{idx}", use_container_width=True):
                    st.session_state.selected_suggestion = item["prompt"]
                    st.rerun()

    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            attached = msg.get("file")
            if attached:
                if "image" in attached.get("mime", ""):
                    st.image(attached["bytes"], caption=attached["name"], width=320)
                else:
                    st.caption(f"Lampiran: {attached['name']}")
            st.markdown(msg["text"])
            meta_parts = []
            if msg.get("provider"):
                meta_parts.append(f"Model: `{msg['provider']}`")
            if msg.get("tools"):
                meta_parts.append(f"Kalkulator Python: `{', '.join(msg['tools'])}`")
            if meta_parts:
                st.caption(" | ".join(meta_parts))
            if msg.get("refs"):
                with st.expander(f"Sitasi Pasal Resmi ({len(msg['refs'])} rujukan TF-IDF)"):
                    for ref in msg["refs"]:
                        if isinstance(ref, dict):
                            st.markdown(
                                f"- [{ref['label']}]({ref['url']}) — *skor kemiripan: `{ref['score']:.3f}`*"
                            )
                        else:
                            st.markdown(f"- {ref}")

    if st.session_state.pending_file:
        f = st.session_state.pending_file
        info_col, btn_chat, btn_extract = st.columns([3.2, 1.4, 1.6])
        with info_col:
            st.info(f"Berkas siap diproses: **{f['name']}**")
        with btn_chat:
            if st.button("Audit via Chat AI", use_container_width=True):
                st.session_state.selected_suggestion = (
                    "Tolong periksa dan audit dokumen/slip yang saya lampirkan ini. "
                    "Ekstrak angka pentingnya, hitung ulang dengan kalkulator resmi, "
                    "dan jelaskan jika ada selisih."
                )
                st.rerun()
        with btn_extract:
            if st.button("Ekstrak ke Kalkulator", use_container_width=True, type="primary"):
                with st.spinner("Membaca angka slip ke format terstruktur..."):
                    try:
                        slip_json, _prov = extract_slip_data(f, provider=st.session_state.llm_provider)
                        st.session_state.extracted_slip = slip_json
                        st.session_state.nav_page = "Kalkulator & Monte Carlo"
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Gagal mengekstrak slip: {exc}")

    user_query = st.chat_input("Tanyakan gaji, DPLK, BPJS TK, pesangon, atau PKWT Anda...")
    if st.session_state.selected_suggestion:
        user_query = st.session_state.selected_suggestion
        st.session_state.selected_suggestion = None

    if user_query:
        _send_query_to_assistant(user_query)


def _render_calculators_page() -> None:
    st.header("Kalkulator & Simulasi Monte Carlo")
    st.caption("Semua angka dihitung deterministik / stokastik oleh Python (NumPy & rumus regulasi resmi).")

    slip = st.session_state.extracted_slip or {}
    if slip:
        st.info(
            f"Form di bawah otomatis terisi dari slip **{slip.get('nama_karyawan') or 'Karyawan'}**: "
            f"{slip.get('ringkasan_dokumen', '')}"
        )

    default_upah_pokok = int(slip.get("upah_pokok") or 6_000_000)
    default_tunj_tetap = int(slip.get("tunjangan_tetap") or 1_500_000)
    default_upah_tetap = default_upah_pokok + default_tunj_tetap
    default_masa_bulan = int(slip.get("masa_kerja_bulan") or 12)
    default_iuran_dplk = int(slip.get("iuran_dplk_bulanan") or 250_000)
    default_komp_bayar = int(slip.get("nominal_kompensasi_dibayar") or 0)

    tab_mc, tab_bpjs, tab_pesangon, tab_pkwt = st.tabs(
        [
            "Simulasi Monte Carlo DPLK",
            "BPJS Ketenagakerjaan",
            "Pesangon PHK",
            "Kompensasi PKWT",
        ]
    )

    with tab_mc:
        st.subheader("Simulasi Monte Carlo DPLK (1.000 Skenario Pasar + Inflasi)")
        c1, c2 = st.columns(2)
        with c1:
            saldo_awal = st.number_input("Saldo Awal DPLK (Rp)", min_value=0, value=10_000_000, step=1_000_000)
            iuran_pekerja = st.number_input(
                "Iuran Pekerja / Bulan (Rp)", min_value=0, value=default_iuran_dplk, step=50_000
            )
            iuran_perusahaan = st.number_input(
                "Iuran Perusahaan / Bulan (Rp)", min_value=0, value=250_000, step=50_000
            )
            target_dana = st.number_input(
                "Target Dana Pensiun (Rp)", min_value=10_000_000, value=300_000_000, step=25_000_000
            )
        with c2:
            profil_label = st.selectbox("Profil Paket Investasi DPLK", list(DPLK_RISK_PROFILES.keys()), index=1)
            lama_tahun = st.slider("Lama Menabung Hingga Pensiun (Tahun)", min_value=1, max_value=40, value=20)
            inflasi_pct = st.slider("Asumsi Inflasi Tahunan (%)", min_value=1.0, max_value=8.0, value=3.5, step=0.5)
            n_sim = st.select_slider("Jumlah Skenario Monte Carlo", options=[500, 1000, 2000], value=1000)

        mean_ret, vol = DPLK_RISK_PROFILES[profil_label]
        mc = run_dplk_monte_carlo(
            saldo_awal=saldo_awal,
            iuran_pekerja_bulanan=iuran_pekerja,
            iuran_perusahaan_bulanan=iuran_perusahaan,
            lama_tahun=lama_tahun,
            mean_return=mean_ret,
            volatility=vol,
            inflasi_tahunan=inflasi_pct / 100.0,
            target_dana=target_dana,
            n_simulations=n_sim,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Pesimis (P10)", format_rupiah(mc.p10_nominal), f"Riil: {format_rupiah(mc.p10_riil)}")
        m2.metric("Normal / Median (P50)", format_rupiah(mc.p50_nominal), f"Riil: {format_rupiah(mc.p50_riil)}")
        m3.metric("Optimis (P90)", format_rupiah(mc.p90_nominal), f"Riil: {format_rupiah(mc.p90_riil)}")
        m4.metric("Peluang Capai Target", f"{mc.probabilitas_capai_target_pct:.1f}%", f"Target {format_rupiah(target_dana)}")

        st.caption(
            f"Total Setoran Pokok: **{format_rupiah(mc.total_pokok_setoran)}** | "
            f"Estimasi PPh 21 Final pada P50 (PP 68/2009): **{format_rupiah(mc.pph21_p50)}** | "
            f"Terima Bersih P50 (Lumpsum): **{format_rupiah(mc.p50_neto_lumpsum)}**."
        )
        if mc.wajib_anuitas_p50:
            st.warning(
                "Pada skenario Normal (P50), 80% saldo melebihi Rp500 juta sehingga pencairan wajib "
                "mengikuti skema maksimal 20% sekaligus dan 80% dibayarkan berkala/anuitas (POJK 27/2023)."
            )
        else:
            st.success(
                "Pada skenario Normal (P50), 80% saldo berada di bawah Rp500 juta sehingga umumnya "
                "dapat dicairkan sekaligus (lumpsum) saat memasuki usia pensiun."
            )

        chart_df = mc.yearly_percentiles.set_index("Tahun")
        st.line_chart(chart_df[["Setoran Pokok", "Pesimis (P10)", "Normal (P50)", "Optimis (P90)"]])

    with tab_bpjs:
        st.subheader("Rincian Iuran BPJS Ketenagakerjaan (PP 44-46/2015)")
        c1, c2 = st.columns(2)
        with c1:
            upah_bpjs = st.number_input(
                "Upah Pokok + Tunjangan Tetap / Bulan (Rp)",
                min_value=0,
                value=default_upah_tetap,
                step=500_000,
            )
            risiko_label = st.selectbox("Tingkat Risiko Usaha (JKK)", list(JKK_RISK_TIERS.keys()))
        with c2:
            ikut_jp = st.checkbox("Ikut Program Jaminan Pensiun (JP)", value=True)
            jp_cap = st.number_input(
                "Batas Atas Upah JP (Rp)",
                min_value=1_000_000,
                value=DEFAULT_BPJS_JP_WAGE_CAP,
                step=100_000,
            )

        bpjs = calculate_bpjs_tk(
            upah_tetap=upah_bpjs,
            jkk_rate=JKK_RISK_TIERS[risiko_label],
            ikut_jp=ikut_jp,
            jp_wage_cap=jp_cap,
        )

        m1, m2, m3 = st.columns(3)
        m1.metric("Potongan Gaji Pekerja / Bulan", format_rupiah(bpjs.total_potongan_pekerja_bulanan))
        m2.metric("Ditanggung Perusahaan / Bulan", format_rupiah(bpjs.total_tanggungan_perusahaan_bulanan))
        m3.metric("Akumulasi Pokok JHT / Tahun", format_rupiah(bpjs.akumulasi_jht_tahunan_pokok))

        pot_di_slip = int(slip.get("potongan_bpjs_tk_di_slip") or 0)
        if pot_di_slip > 0:
            selisih_bpjs = pot_di_slip - bpjs.total_potongan_pekerja_bulanan
            if abs(selisih_bpjs) <= 1000:
                st.success(f"Potongan di slip ({format_rupiah(pot_di_slip)}) sudah sesuai regulasi.")
            else:
                st.error(
                    f"Potongan di slip ({format_rupiah(pot_di_slip)}) berbeda "
                    f"{format_rupiah(abs(selisih_bpjs))} dari hitungan resmi."
                )

        df_bpjs = pd.DataFrame(
            [
                {"Program": "JHT (5,7%)", "Porsi Perusahaan": format_rupiah(bpjs.jht_perusahaan), "Potongan Pekerja": format_rupiah(bpjs.jht_pekerja)},
                {"Program": "JP (3,0% dg batas upah)", "Porsi Perusahaan": format_rupiah(bpjs.jp_perusahaan), "Potongan Pekerja": format_rupiah(bpjs.jp_pekerja)},
                {"Program": "JKK (sesuai risiko)", "Porsi Perusahaan": format_rupiah(bpjs.jkk_perusahaan), "Potongan Pekerja": "Rp0"},
                {"Program": "JKM (0,30%)", "Porsi Perusahaan": format_rupiah(bpjs.jkm_perusahaan), "Potongan Pekerja": "Rp0"},
            ]
        )
        st.dataframe(df_bpjs, use_container_width=True, hide_index=True)

    with tab_pesangon:
        st.subheader("Kalkulator Pesangon PHK (PP 35/2021 & PP 68/2009)")
        c1, c2 = st.columns(2)
        with c1:
            upah_phk = st.number_input(
                "Upah Tetap / Bulan (Rp)", min_value=0, value=default_upah_tetap, step=500_000, key="phk_upah"
            )
            masa_kerja = st.number_input(
                "Masa Kerja (Tahun)",
                min_value=0.0,
                max_value=45.0,
                value=max(1.0, round(default_masa_bulan / 12.0, 1)),
                step=0.5,
            )
        with c2:
            alasan = st.selectbox("Alasan PHK", list(PHK_REASONS.keys()))
            uph_val = st.number_input("Estimasi Uang Penggantian Hak / UPH (Rp)", min_value=0, value=0, step=250_000)

        psg = calculate_pesangon(
            upah_tetap=upah_phk,
            masa_kerja_tahun=masa_kerja,
            alasan_phk=alasan,
            nominal_uph=uph_val,
        )

        st.caption(f"Dasar Hukum: **{psg.dasar_hukum}**")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(f"Uang Pesangon ({psg.pengali_up}x {psg.bulan_up_dasar} bln)", format_rupiah(psg.nominal_up))
        m2.metric(f"UPMK ({psg.pengali_upmk}x {psg.bulan_upmk_dasar} bln)", format_rupiah(psg.nominal_upmk))
        m3.metric("PPh 21 Final Pesangon", format_rupiah(psg.estimasi_pph21))
        m4.metric("Estimasi Terima Bersih", format_rupiah(psg.total_neto))

    with tab_pkwt:
        st.subheader("Kalkulator Uang Kompensasi PKWT (PP 35/2021 Pasal 16)")
        c1, c2 = st.columns(2)
        with c1:
            upah_pokok_pkwt = st.number_input(
                "Upah Pokok (Rp)", min_value=0, value=default_upah_pokok, step=250_000
            )
            tunjangan_tetap_pkwt = st.number_input(
                "Tunjangan Tetap (Rp)", min_value=0, value=default_tunj_tetap, step=250_000
            )
        with c2:
            masa_bulan_pkwt = st.number_input(
                "Masa Kerja Kontrak (Bulan)", min_value=1, max_value=60, value=default_masa_bulan, step=1
            )
            nominal_transfer = st.number_input(
                "Nominal Ditransfer Perusahaan (Opsional, Rp)",
                min_value=0,
                value=default_komp_bayar,
                step=250_000,
            )

        pkwt = calculate_pkwt_compensation(
            upah_pokok=upah_pokok_pkwt,
            tunjangan_tetap=tunjangan_tetap_pkwt,
            masa_kerja_bulan=masa_bulan_pkwt,
        )

        m1, m2 = st.columns(2)
        m1.metric("Dasar Upah (Pokok + Tunj. Tetap)", format_rupiah(pkwt.dasar_upah))
        m2.metric("Hak Uang Kompensasi PKWT", format_rupiah(pkwt.uang_kompensasi))

        if nominal_transfer > 0:
            selisih = nominal_transfer - pkwt.uang_kompensasi
            if selisih < 0:
                st.error(f"Nominal transfer kurang sebesar **{format_rupiah(abs(selisih))}** dari hak kompensasi resmi.")
            elif selisih > 0:
                st.success(f"Nominal transfer lebih besar **{format_rupiah(selisih)}** dari minimum regulasi.")
            else:
                st.success("Nominal transfer sudah tepat sesuai rumus PP 35/2021 Pasal 16.")


def _render_csv_audit_page() -> None:
    st.header("Audit Massal Dataset Payroll (CSV EDA & Deteksi Anomali)")
    st.caption(
        "Analisis data banyak karyawan sekaligus untuk mendeteksi kesalahan potongan BPJS TK "
        "(seperti lupa batas atas upah JP) dan kurang bayar kompensasi PKWT."
    )

    c_up, c_sample = st.columns([3, 1.5])
    with c_up:
        csv_file = st.file_uploader("Upload file CSV payroll", type=["csv"], label_visibility="collapsed")
    with c_sample:
        use_sample = st.button("Gunakan Dataset Contoh (30 Karyawan)", use_container_width=True, type="primary")

    if "audit_df_input" not in st.session_state:
        if SAMPLE_PAYROLL_CSV_PATH.exists():
            st.session_state.audit_df_input = pd.read_csv(SAMPLE_PAYROLL_CSV_PATH)
        else:
            st.session_state.audit_df_input = generate_sample_payroll_csv(SAMPLE_PAYROLL_CSV_PATH)

    if csv_file is not None:
        st.session_state.audit_df_input = pd.read_csv(csv_file)
    elif use_sample:
        st.session_state.audit_df_input = generate_sample_payroll_csv(SAMPLE_PAYROLL_CSV_PATH)

    raw_df = st.session_state.audit_df_input
    try:
        summary = audit_payroll_dataframe(raw_df)
    except Exception as exc:
        st.error(f"Format CSV tidak sesuai: {exc}")
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Karyawan", f"{summary.total_karyawan}", f"PKWT: {summary.jumlah_pkwt} | PKWTT: {summary.jumlah_pkwtt}")
    k2.metric("Rata-rata Upah Tetap", format_rupiah(summary.rata_rata_upah_tetap))
    k3.metric("Karyawan Anomali", f"{summary.total_karyawan_bermasalah}", f"BPJS: {summary.jumlah_anomali_bpjs} | PKWT: {summary.jumlah_anomali_pkwt}")
    k4.metric(
        "Total Selisih Terdeteksi",
        format_rupiah(summary.total_selisih_bpjs_rp + summary.total_kurang_bayar_pkwt_rp),
    )

    tab_eda, tab_table = st.tabs(["Visualisasi & EDA", "Tabel Hasil Audit"])
    with tab_eda:
        c_left, c_right = st.columns(2)
        with c_left:
            st.markdown("**Distribusi Status Audit**")
            status_counts = summary.audited_df["status_audit"].value_counts()
            st.bar_chart(status_counts)
        with c_right:
            st.markdown("**Sebaran Upah Tetap per Karyawan (Rp)**")
            st.bar_chart(summary.audited_df.set_index("nama")["upah_tetap"])

    with tab_table:
        only_anom = st.checkbox("Tampilkan hanya karyawan berstatus ANOMALI", value=True)
        view_df = summary.audited_df
        if only_anom:
            view_df = view_df[view_df["status_audit"] == "ANOMALI"]

        st.dataframe(view_df, use_container_width=True, hide_index=True)

        csv_bytes = summary.audited_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Unduh Laporan Audit Lengkap (CSV)",
            data=csv_bytes,
            file_name="hasil_audit_payroll_hakkerja.csv",
            mime="text/csv",
        )


def _render_corpus_page() -> None:
    st.header("Korpus Regulasi Resmi Pemerintah")
    stats = load_corpus_stats()
    m1, m2, m3 = st.columns(3)
    m1.metric("Dokumen PDF Resmi", f"{stats.get('total_pdf_documents', 0)}")
    m2.metric("Total Halaman PDF", f"{stats.get('total_pages', 0)}")
    m3.metric("Total Pasal/Chunk Bersih", f"{stats.get('total_chunks', 0)}")

    docs = stats.get("documents", [])
    if docs:
        df_docs = pd.DataFrame(docs)[
            ["id", "title", "category", "source", "total_pages", "total_chunks"]
        ]
        st.dataframe(df_docs, use_container_width=True, hide_index=True)

    st.subheader("Uji Pencarian Pasal (TF-IDF + Cosine Similarity)")
    q = st.text_input("Masukkan kata kunci atau pertanyaan (misal: 'manfaat jkp 2025' atau 'anuitas dplk 20%'):")
    if q:
        hits = retrieve_official_passages(q, top_k=5)
        if not hits:
            st.warning("Tidak ada pasal yang cocok dengan kata kunci tersebut.")
        for h in hits:
            with st.expander(
                f"[{h['similarity_score']:.3f}] {h['regulation_title']} — {h['pasal']} (Hal. {h['page']})"
            ):
                st.write(h["text"])


def main() -> None:
    _init_session_state()
    selected_page = _render_sidebar()
    if selected_page == "Konsultasi AI":
        _render_chat_page()
    elif selected_page == "Kalkulator & Monte Carlo":
        _render_calculators_page()
    elif selected_page == "Audit Massal CSV":
        _render_csv_audit_page()
    else:
        _render_corpus_page()


if __name__ == "__main__":
    main()
