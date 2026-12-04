import React, { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, Loader2, Upload } from 'lucide-react'
import { api, formatRupiah } from '../api'

export default function CsvAuditView() {
  const [data, setData] = useState(null)
  const [onlyAnomaly, setOnlyAnomaly] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef(null)

  const loadSample = () => {
    setError('')
    setLoading(true)
    api
      .auditSampleCsv()
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadSample()
  }, [])

  const handleUpload = async (file) => {
    if (!file) return
    setError('')
    setLoading(true)
    try {
      const res = await api.auditCsv(file)
      setData(res)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const downloadTemplate = () => {
    const csv = [
      'id_karyawan,nama,status_kontrak,upah_pokok,tunjangan_tetap,masa_kerja_bulan,potongan_bpjs_di_slip,kompensasi_pkwt_dibayar',
      'EMP-001,Budi Santoso,PKWTT,6000000,1500000,36,225000,0',
      'EMP-002,Siti Aminah,PKWT,5000000,1000000,12,180000,5000000',
    ].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'template_audit_gaji_hakkerja.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  const rows = (data?.rows || []).filter((r) => !onlyAnomaly || r.status_audit === 'ANOMALI')
  const s = data?.summary

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 border-b border-zinc-200 pb-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-zinc-950">Audit Data Gaji Karyawan (CSV)</h1>
          <p className="text-sm text-zinc-500 mt-1">
            Periksa banyak karyawan sekaligus untuk mendeteksi kesalahan potongan BPJS TK dan kurang bayar PKWT.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".csv"
            className="hidden"
            onChange={(e) => {
              const picked = e.target.files?.[0]
              e.target.value = ''
              handleUpload(picked)
            }}
          />
          <button
            type="button"
            onClick={downloadTemplate}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs sm:text-sm font-medium text-zinc-700 hover:bg-zinc-50 cursor-pointer"
          >
            <Download className="size-4 text-zinc-500" />
            Template CSV
          </button>
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 bg-white px-3.5 py-2 text-xs sm:text-sm font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-60 cursor-pointer"
          >
            {loading ? <Loader2 className="size-4 animate-spin text-blue-600" /> : <Upload className="size-4 text-blue-600" />}
            Upload CSV
          </button>
          <button
            type="button"
            onClick={loadSample}
            disabled={loading}
            className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 cursor-pointer"
          >
            Data Contoh (30)
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {s && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Total Karyawan</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">{s.total_karyawan}</div>
            <div className="text-[11px] text-zinc-500">PKWT: {s.jumlah_pkwt} · PKWTT: {s.jumlah_pkwtt}</div>
          </div>
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Rata-rata Upah Tetap</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">{formatRupiah(s.rata_rata_upah_tetap)}</div>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4">
            <div className="text-xs text-amber-800">Karyawan Anomali</div>
            <div className="font-mono-num text-xl font-semibold text-amber-900 mt-1">{s.total_karyawan_bermasalah}</div>
            <div className="text-[11px] text-amber-700">BPJS: {s.jumlah_anomali_bpjs} · PKWT: {s.jumlah_anomali_pkwt}</div>
          </div>
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Total Selisih Terdeteksi</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">
              {formatRupiah(s.total_selisih_bpjs_rp + s.total_kurang_bayar_pkwt_rp)}
            </div>
          </div>
        </div>
      )}

      <div className="glass-card rounded-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3">
          <span className="text-sm font-semibold text-zinc-900">Hasil Pemeriksaan ({rows.length} baris)</span>
          <label className="inline-flex items-center gap-2 text-xs text-zinc-600 cursor-pointer">
            <input
              type="checkbox"
              checked={onlyAnomaly}
              onChange={(e) => setOnlyAnomaly(e.target.checked)}
              className="accent-blue-600"
            />
            Tampilkan hanya ANOMALI
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-50 text-zinc-600 border-b border-zinc-200">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Nama</th>
                <th className="px-4 py-2.5 font-semibold">Status</th>
                <th className="px-4 py-2.5 font-semibold text-right">Upah Tetap</th>
                <th className="px-4 py-2.5 font-semibold text-right">Pot. BPJS Slip</th>
                <th className="px-4 py-2.5 font-semibold text-right">Seharusnya</th>
                <th className="px-4 py-2.5 font-semibold">Audit</th>
                <th className="px-4 py-2.5 font-semibold">Catatan</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {rows.map((r, i) => (
                <tr key={i} className="hover:bg-zinc-50/70">
                  <td className="px-4 py-2.5 font-medium text-zinc-900">{r.nama}</td>
                  <td className="px-4 py-2.5 text-zinc-600">{r.status_kontrak}</td>
                  <td className="px-4 py-2.5 text-right font-mono-num text-zinc-800">{formatRupiah(r.upah_tetap)}</td>
                  <td className="px-4 py-2.5 text-right font-mono-num text-zinc-800">{formatRupiah(r.potongan_bpjs_di_slip)}</td>
                  <td className="px-4 py-2.5 text-right font-mono-num text-zinc-800">{formatRupiah(r.bpjs_seharusnya)}</td>
                  <td className="px-4 py-2.5">
                    {r.status_audit === 'ANOMALI' ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                        <AlertTriangle className="size-3" /> ANOMALI
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-blue-100 px-2 py-0.5 text-[11px] font-medium text-blue-800">
                        <CheckCircle2 className="size-3" /> SESUAI
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-zinc-600">{r.catatan_audit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
