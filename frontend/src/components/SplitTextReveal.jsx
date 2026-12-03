import React, { useEffect, useMemo, useRef, useState } from 'react'

export default function SplitTextReveal({
  text,
  as: Tag = 'h2',
  className = '',
  charDelay = 20,
  baseDelay = 0,
  immediate = false,
}) {
  const ref = useRef(null)
  const [visible, setVisible] = useState(immediate)

  useEffect(() => {
    if (immediate) {
      const t = setTimeout(() => setVisible(true), 40)
      return () => clearTimeout(t)
    }

    const el = ref.current
    if (!el) return

    const prefersReduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
    if (prefersReduced) {
      setVisible(true)
      return
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { threshold: 0.2, rootMargin: '0px 0px -100px 0px' }
    )

    observer.observe(el)
    return () => observer.disconnect()
  }, [immediate])

  const words = useMemo(() => {
    let globalIndex = 0
    return (text || '').split(' ').map((word, wIdx, arr) => {
      const chars = word.split('').map((ch) => {
        const idx = globalIndex++
        return { ch, idx }
      })
      return { word, chars, isLast: wIdx === arr.length - 1 }
    })
  }, [text])

  return (
    <Tag ref={ref} className={className} aria-label={text}>
      {words.map((w, wIdx) => (
        <React.Fragment key={wIdx}>
          <span className="inline-block whitespace-nowrap" aria-hidden="true">
            {w.chars.map(({ ch, idx }) => (
              <span key={idx} className="inline-block overflow-hidden align-bottom pb-[0.06em] -mb-[0.06em]">
                <span
                  style={{
                    transitionDelay: `${baseDelay + idx * charDelay}ms`,
                    transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
                  }}
                  className={`inline-block transition-[transform,opacity] duration-[900ms] motion-reduce:transition-none ${
                    visible ? 'translate-y-0 opacity-100' : 'translate-y-[110%] opacity-0'
                  }`}
                >
                  {ch}
                </span>
              </span>
            ))}
          </span>
          {!w.isLast ? ' ' : null}
        </React.Fragment>
      ))}
    </Tag>
  )
}
