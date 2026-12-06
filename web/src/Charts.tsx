import { useEffect, useId, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import type { Point } from './types'
import { dateLabel } from './format'

const dayMs = 86400000
export function recentHistory(series: Point[], days: number) {
  if (!series.length) return []
  const first = Date.parse(series[series.length - 1].date) - (days - 1) * dayMs
  return series.filter((p) => Date.parse(p.date) >= first)
}

type ChartPoint = Point & { future: boolean }
function pathFor(series: ChartPoint[], x: (p: ChartPoint) => number, y: (n: number) => number) {
  let previous: number | null = null
  let path = ''
  for (const p of series) {
    if (p.score === null) {
      previous = null
      continue
    }
    const t = Date.parse(p.date)
    const command = previous !== null && t - previous <= dayMs ? 'L' : 'M'
    path += command + x(p).toFixed(2) + ',' + y(p.score).toFixed(2) + ' '
    previous = t
  }
  return path.trim()
}

export function StressChart({
  history,
  forecast,
  large = false,
  label = 'Fleet mean exposure',
}: {
  history: Point[]
  forecast: Point[]
  large?: boolean
  label?: string
}) {
  const id = useId().replaceAll(':', '')
  const host = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(large ? 900 : 640)
  const hasData = [...history, ...forecast].some((p) => p.score !== null)
  useEffect(() => {
    const element = host.current
    if (!element) return
    const resize = () => setWidth(Math.max(180, Math.round(element.getBoundingClientRect().width)))
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(element)
    return () => observer.disconnect()
  }, [hasData])
  const [activeDate, setActiveDate] = useState<string | null>(null)
  const points: ChartPoint[] = [
    ...history.map((p) => ({ ...p, future: false })),
    ...forecast.map((p) => ({ ...p, future: true })),
  ]
  const values = points.flatMap((p) => (p.score === null ? [] : [p.score]))
  if (!values.length)
    return (
      <div className="chart-empty">An outlook appears when weather inputs support a score.</div>
    )
  const W = width,
    H = large
      ? Math.min(235, Math.max(170, width * 0.32))
      : Math.min(146, Math.max(106, width * 0.22)),
    l = 32,
    r = 20,
    t = 22,
    b = 25
  const start = Date.parse(points[0].date),
    end = Date.parse(points.at(-1)!.date)
  const x = (p: ChartPoint) =>
    l + ((Date.parse(p.date) - start) / Math.max(dayMs, end - start)) * (W - l - r)
  const step =
    Math.max(...values) - Math.min(...values) > 46
      ? 25
      : Math.max(...values) - Math.min(...values) > 20
        ? 10
        : 5
  const min = Math.max(0, Math.floor((Math.min(...values) - 1) / step) * step)
  const max = Math.max(
    min + step,
    Math.min(100, Math.ceil((Math.max(...values) + 1) / step) * step),
  )
  const y = (value: number) => t + ((max - value) / (max - min)) * (H - b - t)
  const idx = points.findIndex((p) => p.date === activeDate)
  const active = points[idx] ?? null
  const historic = points.filter((p) => !p.future),
    future = points.filter((p) => p.future)
  const last = historic.at(-1)
  const historicPath = pathFor(historic, x, y),
    futurePath = pathFor(last ? [last, ...future] : future, x, y)
  const tickValues = []
  for (let v = min; v <= max; v += step) tickValues.push(v)
  const tickIndices = new Set(
    (width < 380 ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1]).map((f) =>
      Math.round((points.length - 1) * f),
    ),
  )
  function focusPoint(event: PointerEvent<SVGSVGElement>) {
    const svg = event.currentTarget,
      matrix = svg.getScreenCTM()
    if (!matrix) return
    const position = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()).x
    setActiveDate(
      points.reduce((a, p) => (Math.abs(x(p) - position) < Math.abs(x(a) - position) ? p : a)).date,
    )
  }
  function keypress(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === 'Escape') {
      setActiveDate(null)
      return
    }
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    let next = idx + (event.key === 'ArrowLeft' ? -1 : 1)
    if (event.key === 'Home') next = 0
    if (event.key === 'End') next = points.length - 1
    setActiveDate(points[Math.max(0, Math.min(points.length - 1, next))].date)
  }
  return (
    <div ref={host} className={'stress-chart ' + (large ? 'chart-large' : '')}>
      <svg
        viewBox={'0 0 ' + W + ' ' + H}
        role="img"
        aria-label={label + '. Use left and right arrows to explore daily scores.'}
        tabIndex={0}
        onFocus={() => setActiveDate(last?.date ?? points[0].date)}
        onBlur={() => setActiveDate(null)}
        onKeyDown={keypress}
        onPointerMove={focusPoint}
        onPointerDown={focusPoint}
        onPointerLeave={() => setActiveDate(null)}
      >
        <defs>
          <linearGradient id={'slope' + id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#8471da" stopOpacity=".18" />
            <stop offset="100%" stopColor="#8471da" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {future.length > 0 && last && (
          <rect
            x={x(last)}
            y={t - 8}
            width={Math.max(0, W - r - x(last))}
            height={H - b - t + 8}
            fill="#f7f5fd"
          />
        )}
        {tickValues.map((v) => (
          <g key={v}>
            <line x1={l} x2={W - r} y1={y(v)} y2={y(v)} stroke="#e0e4ea" strokeDasharray="3 4" />
            <text x={l - 9} y={y(v) + 3} textAnchor="end">
              {v}
            </text>
          </g>
        ))}
        {[historicPath, futurePath].flatMap((path, j) =>
          path
            .split(/(?=M)/)
            .filter(Boolean)
            .map((line, i) => {
              const coords = line.match(/[-\d.]+,[-\d.]+/g) ?? []
              const left = coords[0]?.split(',')[0],
                right = coords.at(-1)?.split(',')[0]
              return (
                <path
                  key={j + '-' + i}
                  d={line + 'L' + right + ',' + (H - b) + ' L' + left + ',' + (H - b) + 'Z'}
                  fill={'url(#slope' + id + ')'}
                />
              )
            }),
        )}
        {future.length > 0 && last && (
          <line
            x1={x(last)}
            x2={x(last)}
            y1={t - 8}
            y2={H - b}
            stroke="#aa9bd0"
            strokeDasharray="3 4"
          />
        )}
        <path
          d={historicPath}
          fill="none"
          stroke="#6a55bd"
          strokeWidth="2.8"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <path
          d={futurePath}
          fill="none"
          stroke="#7a62c7"
          strokeWidth="2.8"
          strokeDasharray="5 4"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {points.map((p, i) => (
          <g key={p.date}>
            {p.score !== null && (
              <circle
                cx={x(p)}
                cy={y(p.score)}
                r={p.future ? 2.8 : 1.9}
                fill={p.future ? 'white' : '#6b56bc'}
                stroke="#6b56bc"
                strokeWidth="1.6"
              />
            )}
            {tickIndices.has(i) && (
              <text
                x={x(p)}
                y={H - 5}
                textAnchor={i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle'}
              >
                {dateLabel(p.date, { month: 'short', day: 'numeric' })}
              </text>
            )}
          </g>
        ))}
        {active && (
          <g>
            <line x1={x(active)} x2={x(active)} y1={t - 4} y2={H - b} stroke="#5c5176" />
            {active.score !== null && (
              <circle
                r="5"
                cx={x(active)}
                cy={y(active.score)}
                fill="#7058bd"
                stroke="white"
                strokeWidth="2"
              />
            )}
          </g>
        )}
      </svg>
      {active && (
        <span className="chart-tooltip" role="status">
          {dateLabel(active.date, { month: 'short', day: 'numeric' })} ·{' '}
          {active.future ? 'Outlook' : 'Observed'} <b>{active.score ?? 'Unscored'}</b>
        </span>
      )}
    </div>
  )
}
export function ChartKey({ future = 'Outlook' }: { future?: string }) {
  return (
    <div className="chart-key">
      <span>
        <i />
        Observed
      </span>
      <span>
        <i />
        {future}
      </span>
    </div>
  )
}
