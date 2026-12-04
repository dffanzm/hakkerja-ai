import React, { Suspense, lazy, useEffect, useState } from 'react'
import { ArrowUpRight, ChevronDown } from 'lucide-react'
import HeroIllustration from './HeroIllustration'
import Reveal from './Reveal'
import SplitTextReveal from './SplitTextReveal'

const Topography = lazy(() => import('./Topography'))

export default function LandingView({ onStart, corpusStats }) {
  const [openFaq, setOpenFaq] = useState(0)
  const [scrolled, setScrolled] = useState(false)
  const [reduceMotion, setReduceMotion] = useState(false)
  const docCount = corpusStats?.total_pdf_documents || 10
  const chunkCount = corpusStats?.total_chunks || 814

  useEffect(() => {
    setReduceMotion(Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches))
    const onScroll = () => setScrolled(window.scrollY > 24)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const menuRows = [
    {
      num: '01',
      title: 'KONSULTASI AI & SLIP GAJI',
      desc: 'Tanya dengan angka gaji atau unggah slip untuk diaudit otomatis',
      page: 'chat',
    },
    {
      num: '02',
      title: 'SIMULASI MONTE CARLO DPLK',
      desc: 'Proyeksi dana pensiun 1.000 skenario pasar, inflasi, & pajak',
      page: 'calc',
    },
    {
      num: '03',
      title: 'AUDIT MASSAL DATA GAJI (CSV)',
      desc: 'Deteksi salah potong BPJS TK & kurang bayar PKWT banyak karyawan',
      page: 'csv',
    },
    {
      num: '04',
      title: 'DASAR HUKUM RESMI',
      desc: `${docCount} naskah PDF resmi BPK RI & OJK (${chunkCount} pasal terindeks)`,
      page: 'corpus',
    },
  ]

  const faqs = [
    {
      q: 'Apa bedanya JHT, JP (BPJS TK), dan DPLK?',
      a: 'JHT dan JP adalah program wajib BPJS Ketenagakerjaan (potongan pekerja 2% JHT dan 1% JP dengan batas atas upah). Sedangkan DPLK adalah program dana pensiun tambahan yang dikelola bank atau asuransi dengan pilihan paket investasi.',
    },
    {
      q: 'Apakah angka hitungan pesangon dan DPLK di sini akurat?',
      a: 'Ya. AI tidak menghitung angka di kepala. Setiap kali ada angka gaji atau masa kerja, sistem memanggil rumus Python resmi (PP 35/2021, PP 68/2009, POJK 27/2023) serta simulasi Monte Carlo berbasis NumPy.',
    },
    {
      q: 'Bagaimana cara memeriksa slip gaji atau kontrak PKWT saya?',
      a: 'Masuk ke menu Konsultasi AI lalu klik ikon klip di kotak input untuk mengunggah foto atau PDF slip gaji. Sistem akan mengekstrak nominalnya otomatis dan langsung mengecek apakah ada selisih potongan atau kurang bayar.',
    },
    {
      q: 'Apa yang terjadi jika kuota API utama habis?',
      a: 'Aplikasi dilengkapi sistem Auto-Fallback 3 provider (Google Gemini, NVIDIA NIM, dan DeepSeek). Jika provider utama terkena batas kuota, permintaan otomatis dialihkan ke provider cadangan tanpa memutus sesi Anda.',
    },
    {
      q: 'Apakah data slip gaji atau CSV karyawan saya disimpan?',
      a: 'Tidak. Berkas yang Anda unggah hanya diproses sementara di memori selama sesi aktif dan tidak disimpan ke database publik.',
    },
  ]

  return (
    <div className="relative min-h-dvh overflow-x-clip bg-white text-zinc-950">
      {/* React Bits 3D Topography (lazy-loaded & dioptimasi ringan: dpr=1, detail=0.22) */}
      {!reduceMotion && (
        <div className="fixed inset-0 z-0 pointer-events-none">
          <Suspense fallback={null}>
            <Topography
              color="#2563EB"
              lightMode={true}
              opacity={0.5}
              lineCount={14}
              lineWidth={1.15}
              detail={0.22}
              speed={0.18}
              glow={0.15}
              depthOfField={0}
              intro={false}
              dpr={1}
              mouseInteraction={false}
              hoverEffect="none"
              clickEffect="none"
              parallax={0}
            />
          </Suspense>
        </div>
      )}

      {/* Floating Scroll-Aware Glass Header (lebih besar & jelas) */}
      <header className="fixed top-0 z-30 w-full transition-all duration-300 px-4 sm:px-6 pt-4">
        <div
          className={`mx-auto flex items-center justify-between transition-all duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] ${
            scrolled
              ? 'max-w-5xl rounded-2xl border border-zinc-200/90 bg-white/80 px-6 py-3.5 shadow-md backdrop-blur-xl'
              : 'max-w-6xl rounded-2xl border border-transparent bg-transparent px-4 py-3.5'
          }`}
        >
          <div className="flex items-center gap-3">
            <img
              src="/logo.png"
              alt="Logo HakKerja"
              className="size-9 object-contain"
            />
            <span className="font-display text-lg font-semibold text-zinc-950">HakKerja</span>
          </div>

          <nav className="flex items-center gap-6 sm:gap-8 text-sm font-medium text-zinc-600">
            <button
              type="button"
              onClick={() => onStart('calc')}
              className="hover:text-zinc-950 transition-colors cursor-pointer"
            >
              Kalkulator
            </button>
            <button
              type="button"
              onClick={() => onStart('corpus')}
              className="hidden sm:inline hover:text-zinc-950 transition-colors cursor-pointer"
            >
              Dasar Hukum
            </button>
            <a href="#faq" className="hidden sm:inline hover:text-zinc-950 transition-colors">
              FAQ
            </a>
            <button
              type="button"
              onClick={() => onStart('chat')}
              className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition-colors cursor-pointer"
            >
              Masuk Aplikasi
            </button>
          </nav>
        </div>
      </header>

      {/* Hero Section (Lebih lega, visual di kanan) */}
      <section className="relative z-10 mx-auto max-w-6xl px-6 pt-32 pb-24 lg:pt-40 lg:pb-28">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12 lg:gap-16">
          <div className="lg:col-span-6 space-y-6">
            <div className="animate-fade-up inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-zinc-50 px-3.5 py-1 font-mono-num text-[11px] font-medium text-zinc-600">
              <span className="size-1.5 rounded-full bg-blue-600" />
              <span>{docCount} REGULASI RESMI · {chunkCount} PASAL</span>
            </div>

            <SplitTextReveal
              as="h1"
              text="Pahami DPLK, BPJS TK, dan Pesangon Tanpa Bingung Pasal."
              className="font-display text-4xl font-semibold leading-[1.1] text-zinc-950 sm:text-5xl"
              charDelay={16}
              baseDelay={80}
              immediate
            />

            <p
              className="animate-fade-up max-w-lg text-sm sm:text-base leading-relaxed text-zinc-600"
              style={{ animationDelay: '140ms' }}
            >
              Menggabungkan TF-IDF Information Retrieval atas {chunkCount} pasal regulasi resmi, ekstraksi
              OCR slip gaji, simulasi Monte Carlo untuk proyeksi DPLK, serta deteksi anomali data
              payroll karyawan.
            </p>

            <div
              className="animate-fade-up flex flex-wrap items-center gap-3 pt-2"
              style={{ animationDelay: '210ms' }}
            >
              <button
                type="button"
                onClick={() => onStart('chat')}
                className="rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white hover:bg-blue-700 transition-colors cursor-pointer"
              >
                Mulai Konsultasi Gratis
              </button>
              <button
                type="button"
                onClick={() => onStart('calc')}
                className="glass-card rounded-xl px-5 py-3 text-sm font-medium text-zinc-800 hover:bg-white transition-colors cursor-pointer"
              >
                Simulasi DPLK
              </button>
            </div>
          </div>

          {/* Kanan: Live Glass App Preview */}
          <div className="lg:col-span-6">
            <div className="animate-fade-up" style={{ animationDelay: '120ms' }}>
              <HeroIllustration />
            </div>
          </div>
        </div>
      </section>

      {/* Section 2: Penjelasan Fitur Bernomor (01 - 04) */}
      <section className="relative z-10 border-t border-zinc-200/60 bg-white/25 py-24">
        <div className="mx-auto max-w-6xl px-6">
          <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:gap-16">
            <div className="lg:col-span-5 space-y-3">
              <Reveal>
                <div className="font-mono-num text-xs font-medium text-blue-700">FITUR UTAMA</div>
              </Reveal>
              <SplitTextReveal
                as="h2"
                text="Empat layanan dalam satu ruang kerja."
                className="font-display text-3xl font-semibold text-zinc-950 mt-1"
                charDelay={22}
              />
              <Reveal delay={180}>
                <p className="text-sm leading-relaxed text-zinc-600 pt-2">
                  Dibangun dengan alur CRISP-DM: pencarian pasal berbasis TF-IDF &amp; Cosine
                  Similarity, pemodelan stokastik Monte Carlo untuk DPLK, hingga deteksi anomali
                  dataset gaji.
                </p>
              </Reveal>
            </div>

            <div className="lg:col-span-7">
              <div className="glass-card rounded-2xl p-6 sm:p-8">
                <div className="divide-y divide-zinc-200/80">
                  {menuRows.map((row, idx) => (
                    <Reveal key={row.num} delay={idx * 90}>
                      <button
                        type="button"
                        onClick={() => onStart(row.page)}
                        className="group w-full py-4 first:pt-1 last:pb-1 flex items-center justify-between gap-4 text-left cursor-pointer"
                      >
                        <div>
                          <div className="font-display text-base sm:text-lg font-semibold text-zinc-900 group-hover:text-blue-700 transition-colors">
                            {row.title}
                          </div>
                          <div className="mt-0.5 text-xs sm:text-sm text-zinc-500">{row.desc}</div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="font-mono-num text-sm text-zinc-400 group-hover:text-blue-700 transition-colors">
                            {row.num}
                          </span>
                          <ArrowUpRight className="size-4 text-zinc-400 group-hover:text-blue-700 transition-colors" />
                        </div>
                      </button>
                    </Reveal>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Section 2: Bento Showcase Studi Kasus */}
      <section className="relative z-10 border-t border-zinc-200/60 bg-white/20 py-20">
        <div className="mx-auto max-w-6xl px-6">
          <Reveal>
            <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
              <div className="lg:col-span-5 space-y-3">
                <Reveal>
                  <div className="font-mono-num text-xs font-medium text-blue-700">STUDI KASUS NYATA</div>
                </Reveal>
                <SplitTextReveal
                  as="h2"
                  text="Cek selisih slip dan ramalan dana pensiun."
                  className="font-display text-3xl font-semibold text-zinc-950"
                  charDelay={22}
                />
                <Reveal delay={180}>
                  <p className="text-sm leading-relaxed text-zinc-600">
                    Unggah foto slip gaji atau kontrak PKWT untuk diekstrak ke JSON terstruktur,
                    divalidasi dengan rumus regulasi resmi, dan dimodelkan lewat simulasi Monte
                    Carlo 1.000 skenario.
                  </p>
                </Reveal>
              </div>

              <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Reveal delay={80}>
                  <div className="glass-card h-full rounded-2xl p-5 space-y-3">
                    <div className="text-xs font-medium text-zinc-500">Audit Slip PKWT (12 Bulan)</div>
                    <div className="space-y-1.5 text-sm">
                      <div className="flex justify-between">
                        <span className="text-zinc-600">Upah Pokok + Tetap</span>
                        <span className="font-mono-num font-medium text-zinc-950">Rp7.500.000</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-600">Ditransfer Kantor</span>
                        <span className="font-mono-num text-zinc-700">Rp5.000.000</span>
                      </div>
                      <div className="border-t border-zinc-200 pt-2 flex justify-between font-semibold">
                        <span className="text-amber-700">Kurang Bayar</span>
                        <span className="font-mono-num text-amber-700">-Rp2.500.000</span>
                      </div>
                    </div>
                  </div>
                </Reveal>

                <Reveal delay={200}>
                  <div className="glass-card h-full rounded-2xl p-5 space-y-3">
                    <div className="text-xs font-medium text-zinc-500">Monte Carlo DPLK (20 Tahun)</div>
                    <div className="space-y-1.5 text-sm">
                      <div className="flex justify-between">
                        <span className="text-zinc-600">Pesimis (P10)</span>
                        <span className="font-mono-num text-zinc-800">Rp236,7 Jt</span>
                      </div>
                      <div className="flex justify-between font-semibold">
                        <span className="text-blue-700">Normal (P50)</span>
                        <span className="font-mono-num text-blue-700">Rp296,3 Jt</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-600">Optimis (P90)</span>
                        <span className="font-mono-num text-zinc-800">Rp370,9 Jt</span>
                      </div>
                    </div>
                  </div>
                </Reveal>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* Section 3: FAQ Interaktif */}
      <section id="faq" className="relative z-10 border-t border-zinc-200/60 bg-white/30 py-20">
        <div className="mx-auto max-w-4xl px-6">
          <div className="mb-10">
            <Reveal>
              <div className="font-mono-num text-xs font-medium text-blue-700">FAQ</div>
            </Reveal>
            <SplitTextReveal
              as="h2"
              text="Pertanyaan yang sering diajukan"
              className="font-display text-3xl font-semibold text-zinc-950 mt-1"
              charDelay={22}
            />
          </div>

          <div className="divide-y divide-zinc-200 border-t border-b border-zinc-200">
            {faqs.map((item, idx) => {
              const isOpen = openFaq === idx
              return (
                <Reveal key={idx} delay={idx * 70}>
                  <div className="py-4">
                    <button
                      type="button"
                      onClick={() => setOpenFaq(isOpen ? -1 : idx)}
                      aria-expanded={isOpen}
                      className="w-full flex items-center justify-between gap-4 text-left cursor-pointer"
                    >
                      <span className="font-display text-base font-medium text-zinc-900">
                        {item.q}
                      </span>
                      <ChevronDown
                        className={`size-4 shrink-0 text-zinc-500 transition-transform duration-200 ${
                          isOpen ? 'rotate-180 text-blue-700' : ''
                        }`}
                      />
                    </button>
                    {isOpen && (
                      <p className="mt-2.5 pr-8 text-sm leading-relaxed text-zinc-600">
                        {item.a}
                      </p>
                    )}
                  </div>
                </Reveal>
              )
            })}
          </div>
        </div>
      </section>

      {/* Footer Minimalis */}
      <footer className="relative z-10 border-t border-zinc-200/80 bg-white/75 py-6 backdrop-blur-sm">
        <Reveal>
          <div className="mx-auto max-w-6xl px-6 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-zinc-500">
            <span>HakKerja — Proyek UAS Sains Data</span>
            <span className="font-mono-num">2026</span>
          </div>
        </Reveal>
      </footer>
    </div>
  )
}
