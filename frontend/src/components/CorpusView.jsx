import React, { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { api } from '../api'

export default function CorpusView() {
  const [stats, setStats] = useState(null)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState([])

  useEffect(() => {
    api.corpusStats().then(setStats).catch(() => {})
  }, [])

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!query.trim()) return
    const res = await api.corpusSearch(query.trim(), 6)
    setHits(res.hits || [])
  }

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="border-b border-zinc-200 pb-4">
        <h1 className="font-display text-2xl font-bold text-zinc-950">Dasar Hukum Ketenagakerjaan</h1>
        <p className="text-sm text-zinc-500 mt-1">
          Telusuri langsung isi pasal dari dokumen resmi JDIH BPK RI &amp; OJK RI yang menjadi acuan HakKerja.
        </p>
      </div>

      {stats && (
        <div className="grid grid-cols-3 gap-3">
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Dokumen PDF Resmi</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">{stats.total_pdf_documents}</div>
          </div>
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Total Halaman</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">{stats.total_pages}</div>
          </div>
          <div className="glass-card rounded-xl p-4">
            <div className="text-xs text-zinc-500">Pasal / Chunk Bersih</div>
            <div className="font-mono-num text-xl font-semibold text-zinc-950 mt-1">{stats.total_chunks}</div>
          </div>
        </div>
      )}

      <form onSubmit={handleSearch} className="flex gap-2">
        <div className="glass-card flex flex-1 items-center gap-2 rounded-xl px-3 py-2">
          <Search className="size-4 text-zinc-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Cari pasal (contoh: anuitas dplk 20% atau manfaat jkp 2025)..."
            className="flex-1 bg-transparent text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 cursor-pointer"
        >
          Cari Pasal
        </button>
      </form>

      {hits.length > 0 && (
        <div className="space-y-3">
          {hits.map((h) => (
            <div key={h.chunk_id} className="glass-card rounded-xl p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-semibold text-zinc-950">
                  {h.regulation_title} — {h.pasal} (Hal. {h.page})
                </div>
                <span className="rounded-md bg-blue-50 px-2 py-0.5 font-mono-num text-xs font-medium text-blue-700">
                  skor {Number(h.similarity_score).toFixed(3)}
                </span>
              </div>
              <p className="mt-2 whitespace-pre-wrap text-xs text-zinc-600 leading-relaxed">{h.text}</p>
            </div>
          ))}
        </div>
      )}

      {stats?.documents && (
        <div className="glass-card rounded-2xl overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Regulasi</th>
                <th className="px-4 py-2.5 font-semibold">Kategori</th>
                <th className="px-4 py-2.5 font-semibold">Sumber</th>
                <th className="px-4 py-2.5 font-semibold text-right">Hal.</th>
                <th className="px-4 py-2.5 font-semibold text-right">Chunks</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {stats.documents.map((d) => (
                <tr key={d.id} className="hover:bg-zinc-50/70">
                  <td className="px-4 py-2.5 font-medium text-zinc-900">{d.title}</td>
                  <td className="px-4 py-2.5 text-zinc-600">{d.category}</td>
                  <td className="px-4 py-2.5 text-zinc-600">{d.source}</td>
                  <td className="px-4 py-2.5 text-right font-mono-num text-zinc-700">{d.total_pages}</td>
                  <td className="px-4 py-2.5 text-right font-mono-num text-zinc-700">{d.total_chunks}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
