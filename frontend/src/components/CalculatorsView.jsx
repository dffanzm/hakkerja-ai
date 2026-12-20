import React, { useEffect, useState } from 'react'
import { api, formatRupiah } from '../api'
import FanChart from './FanChart'

const PHK_LIST = [
  'Memasuki Usia Pensiun',
  'Efisiensi untuk Mencegah Kerugian',
  'Efisiensi karena Perusahaan Merugi',
  'Perusahaan Tutup karena Kerugian / Force Majeure',
  'Pekerja Meninggal Dunia',
  'Penggabungan / Peleburan / Pengambilalihan (Pekerja Tidak Bersedia)',
  'Mengundurkan Diri Atas Kemauan Sendiri (Resign)',
]

const JKK_TIERS = [
  { label: 'Sangat Rendah (0,24%) — Perkantoran, Jasa, IT', value: 0.0024 },
  { label: 'Rendah (0,54%) — Perdagangan, Pendidikan', value: 0.0054 },
  { label: 'Sedang (0,89%) — Manufaktur Ringan, Logistik', value: 0.0089 },
  { label: 'Tinggi (1,27%) — Konstruksi, Perkebunan', value: 0.0127 },
  { label: 'Sangat Tinggi (1,74%) — Pertambangan, Migas', value: 0.0174 },
]

function useDebouncedEffect(effect, deps, delayMs = 180) {
  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => {
      effect(controller.signal)
    }, delayMs)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

export default function CalculatorsView({ slipPayload }) {
  const [activeTab, setActiveTab] = useState('dplk')

  const slip = slipPayload?.extracted || {}
  const defaultPokok = Number(slip.upah_pokok || 6_000_000)
  const defaultTunj = Number(slip.tunjangan_tetap || 1_500_000)
  const defaultTetap = defaultPokok + defaultTunj
  const defaultBulan = Number(slip.masa_kerja_bulan || 12)

  const [mcForm, setMcForm] = useState({
    saldo_awal: 10_000_000,
    iuran_pekerja_bulanan: Number(slip.iuran_dplk_bulanan || 250_000),
    iuran_perusahaan_bulanan: 250_000,
    lama_tahun: 20,
    profil_risiko: 'moderat',
    inflasi_tahunan_pct: 3.5,
    target_dana: 300_000_000,
  })
  const [mcRes, setMcRes] = useState(null)
  const [bpjsForm, setBpjsForm] = useState({
    upah_tetap: defaultTetap,
    jkk_rate: 0.0024,
    ikut_jp: true,
  })
  const [bpjsRes, setBpjsRes] = useState(null)
  const [psgForm, setPsgForm] = useState({
    upah_tetap: defaultTetap,
    masa_kerja_tahun: Math.max(1, Number((defaultBulan / 12).toFixed(1))),
    alasan_phk: 'Efisiensi untuk Mencegah Kerugian',
    nominal_uph: 0,
  })
  const [psgRes, setPsgRes] = useState(null)
  const [pkwtForm, setPkwtForm] = useState({
    upah_pokok: defaultPokok,
    tunjangan_tetap: defaultTunj,
    masa_kerja_bulan: Math.min(120, Math.max(1, defaultBulan)),
    nominal_transfer: Number(slip.nominal_kompensasi_dibayar || 0),
  })
  const [pkwtRes, setPkwtRes] = useState(null)
  const [calcError, setCalcError] = useState('')

  useEffect(() => {
    if (!slipPayload) return
    const s = slipPayload.extracted || {}
    const p = Number(s.upah_pokok || 6_000_000)
    const t = Number(s.tunjangan_tetap || 1_500_000)
    const bln = Number(s.masa_kerja_bulan || 12)
    setBpjsForm((prev) => ({ ...prev, upah_tetap: p + t }))
    setPsgForm((prev) => ({
      ...prev,
      upah_tetap: p + t,
      masa_kerja_tahun: Math.max(1, Number((bln / 12).toFixed(1))),
    }))
    setPkwtForm({
      upah_pokok: p,
      tunjangan_tetap: t,
      masa_kerja_bulan: bln,
      nominal_transfer: Number(s.nominal_kompensasi_dibayar || 0),
    })
  }, [slipPayload])

  useDebouncedEffect((signal) => {
    if (activeTab !== 'dplk') return
    setCalcError('')
    api
      .monteCarlo(mcForm, signal)
      .then(setMcRes)
      .catch((err) => {
        if (err?.name !== 'AbortError') setCalcError(err?.message || 'Gagal menghitung simulasi DPLK.')
      })
  }, [activeTab, mcForm])

  useDebouncedEffect((signal) => {
    if (activeTab !== 'bpjs') return
    setCalcError('')
    api
      .bpjsTk(bpjsForm, signal)
      .then(setBpjsRes)
      .catch((err) => {
        if (err?.name !== 'AbortError') setCalcError(err?.message || 'Gagal menghitung iuran BPJS TK.')
      })
  }, [activeTab, bpjsForm])

  useDebouncedEffect((signal) => {
    if (activeTab !== 'pesangon') return
    setCalcError('')
    api
      .pesangon(psgForm, signal)
      .then(setPsgRes)
      .catch((err) => {
        if (err?.name !== 'AbortError') setCalcError(err?.message || 'Gagal menghitung pesangon PHK.')
      })
  }, [activeTab, psgForm])

  useDebouncedEffect((signal) => {
    if (activeTab !== 'pkwt') return
    setCalcError('')
    api
      .pkwt(pkwtForm, signal)
      .then(setPkwtRes)
      .catch((err) => {
        if (err?.name !== 'AbortError') setCalcError(err?.message || 'Gagal menghitung kompensasi PKWT.')
      })
  }, [activeTab, pkwtForm])

  const tabs = [
    { id: 'dplk', label: 'Monte Carlo DPLK' },
    { id: 'bpjs', label: 'BPJS Ketenagakerjaan' },
    { id: 'pesangon', label: 'Pesangon PHK' },
    { id: 'pkwt', label: 'Kompensasi PKWT' },
  ]

  const inputClass =
    'mt-1.5 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 tabular-nums focus:border-blue-600 focus:outline-none'

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="border-b border-zinc-200 pb-4">
        <h1 className="font-display text-2xl font-bold text-zinc-950">Simulasi &amp; Hitung Hak Kerja</h1>
        <p className="text-sm text-zinc-500 mt-1">
          Hitung proyeksi DPLK hingga pensiun, potongan BPJS Ketenagakerjaan, pesangon PHK, dan kompensasi PKWT.
        </p>
      </div>

      {slipPayload && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
          <div className="font-semibold">
            Auto-Fill dari Slip: {slip.nama_karyawan || 'Karyawan'} ({slip.status_kontrak || 'N/A'})
          </div>
          <p className="text-xs text-blue-800 mt-1">{slip.ringkasan_dokumen}</p>
        </div>
      )}

      <div className="inline-flex flex-wrap gap-1 rounded-xl bg-zinc-100 p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveTab(t.id)}
            className={`rounded-lg px-3.5 py-1.5 text-sm font-medium cursor-pointer transition-colors ${
              activeTab === t.id
                ? 'bg-white text-zinc-950 shadow-xs'
                : 'text-zinc-600 hover:text-zinc-950'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {calcError && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          {calcError}
        </div>
      )}

      {activeTab === 'dplk' && (
        <div className="space-y-5">
          <div className="glass-card grid grid-cols-1 sm:grid-cols-3 gap-4 rounded-2xl p-5">
            <label className="block text-xs font-medium text-zinc-600">
              Saldo Awal DPLK (Rp)
              <input
                type="number"
                min={0}
                value={mcForm.saldo_awal}
                onChange={(e) => setMcForm({ ...mcForm, saldo_awal: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Iuran Pekerja / Bulan (Rp)
              <input
                type="number"
                min={0}
                value={mcForm.iuran_pekerja_bulanan}
                onChange={(e) => setMcForm({ ...mcForm, iuran_pekerja_bulanan: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Iuran Perusahaan / Bulan (Rp)
              <input
                type="number"
                min={0}
                value={mcForm.iuran_perusahaan_bulanan}
                onChange={(e) => setMcForm({ ...mcForm, iuran_perusahaan_bulanan: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Lama Menabung (Tahun): <span className="text-zinc-950 font-semibold">{mcForm.lama_tahun}</span>
              <input
                type="range"
                min="1"
                max="40"
                value={mcForm.lama_tahun}
                onChange={(e) => setMcForm({ ...mcForm, lama_tahun: Math.min(45, Math.max(1, Number(e.target.value) || 1)) })}
                className="mt-3 w-full accent-blue-600"
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Profil Risiko Investasi
              <select
                value={mcForm.profil_risiko}
                onChange={(e) => setMcForm({ ...mcForm, profil_risiko: e.target.value })}
                className={inputClass}
              >
                <option value="konservatif">Konservatif (~5,0% ± 1,5%)</option>
                <option value="moderat">Moderat (~7,0% ± 5,5%)</option>
                <option value="agresif">Agresif (~9,5% ± 12,0%)</option>
              </select>
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Target Dana Pensiun (Rp)
              <input
                type="number"
                min={0}
                value={mcForm.target_dana}
                onChange={(e) => setMcForm({ ...mcForm, target_dana: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
          </div>

          {mcRes && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <MetricCard label="Pesimis (P10)" value={formatRupiah(mcRes.p10_nominal)} sub={`Riil: ${formatRupiah(mcRes.p10_riil)}`} />
                <MetricCard label="Normal / Median (P50)" value={formatRupiah(mcRes.p50_nominal)} sub={`Riil: ${formatRupiah(mcRes.p50_riil)}`} highlight />
                <MetricCard label="Optimis (P90)" value={formatRupiah(mcRes.p90_nominal)} sub={`Riil: ${formatRupiah(mcRes.p90_riil)}`} />
                <MetricCard label="Peluang Capai Target" value={`${mcRes.probabilitas_capai_target_pct}%`} sub={`Neto P50: ${formatRupiah(mcRes.p50_neto_lumpsum)}`} />
              </div>

              <div className="rounded-xl border border-zinc-200 bg-zinc-50/80 px-4 py-3 text-xs text-zinc-600 flex flex-wrap items-center justify-between gap-2">
                <span>
                  <strong className="text-zinc-900">Status POJK 27/2023 (P50):</strong>{' '}
                  {mcRes.wajib_anuitas_p50
                    ? 'Wajib anuitas berkala untuk 80% saldo (> Rp500 jt); maksimal 20% cair sekaligus.'
                    : 'Dapat dicairkan sekaligus (lumpsum) karena 80% saldo <= Rp500 jt.'}
                </span>
                <span className="font-mono-num text-zinc-700">
                  Estimasi PPh 21 Final: {formatRupiah(mcRes.pph21_p50)}
                </span>
              </div>

              <div className="glass-card rounded-2xl p-5">
                <div className="text-sm font-semibold text-zinc-900 mb-3">
                  Fan Chart Simulasi Monte Carlo DPLK (1.000 Skenario)
                </div>
                <FanChart rows={mcRes.yearly_percentiles} targetDana={mcForm.target_dana} />
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === 'bpjs' && (
        <div className="glass-card space-y-4 rounded-2xl p-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
            <label className="block text-xs font-medium text-zinc-600">
              Upah Pokok + Tunjangan Tetap / Bulan (Rp)
              <input
                type="number"
                min={0}
                value={bpjsForm.upah_tetap}
                onChange={(e) => setBpjsForm({ ...bpjsForm, upah_tetap: Math.max(0, Number(e.target.value)) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Tingkat Risiko JKK Perusahaan
              <select
                value={bpjsForm.jkk_rate}
                onChange={(e) => setBpjsForm({ ...bpjsForm, jkk_rate: Number(e.target.value) })}
                className={inputClass}
              >
                {JKK_TIERS.map((tier) => (
                  <option key={tier.value} value={tier.value}>{tier.label}</option>
                ))}
              </select>
            </label>
            <label className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 cursor-pointer h-[38px]">
              <input
                type="checkbox"
                checked={bpjsForm.ikut_jp}
                onChange={(e) => setBpjsForm({ ...bpjsForm, ikut_jp: e.target.checked })}
                className="accent-blue-600"
              />
              <span>Ikut Program Jaminan Pensiun (JP 1%)</span>
            </label>
          </div>
          {bpjsRes && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <MetricCard label="Potongan Pekerja / Bulan" value={formatRupiah(bpjsRes.total_potongan_pekerja_bulanan)} sub={`JHT ${formatRupiah(bpjsRes.jht_pekerja)} + JP ${formatRupiah(bpjsRes.jp_pekerja)}`} highlight />
              <MetricCard label="Ditanggung Perusahaan / Bulan" value={formatRupiah(bpjsRes.total_tanggungan_perusahaan_bulanan)} sub={`JHT ${formatRupiah(bpjsRes.jht_perusahaan)} + JP ${formatRupiah(bpjsRes.jp_perusahaan)} + JKK + JKM`} />
              <MetricCard
                label="Akumulasi Pokok JHT / Tahun"
                value={formatRupiah(bpjsRes.akumulasi_jht_tahunan_pokok)}
                sub={bpjsForm.ikut_jp ? `Cap Upah JP: ${formatRupiah(bpjsRes.upah_dasar_jp)}` : 'Program JP tidak aktif'}
              />
            </div>
          )}
        </div>
      )}

      {activeTab === 'pesangon' && (
        <div className="glass-card space-y-4 rounded-2xl p-5">
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <label className="block text-xs font-medium text-zinc-600">
              Upah Tetap / Bulan (Rp)
              <input
                type="number"
                min={0}
                value={psgForm.upah_tetap}
                onChange={(e) => setPsgForm({ ...psgForm, upah_tetap: Math.max(0, Number(e.target.value)) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Masa Kerja (Tahun)
              <input
                type="number"
                min={0}
                max={50}
                step="0.5"
                value={psgForm.masa_kerja_tahun}
                onChange={(e) => setPsgForm({ ...psgForm, masa_kerja_tahun: Math.min(50, Math.max(0, Number(e.target.value) || 0)) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Uang Penggantian Hak / UPH (Rp)
              <input
                type="number"
                min={0}
                value={psgForm.nominal_uph}
                onChange={(e) => setPsgForm({ ...psgForm, nominal_uph: Math.max(0, Number(e.target.value)) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Alasan PHK
              <select
                value={psgForm.alasan_phk}
                onChange={(e) => setPsgForm({ ...psgForm, alasan_phk: e.target.value })}
                className={inputClass}
              >
                {PHK_LIST.map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </label>
          </div>
          {psgRes && (
            <>
              <div className="text-xs text-zinc-500">Dasar Hukum: <strong className="text-zinc-800">{psgRes.dasar_hukum}</strong></div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <MetricCard label={`Uang Pesangon (${psgRes.pengali_up}x)`} value={formatRupiah(psgRes.nominal_up)} />
                <MetricCard label={`UPMK (${psgRes.pengali_upmk}x)`} value={formatRupiah(psgRes.nominal_upmk)} />
                <MetricCard label="PPh 21 Final Pesangon" value={formatRupiah(psgRes.estimasi_pph21)} />
                <MetricCard label="Estimasi Terima Bersih" value={formatRupiah(psgRes.total_neto)} highlight />
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === 'pkwt' && (
        <div className="glass-card space-y-4 rounded-2xl p-5">
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <label className="block text-xs font-medium text-zinc-600">
              Upah Pokok (Rp)
              <input
                type="number"
                min={0}
                value={pkwtForm.upah_pokok}
                onChange={(e) => setPkwtForm({ ...pkwtForm, upah_pokok: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Tunjangan Tetap (Rp)
              <input
                type="number"
                min={0}
                value={pkwtForm.tunjangan_tetap}
                onChange={(e) => setPkwtForm({ ...pkwtForm, tunjangan_tetap: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Masa Kerja (Bulan)
              <input
                type="number"
                min={1}
                max={120}
                value={pkwtForm.masa_kerja_bulan}
                onChange={(e) => setPkwtForm({ ...pkwtForm, masa_kerja_bulan: Math.min(120, Math.max(1, Math.round(Number(e.target.value) || 1))) })}
                className={inputClass}
              />
            </label>
            <label className="block text-xs font-medium text-zinc-600">
              Ditransfer Perusahaan (Rp)
              <input
                type="number"
                min={0}
                value={pkwtForm.nominal_transfer}
                onChange={(e) => setPkwtForm({ ...pkwtForm, nominal_transfer: Math.max(0, Number(e.target.value) || 0) })}
                className={inputClass}
              />
            </label>
          </div>
          {pkwtRes && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <MetricCard label="Dasar Upah" value={formatRupiah(pkwtRes.dasar_upah)} />
              <MetricCard label="Hak Kompensasi PKWT" value={formatRupiah(pkwtRes.uang_kompensasi)} highlight />
              <MetricCard
                label="Selisih Transfer"
                value={pkwtForm.nominal_transfer > 0 ? formatRupiah(pkwtRes.selisih_transfer) : '—'}
                sub={
                  pkwtForm.nominal_transfer <= 0
                    ? 'Isi nominal transfer untuk cek selisih'
                    : pkwtRes.selisih_transfer < 0
                    ? 'Kurang bayar!'
                    : 'Sesuai / lebih'
                }
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function MetricCard({ label, value, sub, highlight = false }) {
  return (
    <div
      className={`rounded-xl border p-4 ${
        highlight
          ? 'border-blue-300 bg-blue-50/70'
          : 'border-zinc-200 bg-white/80'
      }`}
    >
      <div className="text-xs font-medium text-zinc-500">{label}</div>
      <div className="mt-1 font-mono-num text-lg font-semibold text-zinc-950">{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-zinc-500 tabular-nums">{sub}</div>}
    </div>
  )
}
