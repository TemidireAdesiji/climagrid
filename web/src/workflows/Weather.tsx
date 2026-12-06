import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Check, Download, Info, Layers3, LoaderCircle } from 'lucide-react'
import { fetchPublicWeather } from '../api'
import type { Asset, Workspace } from '../types'
import { Dialog } from './shared'

export function WeatherLookup({
  asset,
  onUpdate,
}: {
  asset: Asset
  onUpdate: (v: Workspace) => void
}) {
  const fallback = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10)
  const [end, setEnd] = useState(fallback),
    [working, setWorking] = useState(false),
    [message, setMessage] = useState(''),
    [error, setError] = useState('')
  const fetchWeek = async (e: FormEvent) => {
    e.preventDefault()
    setWorking(true)
    setMessage('')
    setError('')
    try {
      onUpdate(await fetchPublicWeather(asset.asset_id, end))
      setMessage('Available measurements have been added to the asset’s weather history.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setWorking(false)
    }
  }
  return (
    <section className="wf-detail-section">
      <h3>NASA POWER history</h3>
      <p>
        Request seven days of hourly reanalysis for this site. NASA receives its coordinates and
        dates. The asset ID and inspection notes stay in your workspace.
      </p>
      <form onSubmit={fetchWeek} className="wf-lookup">
        <label>
          Last day of requested week
          <input
            type="date"
            required
            min="2001-01-07"
            max={new Date(Date.now() - 86400000).toISOString().slice(0, 10)}
            value={end}
            onChange={(e) => setEnd(e.target.value)}
          />
        </label>
        <button className="wf-btn wf-primary" disabled={working}>
          {working ? <LoaderCircle className="wf-spin" size={15} /> : <Download size={15} />}
          {working ? 'Requesting weather…' : 'Load public weather'}
        </button>
      </form>
      {error && (
        <p className="wf-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="wf-success-note" role="status">
          {message}
        </p>
      )}
      <small className="wf-hint">
        Reanalysis represents a model grid cell. Nearby sites can share values, and recent days may
        be unavailable. Local CSV measurements take precedence.
      </small>
    </section>
  )
}

export function PublicWeatherDialog({
  data,
  onClose,
  onUpdate,
}: {
  data: Workspace
  onClose: () => void
  onUpdate: (v: Workspace) => void
}) {
  const [area, setArea] = useState(''),
    [end, setEnd] = useState(new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10))
  const [working, setWorking] = useState(false),
    [finished, setFinished] = useState(false)
  const [processed, setProcessed] = useState(0),
    [failed, setFailed] = useState<{ asset: string; message: string }[]>([])
  const [stopping, setStopping] = useState(false)
  const stop = useRef(false)
  const available = [...new Set(data.assets.map((a) => a.area).filter(Boolean))].sort()
  const sites = data.assets.filter((a) => !area || a.area === area)
  const [total, setTotal] = useState(0)
  useEffect(
    () => () => {
      stop.current = true
    },
    [],
  )
  async function run(e: FormEvent) {
    e.preventDefault()
    setWorking(true)
    setTotal(sites.length)
    setProcessed(0)
    setFailed([])
    setFinished(false)
    stop.current = false
    setStopping(false)
    for (const asset of sites) {
      if (stop.current) break
      try {
        const result = await fetchPublicWeather(asset.asset_id, end)
        onUpdate(result)
      } catch (err) {
        setFailed((prev) => [...prev, { asset: asset.asset_id, message: (err as Error).message }])
        // Stop on upstream failure. An unavailable provider should never
        // trigger hundreds of retries against the other sites in the register.
        setProcessed((n) => n + 1)
        break
      }
      setProcessed((n) => n + 1)
    }
    setWorking(false)
    setFinished(true)
  }
  return (
    <Dialog title="Load public weather" onClose={onClose} busy={working}>
      <div className="wf-modal-body">
        <div className="wf-spec provider-card">
          <span className="workspace-icon">
            <Layers3 size={19} />
          </span>
          <div>
            <strong>NASA POWER</strong>
            <span>Hourly reanalysis · No API key required</span>
          </div>
        </div>
        {!working && !finished && (
          <form className="wf-inspection-form" onSubmit={run}>
            <p className="wf-intro">
              Load a week of temperature, wind, sunlight and precipitation. Only the selected sites’
              coordinates and date range are sent to NASA.
            </p>
            <label>
              Service area
              <select value={area} onChange={(e) => setArea(e.target.value)}>
                <option value="">All service areas</option>
                {available.map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
            </label>
            <label>
              Last day of requested week
              <input
                type="date"
                required
                min="2001-01-07"
                max={new Date(Date.now() - 86400000).toISOString().slice(0, 10)}
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />
            </label>
            <div className="wf-notice">
              <Info size={16} />
              <span>
                {sites.length} {sites.length === 1 ? 'asset' : 'assets'} · Up to{' '}
                {(sites.length * 168).toLocaleString()} hourly records. Local measurements take
                precedence. A more recent observation day starts a new outlook.
              </span>
            </div>
            <button className="wf-btn wf-primary" disabled={!sites.length}>
              <Download size={15} />
              Load weather for {sites.length} {sites.length === 1 ? 'asset' : 'assets'}
            </button>
          </form>
        )}
        {(working || finished) && (
          <div className="weather-progress">
            <h3>
              {working
                ? 'Loading weather records'
                : failed.length
                  ? 'Weather refresh interrupted'
                  : processed < total
                    ? 'Weather refresh stopped'
                    : 'Weather refresh complete'}
            </h3>
            <progress aria-label="Weather refresh progress" value={processed} max={total} />
            <p role="status">
              {processed - failed.length} of {total} sites updated. Completed sites are saved in
              your workspace.
            </p>
            {failed.map((f) => (
              <p className="wf-error" role="alert" key={f.asset}>
                {f.asset} · {f.message}
              </p>
            ))}
            {working ? (
              <button
                className="wf-btn wf-secondary"
                disabled={stopping}
                onClick={() => {
                  stop.current = true
                  setStopping(true)
                }}
              >
                {stopping ? 'Finishing current site…' : 'Stop after current site'}
              </button>
            ) : (
              <button className="wf-btn wf-primary" onClick={onClose}>
                Done <Check size={15} />
              </button>
            )}
          </div>
        )}
      </div>
    </Dialog>
  )
}
