import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { request } from './api'
import { stamp, post } from './reviewFormat'
import type { Review } from './Shortlist'

const statuses = {
  actionable: 'Confirmed actionable',
  no_action: 'No actionable finding',
  inconclusive: 'Inconclusive',
  inaccessible: 'Inaccessible',
  skipped: 'Skipped',
  pending: 'Pending',
}
type Event = {
  id: string
  asset_id: string
  status: keyof typeof statuses
  category: string
  source: string
  visited: string
  minutes: number
  note: string
  supersedes?: string
}
type Metrics = {
  selected: number
  verified: number
  unknown: number
  confirmed: number
  underfill: boolean
  bounds: number[] | null
  visits: number
  minutes: number
  repeats: number
  estimate?: number
  standard_error?: number
}
interface Results {
  design: { method: string; cutoff: string; rule: string; utility: string[]; rubric: string }
  utility: Metrics
  climagrid: Metrics
  union: Metrics
  outside: Metrics
  overlap: number
  excluded: number
  eligible: number
  scored: number
  overrides: number
  difference: number | null
  paired_interval: number[] | null
  events: Event[]
  missing_response: string[]
}
const percent = (v: number) => Number((v * 100).toFixed(2)) + '%'
function Score({ name, m }: { name: string; m: Metrics }) {
  return (
    <article>
      <h3>{name}</h3>
      <strong>
        {m.selected ? m.confirmed + '/' + m.selected + ' confirmed' : 'No selections'}{' '}
        {m.underfill && '· Underfilled'}
      </strong>
      <p>
        {m.verified} verified · {m.unknown} unknown · {m.minutes} min
      </p>
      {m.bounds && (
        <p>
          Yield {percent(m.bounds[0])}
          {m.unknown > 0 && ' – ' + percent(m.bounds[1])}
        </p>
      )}
      {m.estimate != null && (
        <p>
          Weighted estimate {percent(m.estimate)} · Standard error {percent(m.standard_error!)}
        </p>
      )}
    </article>
  )
}
export function Findings({ doc }: { doc: Review }) {
  const [result, setResult] = useState<Results>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [correction, setCorrection] = useState<Event>()
  const [gis, setGis] = useState<Record<string, (string | number)[]>>()
  const url = '/api/reviews/' + doc.id
  useEffect(() => {
    request<Results>(url + '/findings')
      .then(setResult)
      .catch((e) => setError(e.message))
  }, [url])
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const data = Object.fromEntries(new FormData(form))
    setError('')
    setBusy(true)
    try {
      const report = await request<Results>(
        url + '/findings',
        post({
          ...data,
          minutes: Number(data.minutes),
          visited: data.visited + 'Z',
          supersedes: correction?.id,
        }),
      )
      setResult(report)
      setCorrection(undefined)
      form.reset()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const replaced = new Set(result?.events.map((v) => v.supersedes))
  return (
    <section tabIndex={-1} aria-label="Visit evidence" className="panel weather-panel findings">
      <h2>Field findings</h2>
      {result && (
        <>
          <p>
            {result.design.method} · {result.design.rule} · {result.design.rubric} · Cutoff{' '}
            {stamp(result.design.cutoff, doc.zone)}
          </p>
          <p>
            {result.eligible} eligible · {result.scored} fully covered · {result.excluded} excluded
            · {result.overrides} overrides · {result.overlap} in both lists
          </p>
          <div className="yield-grid">
            <Score name="ClimaGrid" m={result.climagrid} />
            {result.utility.selected > 0 && <Score name="Utility" m={result.utility} />}
          </div>
          {result.difference != null && (
            <strong>
              Yield difference · {Number((100 * result.difference).toFixed(2))} percentage points
            </strong>
          )}
          {result.paired_interval && (
            <p>Paired feeder interval (95%) · {result.paired_interval.map(percent).join(' to ')}</p>
          )}
          <p role="status">
            {result.union.visits} list {result.union.visits === 1 ? 'visit' : 'visits'} ·{' '}
            {result.union.repeats} repeat · {result.union.minutes} min · {result.outside.visits}{' '}
            outside visits ({result.outside.confirmed} confirmed)
          </p>
          {result.missing_response.length > 0 && (
            <p className="wx-warning">
              Missing sample responses · {result.missing_response.join(', ')}
            </p>
          )}
          <details>
            <summary>Frozen lists and GIS check</summary>
            <p>ClimaGrid · {doc.selected.join(', ') || 'Empty'}</p>
            <p>Utility · {result.design.utility.join(', ') || 'Empty'}</p>
            <label>
              Check point GeoJSON by asset_id
              <input
                type="file"
                accept=".geojson,.json"
                onChange={async (e) => {
                  const file = e.target.files?.[0]
                  if (!file) return
                  const form = new FormData()
                  form.append('file', file)
                  setError('')
                  setGis(undefined)
                  try {
                    setGis(await request(url + '/reconcile', { method: 'POST', body: form }))
                  } catch (e) {
                    setError((e as Error).message)
                  }
                }}
              />
            </label>
            {gis &&
              Object.entries(gis).map(([k, v]) => (
                <p key={k}>
                  {k.replace('_', ' ')} · {v.join(', ') || 'None'}
                </p>
              ))}
          </details>
          {doc.rows.length > 0 && (
            <form className="visit-form" onSubmit={save} key={correction?.id ?? 'add'}>
              <h3>{correction ? 'Correct visit' : 'Record a visit'}</h3>
              <div className="wx-row">
                <label>
                  Line ID
                  <select name="asset_id" defaultValue={correction?.asset_id}>
                    {doc.rows
                      .filter((r) => !correction || r.asset_id === correction.asset_id)
                      .map((r) => (
                        <option key={r.asset_id}>{r.asset_id}</option>
                      ))}
                  </select>
                </label>
                <label>
                  Visit time (UTC)
                  <input
                    name="visited"
                    type="datetime-local"
                    step="1"
                    required
                    defaultValue={correction?.visited.slice(0, 19)}
                  />
                </label>
                <label>
                  Verification
                  <select name="status" required defaultValue={correction?.status ?? ''}>
                    <option disabled value="">
                      Select outcome
                    </option>
                    {Object.entries(statuses).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Finding category
                  <input
                    name="category"
                    required
                    maxLength={100}
                    defaultValue={correction?.category}
                  />
                </label>
                <label>
                  Evidence source
                  <input name="source" required maxLength={120} defaultValue={correction?.source} />
                </label>
                <label>
                  Minutes
                  <input
                    name="minutes"
                    type="number"
                    min="0"
                    max="1440"
                    required
                    defaultValue={correction?.minutes}
                  />
                </label>
              </div>
              <label>
                Local note (optional)
                <input name="note" maxLength={2000} defaultValue={correction?.note} />
              </label>
              <div className="wx-row">
                <button className="btn primary" disabled={busy}>
                  {correction ? 'Append correction' : 'Save visit'}
                </button>
                {correction && (
                  <button type="button" className="btn" onClick={() => setCorrection(undefined)}>
                    Cancel correction
                  </button>
                )}
              </div>
            </form>
          )}
          {result.events.map((v) => (
            <article key={v.id}>
              <strong>
                {v.asset_id} · {statuses[v.status]} {replaced.has(v.id) && '· Superseded'}
              </strong>
              <p>
                {v.category} · {v.source} · {stamp(v.visited, doc.zone)} · {v.minutes} min
              </p>
              <p>{v.note}</p>
              <small>
                Event {v.id} {v.supersedes && '· Corrects ' + v.supersedes}
              </small>
              {!replaced.has(v.id) && (
                <div>
                  <button className="btn" onClick={() => setCorrection(v)}>
                    Correct visit
                  </button>
                </div>
              )}
            </article>
          ))}
        </>
      )}
      {error && (
        <p role="alert" className="wf-error">
          {error}
        </p>
      )}
    </section>
  )
}
