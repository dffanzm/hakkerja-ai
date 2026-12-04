import React, { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ArrowUp, FileText, Loader2, Paperclip } from 'lucide-react'
import { api } from '../api'

function cleanMarkdownOutput(raw) {
  if (!raw) return ''
  return raw
    .replace(/\\text\{([^}]*)\}/g, '$1')
    .replace(/\\times/g, '×')
    .replace(/\\div/g, '÷')
    .replace(/\$([^$\n]+)\$/g, '$1')
}

const markdownComponents = {
  h1: ({ children }) => <h2 className="font-display text-lg font-semibold text-zinc-950 mt-4 mb-2">{children}</h2>,
  h2: ({ children }) => <h3 className="font-display text-base font-semibold text-zinc-950 mt-4 mb-2">{children}</h3>,
  h3: ({ children }) => <h4 className="text-sm font-semibold text-zinc-900 mt-3 mb-1.5">{children}</h4>,
  p: ({ children }) => <p className="text-[15px] leading-relaxed text-zinc-700 mb-3 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="list-disc pl-5 space-y-1 text-[15px] text-zinc-700 mb-3">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-5 space-y-1 text-[15px] text-zinc-700 mb-3">{children}</ol>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-zinc-950">{children}</strong>,
  hr: () => <hr className="my-4 border-zinc-200" />,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-blue-600 pl-3 italic text-zinc-600 my-3">
      {children}
    </blockquote>
  ),
  code: ({ children }) => (
    <code className="rounded bg-zinc-100 px-1.5 py-0.5 text-xs font-medium text-blue-800">
      {children}
    </code>
  ),
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-xl border border-zinc-200">
      <table className="w-full text-left text-xs">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-700">{children}</thead>,
  th: ({ children }) => <th className="px-3 py-2 font-semibold">{children}</th>,
  td: ({ children }) => <td className="px-3 py-2 border-t border-zinc-100 text-zinc-700 tabular-nums">{children}</td>,
}

export default function ChatView({ provider, suggestions = [], onSlipExtracted }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef(null)
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const sendMessage = async (textOverride) => {
    const query = (textOverride ?? input).trim()
    if (!query || loading) return

    setError('')
    setInput('')
    const history = messages.map((m) => ({ role: m.role, text: m.text }))
    setMessages((prev) => [...prev, { role: 'user', text: query }])
    setLoading(true)

    try {
      const res = await api.chat({ message: query, history, provider })
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.reply,
          providerUsed: res.provider_used,
          toolsUsed: res.tools_used || [],
          citations: res.citations || [],
        },
      ])
    } catch (err) {
      setError(err.message || 'Gagal menghubungi server API.')
    } finally {
      setLoading(false)
    }
  }

  const handleExtractSlip = async (file) => {
    if (!file) return
    setError('')
    setExtracting(true)
    try {
      const res = await api.extractSlip(file, provider)
      onSlipExtracted(res)
    } catch (err) {
      setError(`Gagal membaca slip: ${err.message}`)
    } finally {
      setExtracting(false)
    }
  }

  return (
    <div className="mx-auto flex h-[calc(100dvh-8.5rem)] md:h-[calc(100dvh-4rem)] min-h-[420px] max-w-3xl flex-col">
      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex-1 overflow-y-auto pb-6">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col justify-center py-8">
            <h1 className="font-display text-center text-2xl font-bold text-zinc-950 sm:text-3xl">
              Ada yang bisa saya bantu?
            </h1>
            <p className="mt-2 text-center text-sm text-zinc-500">
              Tanyakan soal DPLK, potongan BPJS TK, pesangon PHK, atau lampirkan foto slip gaji.
            </p>

            <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {suggestions.map((s, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => sendMessage(s.prompt)}
                  className="glass-card text-left rounded-2xl p-4 hover:bg-white transition-colors cursor-pointer"
                >
                  <div className="text-sm font-semibold text-zinc-900">{s.title}</div>
                  <p className="mt-1 text-xs leading-relaxed text-zinc-500">{s.subtitle}</p>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            {messages.map((m, idx) =>
              m.role === 'user' ? (
                <div key={idx} className="flex justify-end">
                  <div className="max-w-xl rounded-2xl bg-zinc-100 px-4 py-2.5 text-[15px] leading-relaxed text-zinc-900">
                    {m.text}
                  </div>
                </div>
              ) : (
                <div key={idx} className="space-y-3 border-b border-zinc-100 pb-6 last:border-b-0">
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                    {cleanMarkdownOutput(m.text)}
                  </ReactMarkdown>

                  <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-zinc-500">
                    {m.providerUsed && (
                      <span className="rounded-md bg-zinc-100 px-2 py-0.5 font-medium text-zinc-600">
                        {m.providerUsed}
                      </span>
                    )}
                    {m.toolsUsed?.map((t) => (
                      <span key={t} className="rounded-md bg-blue-50 px-2 py-0.5 font-medium text-blue-700">
                        {t}
                      </span>
                    ))}
                  </div>

                  {m.citations?.length > 0 && (
                    <details className="text-xs text-zinc-500">
                      <summary className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-zinc-600 hover:text-blue-700">
                        <FileText className="size-3.5" />
                        <span>Dasar Pasal Resmi ({m.citations.length} rujukan)</span>
                      </summary>
                      <ul className="mt-2 list-disc space-y-1 pl-5">
                        {m.citations.map((c, cIdx) => (
                          <li key={cIdx}>
                            {c.detail_url ? (
                              <a
                                href={c.detail_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-blue-700 hover:underline"
                              >
                                {c.regulation_title} — {c.pasal} (Hal. {c.page})
                              </a>
                            ) : (
                              <span>
                                {c.regulation_title} — {c.pasal} (Hal. {c.page})
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              )
            )}

            {loading && (
              <div className="flex items-center gap-2 text-sm text-zinc-500">
                <Loader2 className="size-4 animate-spin text-blue-600" />
                <span>Menghitung &amp; mencari pasal resmi...</span>
              </div>
            )}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          sendMessage()
        }}
        className="pt-2"
      >
        <input
          ref={fileRef}
          type="file"
          accept=".png,.jpg,.jpeg,.webp,.pdf,.txt"
          className="hidden"
          onChange={(e) => {
            const picked = e.target.files?.[0]
            e.target.value = ''
            handleExtractSlip(picked)
          }}
        />
        <div className="glass-card flex items-center gap-2 rounded-2xl px-3 py-2 focus-within:border-blue-600">
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            disabled={extracting}
            title="Unggah & cek slip gaji"
            aria-label="Unggah slip gaji"
            className="flex size-9 shrink-0 items-center justify-center rounded-xl text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 cursor-pointer"
          >
            {extracting ? <Loader2 className="size-4 animate-spin text-blue-600" /> : <Paperclip className="size-4" />}
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Tanyakan gaji, DPLK, BPJS TK, atau pesangon Anda..."
            className="flex-1 bg-transparent text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
          />

          <button
            type="submit"
            disabled={loading || !input.trim()}
            aria-label="Kirim"
            className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white hover:bg-blue-700 disabled:bg-zinc-200 disabled:text-zinc-400 cursor-pointer"
          >
            <ArrowUp className="size-4" />
          </button>
        </div>
        <div className="mt-1.5 text-center text-[11px] text-zinc-400">
          Klik ikon klip di kiri untuk langsung mengunggah dan memeriksa slip gaji Anda.
        </div>
      </form>
    </div>
  )
}
