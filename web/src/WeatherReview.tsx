import { useEffect, useState } from 'react'
import { RefreshCw, Settings2, Wind } from 'lucide-react'
import { request } from './api'
import { PageHeading } from './ui'
import { stamp, post } from './reviewFormat'
import './review.css'
import { Shortlist } from './Shortlist'

type Cell = {
  cell: string
  stale?: boolean
  flags?: string[]
  state: string
  age?: number
  checked: string
  success: string
  issued?: string
  seen?: string
  error: string
  hours?: number
  version?: number
  peak?: number
}
type Status = {
  points: string[]
  approval: string
  start: string
  end: string
  cells: Cell[]
  failures: Record<string, string>
  age: number | null
  minutes: number | null
  due: string
  result: string
  retry: string
}
export function WeatherReview() {
  const [status, setStatus] = useState<Status>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [approved, setApproved] = useState(false)
  const [age, setAge] = useState('')
  const [minutes, setMinutes] = useState('60')
  async function run(path = '', body?: unknown) {
    setBusy(true)
    setError('')
    try {
      const s = await request<Status>('/api/nws' + path, body ? post(body) : undefined)
      setStatus(s)
      setAge(String(s.age ?? ''))
      setMinutes(String(s.minutes ?? 60))
      if (status?.approval !== s.approval) setApproved(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    void run()
  }, [])
  const allowed = approved && !!status?.points.length && !busy
  return (
    <div className="weather-review">
      <PageHeading title="72-hour review">
        <a href="#forecast" className="btn">
          Daily outlook
        </a>
        <button className="btn" disabled={busy} onClick={() => run()}>
          Reload saved data
        </button>
      </PageHeading>
      {error && (
        <p role="alert" className="wf-error">
          {error}
        </p>
      )}
      {busy && <p role="status">Checking weather records…</p>}
      {status && (
        <>
          <section className="weather-panel panel">
            <div className="wx-row">
              <Wind size={20} />
              <h2>NWS · Peak gust</h2>
              <span>{status.cells.length} weather cells</span>
            </div>
            <p>
              {stamp(status.start)} – {stamp(status.end)} · UTC
            </p>
            {status.result && <p role="status">{status.result}</p>}
            {status.cells.some(
              (c) =>
                c.stale ||
                c.error ||
                c.hours !== 72 ||
                c.state === 'unknown' ||
                c.state === 'last good',
            ) && (
              <div className="wx-warning">
                {status.cells.filter((c) => c.hours !== 72).length} incomplete ·{' '}
                {status.cells.filter((c) => c.stale).length} stale ·{' '}
                {status.cells.filter((c) => c.state === 'unknown').length} unknown age ·{' '}
                {status.cells.filter((c) => c.error || c.state === 'last good').length} failed or
                last good
                {status.cells.some((c) => c.flags?.includes('ambiguous')) && (
                  <p>
                    Peaks cross a boundary. Try a shorter custom window aligned to a whole hour.
                  </p>
                )}
              </div>
            )}
            {status.retry && <p>Rate limited until {stamp(status.retry)}</p>}
            {Object.entries(status.failures).map(([id, reason]) => (
              <p key={id} className="wx-warning">
                {id} · {reason}
              </p>
            ))}
            {!status.points.length && (
              <p>
                Import overhead distribution lines in <a href="#assets">Asset inventory</a>.
              </p>
            )}
            <details open={!status.cells.length}>
              <summary>
                <Settings2 size={15} /> Local refresh ·{' '}
                {status.minutes ? 'Every ' + status.minutes + ' min' : 'Off'}
              </summary>
              <p>National Weather Service · api.weather.gov</p>
              <p>
                Lookup sends latitude and longitude. Grid requests send office and grid coordinates,
                the ClimaGrid User-Agent and cache headers. IDs, names and notes stay local.
              </p>
              <details>
                <summary>Coordinates to send ({status.points.length})</summary>
                <pre>{status.points.join('\n')}</pre>
              </details>
              <label className="wx-row">
                <input
                  type="checkbox"
                  checked={approved}
                  onChange={(e) => setApproved(e.target.checked)}
                />
                Allow these locations for NWS retrieval
              </label>
              <div className="wx-row">
                <button
                  className="btn primary"
                  disabled={!allowed}
                  onClick={() => run('/refresh', { approval: status.approval })}
                >
                  <RefreshCw size={14} />
                  Refresh now
                </button>
                <label>
                  Interval (min)
                  <input
                    type="number"
                    min={15}
                    max={1440}
                    value={minutes}
                    onChange={(e) => setMinutes(e.target.value)}
                  />
                </label>
                <label>
                  Maximum source age (h)
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={age}
                    placeholder="Unset"
                    onChange={(e) => setAge(e.target.value)}
                  />
                </label>
                <button
                  className="btn"
                  disabled={!allowed || !minutes}
                  onClick={() =>
                    run('/schedule', {
                      approval: status.approval,
                      minutes: Number(minutes),
                      age: age ? Number(age) : null,
                    })
                  }
                >
                  Enable schedule
                </button>
                <button
                  className="btn"
                  disabled={busy}
                  onClick={() => run('/schedule', { age: age ? Number(age) : null })}
                >
                  {status.minutes ? 'Disable schedule' : 'Save age limit'}
                </button>
              </div>
            </details>
            {status.due && <p>Next check · {stamp(status.due)}</p>}
            <p>
              {status.age
                ? 'Source age limit · ' + status.age + ' h'
                : 'Watches disabled · Set a maximum source age.'}
            </p>
            {status.cells.length > 0 && (
              <details>
                <summary>Cell checks and source times</summary>
                {status.cells.map((c) => (
                  <article key={c.cell}>
                    <strong>
                      {c.cell} · {c.peak ?? '—'} m/s · {c.hours ?? 0}/72 h · source {c.state}
                      {c.stale && c.state !== 'stale' && ' · stale'} ·{' '}
                      {c.hours === 72 ? 'Full support' : 'Incomplete'}
                    </strong>
                    <p>
                      {c.error} Source age {c.age == null ? 'unknown' : c.age.toFixed(1) + ' h'} ·
                      Issued {stamp(c.issued)} · First seen {stamp(c.seen)}
                    </p>
                    <p>
                      Checked {stamp(c.checked)} · Last success {stamp(c.success)} · Version{' '}
                      {c.version ?? '—'}
                    </p>
                  </article>
                ))}
              </details>
            )}
          </section>
          <Shortlist status={status} />
        </>
      )}
    </div>
  )
}
