import { useState } from 'react'
import {
  ArrowRight,
  CalendarDays,
  ChevronRight,
  CircleHelp,
  Info,
  Layers3,
  TrendingUp,
  Upload,
} from 'lucide-react'
import type { ImportKind, Workspace } from './types'
import { dateLabel } from './format'
import { ChartKey, recentHistory, StressChart } from './Charts'
import { EmptyPanel, PageHeading } from './ui'

interface ForecastProps {
  data: Workspace
  onImport: (kind: ImportKind) => void
  onAsset: (id: string, date: string) => void
}

export function ForecastPage({ data, onImport, onAsset }: ForecastProps) {
  const [id, setId] = useState(''),
    [horizon, setHorizon] = useState(7),
    [day, setDay] = useState('')
  const focused = data.assets.find((a) => a.asset_id === id)
  const series = focused ?? data
  const history = recentHistory(series.history, 7)
  const cutoff = Date.parse((data.as_of ?? '').slice(0, 10)) + horizon * 86400000
  const forecast = series.forecast.filter((p) => Date.parse(p.date) <= cutoff)
  const selected = day ? forecast.find((p) => p.date === day) : forecast[0]
  const projected = selected
    ? data.assets
        .flatMap((asset) => {
          const point = asset.forecast.find((p) => p.date === selected.date)
          const score = point?.score
          return score == null || (focused && focused.asset_id !== asset.asset_id)
            ? []
            : [{ asset, score, driver: point?.driver }]
        })
        .sort((a, b) => b.score - a.score || a.asset.asset_id.localeCompare(b.asset.asset_id))
    : []
  const synthetic = data.mode === 'demo',
    baseline = data.forecast_method === 'Persistence baseline'
  const source = synthetic
    ? 'Synthetic weather scenario'
    : baseline
      ? 'Persistence baseline'
      : data.forecast_method
  const peak = forecast.reduce<number | null>(
    (max, p) => (p.score === null ? max : Math.max(max ?? -Infinity, p.score)),
    null,
  )
  const peakPoint = forecast.find((p) => p.score === peak)
  return (
    <>
      <PageHeading title="Stress forecast">
        {data.mode === 'utility' && data.storage_mode === 'workstation' && (
          <a href="#review" className="btn">
            NWS gust review
          </a>
        )}
        {data.mode === 'utility' && data.as_of && (
          <button className="btn" onClick={() => onImport('forecast')}>
            <Upload size={15} />
            Import forecast
          </button>
        )}
      </PageHeading>
      <section className="panel forecast-panel">
        <div className="forecast-toolbar">
          <div className="map-loc">
            <TrendingUp size={18} />
            <strong>Exposure outlook</strong>
          </div>
          <div className="map-filters">
            <label className="select-label">
              <Layers3 size={14} />
              <select
                aria-label="Forecast asset"
                value={id}
                onChange={(e) => {
                  setId(e.target.value)
                  setDay('')
                }}
              >
                <option value="">Fleet mean</option>
                {data.assets.map((a) => (
                  <option value={a.asset_id} key={a.asset_id}>
                    {a.name} · {a.asset_id}
                  </option>
                ))}
              </select>
            </label>
            <div className="segmented" role="group" aria-label="Forecast horizon">
              {[3, 7].map((d) => (
                <button
                  key={d}
                  aria-pressed={horizon === d}
                  onClick={() => {
                    setHorizon(d)
                    setDay('')
                  }}
                >
                  {d} days
                </button>
              ))}
            </div>
          </div>
        </div>
        {forecast.some((p) => p.score !== null) ? (
          <>
            <div className="forecast-heading">
              <div>
                <span className="eyelabel">Peak {focused ? 'asset stress' : 'fleet mean'}</span>
                <div className="forecast-peak">
                  {peak}
                  <small>/ 100</small>
                </div>
                <span className="quiet">
                  {dateLabel(peakPoint?.date, { weekday: 'long', month: 'short', day: 'numeric' })}
                </span>
              </div>
              <div className="forecast-source">
                <span className="subtle-chip">
                  <CalendarDays size={13} />
                  {source}
                </span>
                <ChartKey synthetic={synthetic} future="Forecast" />
              </div>
            </div>
            <div className="large-chart-wrap">
              <StressChart
                synthetic={synthetic}
                large
                history={history}
                forecast={forecast}
                label={focused ? focused.name + ' score' : 'Forecast fleet mean'}
              />
            </div>
          </>
        ) : (
          <EmptyPanel
            title="Forecast unavailable"
            action={
              data.mode === 'utility' ? (
                <button
                  className="btn"
                  onClick={() => onImport(data.assets.length ? 'weather' : 'assets')}
                >
                  Import {data.assets.length ? 'weather' : 'assets'}
                  <ArrowRight size={14} />
                </button>
              ) : undefined
            }
          >
            This selection needs a scored observation day or forecast weather inputs. Choose another
            asset to compare coverage.
          </EmptyPanel>
        )}
      </section>
      {forecast.length > 0 && (
        <section className="panel daily-panel">
          <div className="panel-head">
            <div>
              <h2>Daily inspection outlook</h2>
            </div>
          </div>
          <div className="day-strip" role="group" aria-label="Outlook date">
            {forecast.map((p) => (
              <button
                key={p.date}
                onClick={() => setDay(p.date)}
                aria-pressed={p.date === selected?.date}
              >
                <span>{dateLabel(p.date, { weekday: 'short' })}</span>
                <strong>{dateLabel(p.date, { month: 'short', day: 'numeric' })}</strong>
                <small>
                  {p.score ?? '—'} <span>score</span>
                </small>
              </button>
            ))}
          </div>
          {!selected ? (
            <p role="status">Date unavailable. Choose another day.</p>
          ) : (
            <>
              <div className="daily-heading">
                <h3>
                  {dateLabel(selected.date, { weekday: 'long', month: 'long', day: 'numeric' })}
                </h3>
                <span>
                  {projected.filter((a) => a.score >= 70).length} high exposure · {projected.length}{' '}
                  scored
                </span>
              </div>
              <div className="forecast-rows">
                {projected.slice(0, 5).map(({ asset, score, driver }) => (
                  <button
                    key={asset.asset_id}
                    onClick={() => onAsset(asset.asset_id, selected.date)}
                  >
                    <span>
                      <strong>{asset.name}</strong>
                      <small>
                        {asset.asset_id} · {driver || 'Driver unavailable'}
                      </small>
                    </span>
                    <span
                      className={
                        'score-chip ' + (score >= 70 ? 'high' : score >= 40 ? 'elevated' : 'low')
                      }
                    >
                      {score}
                    </span>
                    <ChevronRight size={15} />
                  </button>
                ))}
              </div>
            </>
          )}
        </section>
      )}
      <div className="method-note">
        <Info size={18} />
        <div>
          <details>
            <summary>How the outlook works</summary>
            <p>
              {synthetic
                ? 'The engine applies the same screening rules to seven days of synthetic hourly weather after the demo’s observation period.'
                : baseline
                  ? 'The baseline carries each scored asset’s latest daily value through the next seven days. Import a forecast weather CSV to evaluate changing conditions.'
                  : data.forecast.length
                    ? 'Scores use the forecast hours supplied for each asset. Missing indicators and sites are excluded from each daily fleet mean.'
                    : 'An equipment register and hourly observations establish the starting point for an outlook.'}{' '}
              Values describe environmental exposure. Use equipment condition and loading when
              planning fieldwork.
            </p>
          </details>
        </div>
        <a href="#methodology" aria-label="Open forecast methodology">
          <CircleHelp size={17} />
        </a>
      </div>
    </>
  )
}
