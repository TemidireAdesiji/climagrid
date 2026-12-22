import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Check, ClipboardList, LoaderCircle, MapPin, Zap } from 'lucide-react'
import { updateInspection } from '../api'
import { recentHistory, StressChart } from '../Charts'
import { dateLabel } from '../format'
import type { Asset, Status, Workspace } from '../types'
import { BandPill, Dialog, statusNames, displayType } from './shared'
import { WeatherLookup } from './Weather'

const measurements: Record<string, [string, string]> = {
  temperature_c: ['Air temperature', '°C'],
  wind_m_s: ['Wind speed', 'm/s'],
  solar_w_m2: ['Solar irradiance', 'W/m²'],
  precip_mm_h: ['Precipitation', 'mm/h'],
  soil_moisture_pct: ['Soil moisture', '%'],
}

export function AssetDetail({
  asset,
  outlookDate,
  data,
  onClose,
  onUpdate,
}: {
  asset: Asset
  outlookDate?: string
  data: Workspace
  onClose: () => void
  onUpdate: (v: Workspace) => void
}) {
  const [tab, setTab] = useState<'evidence' | 'inspection' | 'weather'>('evidence')
  const [status, setStatus] = useState(asset.status),
    [note, setNote] = useState(asset.note),
    [planned, setPlanned] = useState(asset.planned_date ?? '')
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [saved, setSaved] = useState('')
  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSaved('')
    try {
      onUpdate(
        await updateInspection(
          asset,
          data.mode,
          status,
          note.trim(),
          status === 'scheduled' ? planned : null,
        ),
      )
      setSaved('Inspection record saved.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const point = asset.forecast.find((p) => p.date === outlookDate)
  const isDemo = data.mode === 'demo'
  return (
    <Dialog title="Asset record" onClose={onClose} drawer busy={busy}>
      <div className="wf-detail-identity">
        <span className="wf-equip-icon">
          <Zap size={22} />
        </span>
        <div>
          <small>
            {displayType(asset.asset_type)} · {asset.asset_id}
          </small>
          <h3>{asset.name}</h3>
          <p>
            <MapPin size={13} />
            {asset.area || 'Location'} <span>·</span> {asset.lat.toFixed(4)}, {asset.lon.toFixed(4)}
          </p>
        </div>
      </div>
      <div className="wf-detail-tabs" role="group" aria-label="Asset record view">
        <button aria-pressed={tab === 'evidence'} onClick={() => setTab('evidence')}>
          Exposure evidence
        </button>
        <button aria-pressed={tab === 'inspection'} onClick={() => setTab('inspection')}>
          Inspection record
        </button>
        {!isDemo && !data.public_demo && (
          <button aria-pressed={tab === 'weather'} onClick={() => setTab('weather')}>
            Public weather
          </button>
        )}
      </div>
      {tab === 'evidence' && (
        <div className="wf-drawer-body">
          {outlookDate && (
            <section aria-label="Selected outlook" className="outlook-evidence">
              <h3>Outlook · {dateLabel(outlookDate)}</h3>
              <p>{data.forecast_method}</p>
              <div className="wf-score-block">
                <div>
                  <span className="eyelabel">Forecast score</span>
                  {point?.score == null ? (
                    <p>Score unavailable</p>
                  ) : (
                    <div className="wf-score-number">
                      {point.score} <small>/ 100</small>
                    </div>
                  )}
                </div>
                <div>
                  <span className="eyelabel">Forecast driver</span>
                  <strong>{point?.driver || 'Driver unavailable'}</strong>
                </div>
              </div>
            </section>
          )}
          <section aria-label="Latest observation">
            <h3>
              Latest observation ·{' '}
              {asset.observed_at ? dateLabel(asset.observed_at) : 'Unavailable'}
            </h3>
            <div className="wf-score-block">
              <div>
                <span className="eyelabel">Daily stress score</span>
                <div className="wf-score-number">
                  {asset.score ?? '—'}
                  <small>/ 100</small>
                </div>
                <BandPill band={asset.band} />
              </div>
              <div>
                <span className="eyelabel">Leading exposure</span>
                <strong>{asset.driver}</strong>
                <small>{asset.standard || 'Awaiting inputs'}</small>
              </div>
            </div>
            <div className="wf-action-note">
              <ClipboardList size={18} />
              <div>
                <strong>Recommended review</strong>
                <p>{asset.action}</p>
              </div>
            </div>
            <section className="wf-detail-section">
              <h3>Measurement evidence</h3>
              <p>
                {asset.sample_hours} of 24 UTC hours sampled · {asset.indicator_count} available{' '}
                {asset.indicator_count === 1 ? 'indicator' : 'indicators'}
              </p>
              {asset.driver_hours > 0 && asset.driver_hours < 24 && (
                <p className="evidence-warning">
                  Partial coverage · {asset.driver} uses {asset.driver_hours} of 24 hours. The daily
                  peak may be higher.
                </p>
              )}
              <details className="coverage-detail">
                <summary>Indicator coverage</summary>
                {asset.coverage.map((item) => (
                  <div key={item.label}>
                    <span>
                      {item.label}
                      <small>
                        {item.value === null ? 'Insufficient inputs' : item.value + ' ' + item.unit}
                      </small>
                    </span>
                    <span>{item.hours} / 24 h</span>
                  </div>
                ))}
                <p className="wf-hint">
                  Counts include hours with all inputs for each indicator. Heat exposure requires a
                  full day.{' '}
                  {asset.driver_source && 'Leading indicator inputs · ' + asset.driver_source}
                </p>
              </details>
              {asset.peak_at && (
                <details className="coverage-detail">
                  <summary>Peak inputs · {asset.peak_at.slice(11, 16)} UTC</summary>
                  {asset.peak_inputs.map(({ field, source, value }) => {
                    const [label, unit] = measurements[field] ?? [field, '']
                    return (
                      <div key={field}>
                        <span>
                          {label}
                          <small>
                            {isDemo ? 'Synthetic weather' : source || 'Source unavailable'}
                          </small>
                        </span>
                        <span>
                          {value} {unit}
                        </span>
                      </div>
                    )
                  })}
                  <p className="wf-hint">
                    First hour at the maximum for {asset.driver.toLowerCase()} on{' '}
                    {dateLabel(asset.peak_at)}. Other daily peaks may occur at a different hour.
                  </p>
                </details>
              )}
              {asset.metrics.length > 0 && (
                <dl className="wf-metrics">
                  {asset.metrics.map((m) => (
                    <div key={m.label}>
                      <dt>{m.label}</dt>
                      <dd>
                        {m.value} <small>{m.unit}</small>
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
              {asset.asset_type === 'transformer' &&
                asset.metrics.some((m) => m.label === 'Modeled thermal aging factor') && (
                  <p className="wf-hint">
                    IEEE C57.91 Arrhenius factor using ambient temperature plus an assumed 25 °C
                    hotspot rise. This separate indicator uses a 110 °C reference and does not
                    measure the actual winding temperature.
                  </p>
                )}
              {asset.fleet_percentile != null && (
                <details className="wf-peer">
                  <summary>
                    Fleet-relative priority · {Math.round(asset.fleet_percentile * 100)} / 100
                  </summary>
                  <p>
                    The original ClimaGrid report engine ranks each available indicator against
                    other assets with that measurement. The highest of these percentiles gives a
                    separate, fleet-relative comparison.
                  </p>
                </details>
              )}
              <p className="wf-hint">
                {isDemo
                  ? 'Synthetic hourly weather'
                  : asset.source || 'No current-day weather source'}{' '}
              </p>
            </section>
          </section>
          {asset.history.some((p) => p.score !== null) && (
            <section className="wf-detail-section">
              <h3>Recent exposure and outlook</h3>
              <p>{data.forecast_method} · Daily score</p>
              <StressChart
                synthetic={isDemo}
                history={recentHistory(asset.history, 7)}
                forecast={asset.forecast}
                label={asset.name + ' exposure'}
              />
            </section>
          )}
          {(asset.manufacturer || asset.install_year || asset.voltage_kv != null) && (
            <section className="wf-detail-section">
              <h3>Equipment information</h3>
              <dl className="wf-metrics">
                {asset.manufacturer && (
                  <div>
                    <dt>Manufacturer</dt>
                    <dd>{asset.manufacturer}</dd>
                  </div>
                )}
                {asset.install_year && (
                  <div>
                    <dt>Installed</dt>
                    <dd>{asset.install_year}</dd>
                  </div>
                )}
                {asset.voltage_kv != null && (
                  <div>
                    <dt>Rated voltage</dt>
                    <dd>{asset.voltage_kv} kV</dd>
                  </div>
                )}
              </dl>
            </section>
          )}
          <button className="wf-btn wf-primary" onClick={() => setTab('inspection')}>
            <ClipboardList size={16} />
            Manage inspection
            <ArrowRight size={14} />
          </button>
        </div>
      )}
      {tab === 'inspection' && (
        <div className="wf-drawer-body">
          <form onSubmit={save} className="wf-inspection-form" onChange={() => setSaved('')}>
            <label>
              Inspection status
              <select value={status} onChange={(e) => setStatus(e.target.value as Status)}>
                {Object.entries(statusNames).map(([v, label]) => (
                  <option value={v} key={v}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {status === 'scheduled' && (
              <label>
                Planned date
                <input
                  required
                  type="date"
                  value={planned}
                  onChange={(e) => setPlanned(e.target.value)}
                />
              </label>
            )}
            <label>
              Field notes
              {data.public_demo && (
                <span className="wf-hint" id="public-notes-guidance">
                  Use synthetic details only. Exclude confidential utility information.
                </span>
              )}
              <textarea
                aria-describedby={data.public_demo ? 'public-notes-guidance' : undefined}
                rows={4}
                maxLength={4000}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Record the inspection decision, observations, or follow-up."
              />
            </label>
            <button className="wf-btn wf-primary" disabled={busy}>
              {busy ? <LoaderCircle size={15} className="wf-spin" /> : <Check size={15} />}Save
              inspection
            </button>
            {saved && (
              <p className="wf-success-note" role="status">
                {saved}
              </p>
            )}
            {error && (
              <p className="wf-error" role="alert">
                {error}
              </p>
            )}
          </form>
          <section className="wf-detail-section">
            {data.storage_mode === 'workstation' && !isDemo && (
              <p className="wf-hint">
                Completion leaves findings unverified.{' '}
                <a className="btn" href="#review">
                  Record a visit in a saved review
                </a>
              </p>
            )}
            <h3>Recent activity</h3>
            {asset.events.length ? (
              <ol className="wf-timeline">
                {asset.events.map((e) => (
                  <li key={e.updated_at}>
                    <span className="wf-timeline-dot" />
                    <div>
                      <strong>{statusNames[e.status]}</strong>
                      <small>
                        {dateLabel(e.updated_at)} ·{' '}
                        {new Date(e.updated_at).toISOString().slice(11, 16)} UTC
                      </small>
                      {e.planned_date && <p>Planned for {dateLabel(e.planned_date)}</p>}
                      {e.note && <p>{e.note}</p>}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p>This asset has no recorded inspection updates.</p>
            )}
          </section>
        </div>
      )}
      {tab === 'weather' && (
        <div className="wf-drawer-body">
          <WeatherLookup asset={asset} onUpdate={onUpdate} />
        </div>
      )}
    </Dialog>
  )
}
