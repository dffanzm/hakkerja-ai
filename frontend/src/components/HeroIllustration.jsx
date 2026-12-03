import React from 'react'
import { CheckCircle2, ShieldCheck } from 'lucide-react'

export default function HeroIllustration() {
  return (
    <div className="glass-card rounded-2xl p-5 sm:p-6">
      {/* Window Header */}
      <div className="flex items-center justify-between border-b border-zinc-200/80 pb-3.5">
        <div className="flex items-center gap-2">
          <span className="size-2.5 rounded-full bg-zinc-300" />
          <span className="size-2.5 rounded-full bg-zinc-300" />
          <span className="size-2.5 rounded-full bg-zinc-300" />
        </div>
        <div className="font-mono-num text-[11px] text-zinc-400">simulasi-pesangon-phk</div>
      </div>

      {/* Contoh Pertanyaan User */}
      <div className="mt-5 flex justify-end">
        <div className="max-w-[85%] rounded-2xl bg-blue-600 px-4 py-2.5 text-xs sm:text-sm text-white">
          Gaji tetap saya Rp8.000.000, masa kerja 6 tahun, terkena PHK efisiensi. Estimasi pesangon bersihnya berapa?
        </div>
      </div>

      {/* Jawaban Terstruktur Python + AI */}
      <div className="mt-4 rounded-2xl border border-white/80 bg-white/55 backdrop-blur-md p-4 sm:p-5 space-y-3.5 shadow-xs">
        <div className="flex items-center justify-between">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700">
            <ShieldCheck className="size-4" />
            <span>PP No. 35 Tahun 2021 · Pasal 43 ayat (2)</span>
          </div>
          <span className="font-mono-num text-[11px] text-zinc-400">1x UP + 1x UPMK</span>
        </div>

        <div className="divide-y divide-zinc-100 text-xs sm:text-sm">
          <div className="flex items-center justify-between py-2">
            <span className="text-zinc-600">Uang Pesangon (7 bulan upah)</span>
            <span className="font-mono-num font-medium text-zinc-900">Rp56.000.000</span>
          </div>
          <div className="flex items-center justify-between py-2">
            <span className="text-zinc-600">Penghargaan Masa Kerja (3 bulan)</span>
            <span className="font-mono-num font-medium text-zinc-900">Rp24.000.000</span>
          </div>
          <div className="flex items-center justify-between py-2">
            <span className="text-zinc-600">PPh 21 Final (PP 68/2009)</span>
            <span className="font-mono-num text-zinc-500">-Rp1.500.000</span>
          </div>
          <div className="flex items-center justify-between pt-3 font-semibold">
            <span className="text-zinc-950">Estimasi Terima Bersih</span>
            <span className="font-mono-num text-base text-blue-700">Rp78.500.000</span>
          </div>
        </div>

        <div className="flex items-center justify-between pt-1 text-[11px] text-zinc-500">
          <span className="inline-flex items-center gap-1 text-blue-700 font-medium">
            <CheckCircle2 className="size-3.5" />
            Dihitung mesin Python
          </span>
          <span>Rujukan: PP 35/2021 &amp; PP 68/2009</span>
        </div>
      </div>
    </div>
  )
}
