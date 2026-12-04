import React from 'react'
import { formatRupiah } from '../api'

export default function FanChart({ rows = [], targetDana = 0 }) {
  if (!rows.length) return null

  const W = 760
  const H = 300
  const PAD = { top: 20, right: 24, bottom: 36, left: 78 }
  const innerW = W - PAD.left - PAD.right
  const innerH = H - PAD.top - PAD.bottom

  const maxY = Math.max(
    targetDana || 0,
    ...rows.map((r) => Math.max(r['Optimis (P90)'] || 0, r['Setoran Pokok'] || 0))
  ) * 1.06

  const xScale = (idx) => PAD.left + (idx / Math.max(1, rows.length - 1)) * innerW
  const yScale = (val) => PAD.top + innerH - (val / Math.max(1, maxY)) * innerH

  const p90Pts = rows.map((r, i) => `${xScale(i)},${yScale(r['Optimis (P90)'])}`)
  const p10PtsRev = [...rows]
    .reverse()
    .map((r, i) => `${xScale(rows.length - 1 - i)},${yScale(r['Pesimis (P10)'])}`)
  const areaPoints = [...p90Pts, ...p10PtsRev].join(' ')

  const linePath = (key) =>
    rows.map((r, i) => `${i === 0 ? 'M' : 'L'} ${xScale(i)} ${yScale(r[key] || 0)}`).join(' ')

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => maxY * t)
  const targetY = yScale(targetDana)

  return (
    <div className="w-full overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
        {yTicks.map((val, idx) => {
          const y = yScale(val)
          return (
            <g key={idx}>
              <line x1={PAD.left} y1={y} x2={W - PAD.right} y2={y} stroke="#E4E4E7" strokeWidth="1" />
              <text
                x={PAD.left - 8}
                y={y + 4}
                textAnchor="end"
                className="fill-zinc-500 text-[10px] tabular-nums"
              >
                {val >= 1_000_000_000
                  ? `Rp${(val / 1_000_000_000).toFixed(1)}M`
                  : `Rp${Math.round(val / 1_000_000)}jt`}
              </text>
            </g>
          )
        })}

        {/* Rentang P10 - P90 */}
        <polygon points={areaPoints} fill="#2563EB" fillOpacity="0.14" />

        {/* Garis Target */}
        {targetDana > 0 && targetY >= PAD.top && targetY <= PAD.top + innerH && (
          <g>
            <line
              x1={PAD.left}
              y1={targetY}
              x2={W - PAD.right}
              y2={targetY}
              stroke="#D97706"
              strokeWidth="1.5"
              strokeDasharray="5 4"
            />
            <text
              x={W - PAD.right}
              y={targetY - 6}
              textAnchor="end"
              className="fill-amber-700 text-[10px] font-medium"
            >
              Target {formatRupiah(targetDana)}
            </text>
          </g>
        )}

        {/* Garis Setoran Pokok, P10, P50, P90 */}
        <path d={linePath('Setoran Pokok')} fill="none" stroke="#71717A" strokeWidth="1.75" strokeDasharray="4 3" />
        <path d={linePath('Pesimis (P10)')} fill="none" stroke="#2563EB" strokeOpacity="0.55" strokeWidth="1.5" />
        <path d={linePath('Optimis (P90)')} fill="none" stroke="#2563EB" strokeOpacity="0.55" strokeWidth="1.5" />
        <path d={linePath('Normal (P50)')} fill="none" stroke="#1D4ED8" strokeWidth="2.75" />

        {/* Sumbu X */}
        {rows.map((r, i) => {
          const step = Math.max(1, Math.ceil(rows.length / 8))
          if (i % step !== 0 && i !== rows.length - 1) return null
          return (
            <text
              key={r.Tahun}
              x={xScale(i)}
              y={H - 10}
              textAnchor="middle"
              className="fill-zinc-500 text-[10px] tabular-nums"
            >
              Thn {r.Tahun}
            </text>
          )
        })}
      </svg>

      <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-zinc-500">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-4 rounded-sm bg-blue-600/20 border border-blue-600/40" />
          Rentang P10–P90
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4 bg-blue-700" />
          Normal (P50)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-zinc-500" />
          Setoran Pokok
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-amber-600" />
          Target Dana
        </span>
      </div>
    </div>
  )
}
