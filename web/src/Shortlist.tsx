import { useEffect, useState } from 'react'
import { Printer } from 'lucide-react'
import { Findings } from './Findings'
import { request } from './api'
import { MapView } from './MapView'
import { Dialog } from './workflows/shared'
import { stamp, post } from './reviewFormat'

interface Line {
  asset_id: string
  name: string | null
  area: string | null
  lat: number
  lon: number
  cell: string | null
  version?: number
  previous?: number
  peak: number | null
  support: string[] | null
  possible: number | null
  prior: number | null
  change: number | null
  reason: string
  hours: number
  unknown: number
  complete: boolean
  flags: string[]
  state: string
  stale?: boolean
  age?: number
  issued?: string
  seen?: string
  success?: string
}
interface Rule {
  threshold: number
  operator: string
  area: string
}
interface Index {
  items: { id: string; decision: string }[]
  active: number
  unknown: number
  rule?: Rule
}
export interface Review {
  id: string
  decision: string
  zone: string
  start: string
  end: string
  hours: number
  capacity: number
  ties: string[]
  cell_count: number
  rows: Line[]
  excluded: Record<string, string>
  selected: string[]
  overrides: Record<string, string>
  rule: Rule | null
  age_limit: number | null
  events: { new: boolean; cell: string; ids: string[]; state: string; episode: number }[]
}
const span = (doc: Review) =>
  stamp(doc.start, doc.zone) + ' – ' + stamp(doc.end, doc.zone) + ' · ' + doc.zone
const number = (n: number) => Number(n.toFixed(2))
const windows = [
  [0, 72],
  [0, 24],
  [24, 24],
  [48, 24],
]

function Evidence({ line: r, doc }: { line: Line; doc: Review }) {
  return (
    <>
      <strong>
        {r.change == null
          ? r.peak == null
            ? 'Unknown'
            : number(r.peak) + ' m/s'
          : number(r.prior!) +
            ' → ' +
            number(r.peak!) +
            ' m/s (' +
            (r.change > 0 ? '+' : '') +
            number(r.change) +
            ')'}
      </strong>
      {r.change == null && <span>No pair · {r.reason}</span>}
      <span>
        {number(r.hours)}/{doc.hours} h · {number(r.unknown)} h unknown · source {r.state}
        {r.stale && r.state !== 'stale' && ' · stale'} · age{' '}
        {r.age == null ? 'unknown' : number(r.age) + ' h'}
      </span>
      {r.support && <span>Peak · {r.support.map((t) => stamp(t, doc.zone)).join(' – ')}</span>}
      {r.flags.length > 0 && (
        <span className="wx-warning">
          {r.flags.join(', ')} {r.possible != null && '· Possible ' + number(r.possible) + ' m/s'}
        </span>
      )}
    </>
  )
}

function Frozen({ doc }: { doc: Review }) {
  const [id, setId] = useState('')
  const line = doc.rows.find((r) => r.asset_id === id)
  const markers = doc.rows.map((r) => ({
    ...r,
    name: r.name || r.asset_id,
    area: r.area || '',
    score: r.peak,
    band: doc.selected.includes(r.asset_id) ? ('low' as const) : ('unknown' as const),
    gustLabel:
      r.asset_id +
      ' · ' +
      (r.peak ?? 'Unknown') +
      ' m/s · ' +
      (doc.selected.includes(r.asset_id) ? 'Selected' : 'Unselected'),
  }))
  const groups = new Map<string, string[]>()
  for (const r of doc.rows) {
    if (!r.cell) continue
    if (!groups.has(r.cell)) groups.set(r.cell, [])
    groups.get(r.cell)!.push(r.asset_id)
  }
  const complete = doc.rows.filter((r) => r.complete)
  const manual = doc.rows.filter((r) => !r.complete)
  function list(rows: Line[]) {
    return rows.map((r) => (
      <button key={r.asset_id} className="gust-line" onClick={() => setId(r.asset_id)}>
        <span>
          <b>
            {r.asset_id} · {r.name}
          </b>
          <span>
            {r.cell || 'Unmapped'} · v{r.version ?? '—'}
          </span>
          <span>
            {doc.selected.includes(r.asset_id)
              ? 'Selected'
              : r.complete
                ? 'Reserve'
                : 'Manual review'}
            {doc.ties.includes(r.asset_id) && ' · Boundary tie'}
          </span>
        </span>
        <span>
          <Evidence line={r} doc={doc} />
        </span>
      </button>
    ))
  }
  return (
    <section className="panel weather-panel frozen">
      <div className="wx-row">
        <h2>Gust shortlist</h2>
        <button
          className="btn"
          onClick={() => document.querySelector<HTMLElement>('.findings')?.focus()}
        >
          Field findings ↓
        </button>
        <a className="btn primary" href={'/api/reviews/' + doc.id + '/brief'} download>
          <Printer size={15} />
          Printable brief
        </a>
      </div>
      <strong>{span(doc)}</strong>
      <details>
        <summary>Exact UTC interval</summary>
        <p>
          {doc.start} – {doc.end}
        </p>
        <p>Decision {doc.decision}</p>
      </details>
      <p>
        Review <code>{doc.id}</code> · NWS · Decision {stamp(doc.decision, doc.zone)} · Age limit{' '}
        {doc.age_limit ?? 'unset'} h
      </p>
      <div className="wx-row wx-counts">
        <b>
          {complete.length} of {doc.rows.length} covered
        </b>
        <b>{manual.length} incomplete</b>
        <b>{doc.cell_count} cells</b>
        <b>
          {doc.selected.length}/{doc.capacity} selected
        </b>
        <b>{Object.keys(doc.excluded).length} excluded</b>
      </div>
      <details>
        <summary>Weather cells and exclusions</summary>
        {Array.from(groups, ([name, ids]) => (
          <p key={name}>
            {name} · {ids.join(', ')}
          </p>
        ))}
        {Object.entries(doc.excluded).map(([id, why]) => (
          <p key={id}>
            {id} · {why}
          </p>
        ))}
      </details>
      {doc.events.length > 0 && (
        <section>
          <h3>
            Cell watches · Gust {doc.rule?.operator} {doc.rule?.threshold} m/s
          </h3>
          {doc.events.map((e) => (
            <p key={(e.cell ?? 'missing') + '-' + e.ids[0]}>
              {e.new ? 'New · ' : ''}
              {e.state} · {e.cell || 'No cell'} · {e.ids.join(', ')}
            </p>
          ))}
        </section>
      )}
      {markers.length > 0 && (
        <>
          <MapView assets={markers} onAsset={setId} />
          <p>Mint · Selected　Gray · Other lines　Numbers group nearby sites.</p>
        </>
      )}
      <p>
        Highest gust first. Text ID breaks ties at capacity. For planning only.{' '}
        <a href="#inspections">Daily inspection queue</a>
      </p>
      {Object.entries(doc.overrides).map(([asset, reason]) => (
        <p key={asset}>
          Override · {asset} · {reason}
        </p>
      ))}
      {manual.length > 0 && (
        <div>
          <h3>Incomplete · Check known peaks</h3>
          {list(manual)}
        </div>
      )}
      <div>
        <h3>Full coverage · Peak gust</h3>
        {list(complete)}
      </div>
      {line && (
        <Dialog title={'Gust evidence · ' + id} drawer onClose={() => setId('')}>
          <div className="wf-drawer-body gust-detail">
            <p>
              Review {doc.id} · {span(doc)}
            </p>
            <h3>
              {line.name} · {line.cell || 'No cell'}
            </h3>
            <Evidence doc={doc} line={line} />
            <p>
              NWS v{line.version ?? '—'} · Prior v{line.previous ?? '—'}
            </p>
            <p>
              Issued {stamp(line.issued, doc.zone)}
              <br />
              First seen {stamp(line.seen, doc.zone)}
              <br />
              Last success {stamp(line.success, doc.zone)}
            </p>
          </div>
        </Dialog>
      )}
    </section>
  )
}

export function Shortlist({ status }: { status: { age: number | null; start: string } }) {
  const [doc, setDoc] = useState<Review>()
  const [index, setIndex] = useState<Index>({ items: [], active: 0, unknown: 0 })
  const [zone, setZone] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone)
  const [capacity, setCapacity] = useState('5')
  const [choice, setChoice] = useState(0)
  const [offset, setOffset] = useState('0')
  const [hours, setHours] = useState('3')
  const [align, setAlign] = useState(false)
  const [utility, setUtility] = useState('')
  const [followup, setFollowup] = useState('168')
  const [area, setArea] = useState('')
  const [threshold, setThreshold] = useState('')
  const [operator, setOperator] = useState('>=')
  const [override, setOverride] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function load() {
    const data = await request<Index>('/api/reviews')
    setIndex(data)
    return data
  }
  useEffect(() => {
    load().catch((e) => setError(e.message))
  }, [status])
  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function save() {
    const [from, length] = windows[choice] ?? [Number(offset), Number(hours)]
    return act(async () => {
      const result = await request<Review>(
        '/api/reviews',
        post({
          zone,
          capacity: Number(capacity),
          offset: from,
          hours: length,
          align: choice === 4 && align,
          area,
          design: {
            utility: utility
              .split(/\r?\n/)
              .map((i) => i.trim())
              .filter(Boolean),
            followup_hours: Number(followup),
          },
          threshold: status.age != null && threshold !== '' ? Number(threshold) : null,
          operator,
          overrides: override ? { [override]: reason } : {},
        }),
      )
      setDoc(result)
      await load()
    })
  }
  return (
    <>
      <section className="panel weather-panel">
        <div className="wx-row">
          <h2>Inspection planning</h2>
          {index.items.length > 0 && (
            <label>
              Saved reviews
              <select
                value={doc?.id ?? ''}
                disabled={busy}
                onChange={(e) => {
                  const id = e.target.value
                  void act(async () => setDoc(await request<Review>('/api/reviews/' + id)))
                }}
              >
                <option value="" disabled>
                  Open a snapshot
                </option>
                {index.items.map((i) => (
                  <option key={i.id} value={i.id}>
                    {stamp(i.decision)} · {i.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {index.items.length > 0 && index.items[0].id !== doc?.id && (
          <div>
            <button
              disabled={busy}
              className="btn"
              onClick={() =>
                act(async () => setDoc(await request<Review>('/api/reviews/' + index.items[0].id)))
              }
            >
              Open latest review
            </button>
          </div>
        )}
        {index.rule && (
          <div className="wx-row">
            {index.active} active · {index.unknown} unknown episodes · Running watch ·{' '}
            {index.rule.area || 'All areas'} · gust {index.rule.operator} {index.rule.threshold} m/s
            <button
              className="btn"
              disabled={busy}
              onClick={() =>
                act(async () => {
                  setIndex(await request<Index>('/api/watch/disable', post({})))
                  setThreshold('')
                })
              }
            >
              Disable watch
            </button>
          </div>
        )}
        <details className="new-plan" key={doc?.id || 'initial'} open={!doc}>
          <summary>New review</summary>
          <div className="wx-row" role="group" aria-label="Elapsed forecast hours">
            {['All 72 h', '0–24 h', '24–48 h', '48–72 h', 'Custom'].map((v, i) => (
              <button
                key={v}
                className={'btn ' + (choice === i ? 'primary' : '')}
                aria-pressed={choice === i}
                onClick={() => setChoice(i)}
              >
                {v}
              </button>
            ))}
          </div>
          {choice === 4 && (
            <div className="wx-row">
              <label>
                Start after (h)
                <input type="number" value={offset} onChange={(e) => setOffset(e.target.value)} />
              </label>
              <label>
                Duration (h)
                <input type="number" value={hours} onChange={(e) => setHours(e.target.value)} />
              </label>
              <label className="wx-row">
                <input
                  type="checkbox"
                  checked={align}
                  onChange={(e) => setAlign(e.target.checked)}
                />
                Start at next whole UTC hour
              </label>
            </div>
          )}
          <div className="wx-row">
            <label>
              Time zone
              <input value={zone} list="time-zones" onChange={(e) => setZone(e.target.value)} />
              <datalist id="time-zones">
                {[
                  'UTC',
                  'America/New_York',
                  'America/Chicago',
                  'America/Denver',
                  'America/Los_Angeles',
                  'America/Anchorage',
                  'Pacific/Honolulu',
                ].map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </datalist>
            </label>
            <label>
              Capacity
              <input
                type="number"
                min={1}
                max={1000}
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
              />
            </label>
            <label>
              Service area
              <input
                placeholder="All areas"
                value={area}
                onChange={(e) => setArea(e.target.value)}
              />
            </label>
          </div>
          <details>
            <summary>Compare with a utility list</summary>
            <p>
              Freeze both lists before visits. Use the first conclusive visit per line within the
              follow-up window.
            </p>
            <label>
              Utility IDs in order (one per line)
              <textarea rows={3} value={utility} onChange={(e) => setUtility(e.target.value)} />
            </label>
            <label>
              Follow-up hours
              <input
                type="number"
                min="1"
                value={followup}
                onChange={(e) => setFollowup(e.target.value)}
              />
            </label>
          </details>
          <details>
            <summary>Planner override and local watch</summary>
            <div className="wx-row">
              <label>
                Include line ID
                <input value={override} onChange={(e) => setOverride(e.target.value)} />
              </label>
              <label>
                Reason
                <input value={reason} onChange={(e) => setReason(e.target.value)} />
              </label>
            </div>
            {status.age != null && (
              <>
                <div className="wx-row">
                  <label>
                    Peak gust
                    <select value={operator} onChange={(e) => setOperator(e.target.value)}>
                      <option>&gt;=</option>
                      <option>&gt;</option>
                    </select>
                  </label>
                  <label>
                    Watch threshold (m/s)
                    <input
                      type="number"
                      placeholder="Off"
                      value={threshold}
                      onChange={(e) => setThreshold(e.target.value)}
                    />
                  </label>
                </div>
                <p>
                  Saving with a threshold replaces the running watch for future refreshes. A blank
                  threshold leaves it unchanged.
                </p>
              </>
            )}
          </details>
          <div>
            <button disabled={busy} className="btn primary" onClick={save}>
              Save review{status.age != null && threshold !== '' ? ' and watch' : ''}
            </button>
          </div>
        </details>
        {error && (
          <p role="alert" className="wf-error">
            {error}
          </p>
        )}
      </section>
      {doc && <Frozen key={doc.id} doc={doc} />}
      {doc && <Findings key={'visits' + doc.id} doc={doc} />}
    </>
  )
}
