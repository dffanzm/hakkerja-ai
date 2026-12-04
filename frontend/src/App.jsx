import React, { Suspense, lazy, useEffect, useState } from 'react'
import { ArrowLeft, BookOpen, Calculator, FileSpreadsheet, MessageSquare, Plus } from 'lucide-react'
import { api } from './api'
import LandingView from './components/LandingView'

const ChatView = lazy(() => import('./components/ChatView'))
const CalculatorsView = lazy(() => import('./components/CalculatorsView'))
const CsvAuditView = lazy(() => import('./components/CsvAuditView'))
const CorpusView = lazy(() => import('./components/CorpusView'))

const VALID_PAGES = new Set(['chat', 'calc', 'csv', 'corpus'])

function readHashState() {
  const hash = (window.location.hash || '').replace(/^#/, '')
  if (VALID_PAGES.has(hash)) {
    return { view: 'workspace', page: hash }
  }
  return { view: 'landing', page: 'chat' }
}

export default function App() {
  const initial = readHashState()
  const [view, setView] = useState(initial.view)
  const [page, setPage] = useState(initial.page)
  const [chatResetKey, setChatResetKey] = useState(0)
  const [provider, setProvider] = useState('auto')
  const [health, setHealth] = useState(null)
  const [slipPayload, setSlipPayload] = useState(null)

  useEffect(() => {
    api.health().then(setHealth).catch(() => {})
  }, [])

  useEffect(() => {
    const onHashChange = () => {
      const next = readHashState()
      setView(next.view)
      setPage(next.page)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = (nextView, nextPage) => {
    const targetPage = nextPage || page || 'chat'
    setView(nextView)
    if (nextPage) setPage(nextPage)
    const targetHash = nextView === 'landing' ? '' : `#${targetPage}`
    if (window.location.hash !== targetHash) {
      window.history.replaceState(null, '', targetHash || window.location.pathname)
    }
  }

  if (view === 'landing') {
    return (
      <LandingView
        corpusStats={health?.corpus}
        onStart={(targetPage) => navigate('workspace', targetPage || 'chat')}
      />
    )
  }

  const navItems = [
    { id: 'chat', label: 'Konsultasi AI', icon: MessageSquare },
    { id: 'calc', label: 'Simulasi & Hitung', icon: Calculator },
    { id: 'csv', label: 'Audit Gaji CSV', icon: FileSpreadsheet },
    { id: 'corpus', label: 'Dasar Hukum', icon: BookOpen },
  ]

  const providerLabels = health?.provider_labels || {
    auto: 'Otomatis (Gemini / NVIDIA / DeepSeek)',
    gemini: 'Google Gemini',
    nvidia: 'NVIDIA NIM',
    deepseek: 'DeepSeek',
  }

  return (
    <div className="min-h-dvh flex flex-col md:flex-row bg-white text-zinc-900">
      {/* Sidebar Bersih & Ringan (Responsif Mobile + Desktop) */}
      <aside className="w-full md:w-64 shrink-0 border-b md:border-b-0 md:border-r border-zinc-200 bg-zinc-50/80 p-3 sm:p-4 flex flex-col justify-between">
        <div className="space-y-3 md:space-y-4">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => navigate('landing')}
              className="flex items-center gap-2.5 text-left cursor-pointer"
              title="Kembali ke Beranda"
            >
              <img src="/logo.png" alt="Logo HakKerja" className="size-8 object-contain" />
              <span className="font-display text-sm font-semibold text-zinc-900">HakKerja</span>
            </button>
            <div className="flex items-center gap-1.5">
              <select
                aria-label="Model AI"
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
                className="md:hidden max-w-[130px] rounded-lg border border-zinc-200 bg-white px-2 py-1 text-[11px] text-zinc-700"
              >
                {Object.entries(providerLabels).map(([k, lbl]) => (
                  <option key={k} value={k}>{lbl}</option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => {
                  navigate('workspace', 'chat')
                  setChatResetKey((k) => k + 1)
                }}
                className="md:hidden inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100 cursor-pointer"
              >
                <Plus className="size-3.5 text-blue-600" />
                <span>Chat Baru</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('landing')}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900 cursor-pointer"
              >
                <ArrowLeft className="size-3.5" />
                <span>Beranda</span>
              </button>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              navigate('workspace', 'chat')
              setChatResetKey((k) => k + 1)
            }}
            className="hidden md:flex w-full items-center justify-center gap-2 rounded-xl border border-zinc-200 bg-white px-3 py-2 text-sm font-medium text-zinc-800 hover:bg-zinc-100 transition-colors cursor-pointer"
          >
            <Plus className="size-4 text-blue-600" />
            <span>Chat Baru</span>
          </button>

          <nav className="flex md:block gap-1.5 overflow-x-auto pb-1 md:pb-0 md:space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon
              const active = page === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => navigate('workspace', item.id)}
                  className={`shrink-0 md:w-full flex items-center gap-2 rounded-xl px-3 py-2 text-xs sm:text-sm font-medium cursor-pointer transition-colors ${
                    active
                      ? 'bg-blue-50 text-blue-800 border border-blue-200/70'
                      : 'text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-900'
                  }`}
                >
                  <Icon className={`size-4 ${active ? 'text-blue-600' : 'text-zinc-400'}`} />
                  <span>{item.label}</span>
                </button>
              )
            })}
          </nav>
        </div>

        <div className="hidden md:block mt-6 pt-4 border-t border-zinc-200 space-y-2">
          <label className="block text-[11px] font-medium text-zinc-500">
            Model AI
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-800"
            >
              {Object.entries(providerLabels).map(([k, lbl]) => (
                <option key={k} value={k}>{lbl}</option>
              ))}
            </select>
          </label>
          {health?.corpus && (
            <div className="text-[11px] text-zinc-400">
              {health.corpus.total_pdf_documents} dokumen resmi ({health.corpus.total_chunks} pasal)
            </div>
          )}
        </div>
      </aside>

      {/* Main Content (Lazy Loaded per Menu) */}
      <main className="flex-1 px-4 py-4 sm:px-8 sm:py-8 overflow-y-auto">
        <Suspense fallback={<div className="py-12 text-center text-sm text-zinc-400">Memuat halaman...</div>}>
          {page === 'chat' && (
            <ChatView
              key={chatResetKey}
              provider={provider}
              suggestions={health?.suggested_prompts || []}
              onSlipExtracted={(res) => {
                setSlipPayload(res)
                navigate('workspace', 'calc')
              }}
            />
          )}
          {page === 'calc' && <CalculatorsView slipPayload={slipPayload} />}
          {page === 'csv' && <CsvAuditView />}
          {page === 'corpus' && <CorpusView />}
        </Suspense>
      </main>
    </div>
  )
}
