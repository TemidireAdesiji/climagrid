import { useMemo, useState } from 'react'
import {
  Activity,
  ArrowRight,
  ChartNoAxesCombined,
  ChevronRight,
  CircuitBoard,
  ClipboardCheck,
  Expand,
  FileText,
  Layers3,
  ListFilter,
  MapPin,
  MapPinned,
  Radar,
  ShieldAlert,
  SlidersHorizontal,
  UtilityPole,
  Warehouse,
  Zap,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { Asset, Band, Workspace, ImportKind } from './types'
import { bandNames, byPriority, isReview } from './format'
import { EmptyPanel, PageHeading, ImportButton, CardLink } from './ui'
import { MapView } from './MapView'
import { ChartKey, recentHistory, StressChart } from './Charts'

const allBands: Band[] = ['high', 'elevated', 'low', 'unknown']
type ViewProps = {
  onWeather: () => void
  data: Workspace
  onAsset: (id: string) => void
  onImport: (kind: ImportKind) => void
}

function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return null
  const min = Math.min(...values),
    range = Math.max(1, Math.max(...values) - min)
  const path = values
    .map(
      (v, i) =>
        (i === 0 ? 'M' : 'L') +
        ((i / (values.length - 1)) * 77 + 2).toFixed(1) +
        ',' +
        (24 - ((v - min) / range) * 17).toFixed(1),
    )
    .join(' ')
  return (
    <svg aria-hidden="true" viewBox="0 0 82 30" className="kpi-spark">
      <path d={path + ' L79,30 L2,30 Z'} fill="currentColor" opacity=".08" />
      <path
        d={path}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  )
}
function Kpi({
  title,
  value,
  note,
  icon: Icon,
  theme,
  children,
  href,
}: {
  title: string
  value: string
  note: string
  icon: LucideIcon
  theme: string
  children?: React.ReactNode
  href: string
}) {
  return (
    <a href={href} className={'kpi kpi-' + theme}>
      <div className="kpi-label">
        <span className="kpi-icon">
          <Icon size={16} strokeWidth={1.9} />
        </span>
        {title}
      </div>
      <div className="kpi-value">
        <strong>{value}</strong>
        {children}
      </div>
      <div className="kpi-note">{note}</div>
    </a>
  )
}
export function assetIcon(asset: Asset): LucideIcon {
  if (asset.asset_type.includes('line')) return UtilityPole
  if (asset.asset_type === 'substation') return Warehouse
  if (asset.asset_type === 'transformer') return Zap
  return CircuitBoard
}
function AssetPriority({ asset, onAsset }: { asset: Asset; onAsset: (id: string) => void }) {
  const Icon = assetIcon(asset)
  return (
    <button className="priority-row" onClick={() => onAsset(asset.asset_id)}>
      <span className="asset-symbol">
        <Icon size={17} strokeWidth={1.65} />
      </span>
      <span className="priority-text">
        <strong>{asset.name}</strong>
        <small>
          {asset.driver} <span>·</span> {asset.area || asset.asset_id}
        </small>
      </span>
      <span className={'score-chip ' + asset.band}>{asset.score ?? '—'}</span>
      <ChevronRight size={12} className="priority-chevron" />
    </button>
  )
}
function MapLegend({ unknown = false }: { unknown?: boolean }) {
  return (
    <div className="map-legend">
      <span>Exposure</span>
      <i className="dot low" />
      Low
      <i className="dot elevated" />
      Elevated
      <i className="dot high" />
      High
      {unknown && (
        <>
          <i className="dot unknown" />
          Unscored
        </>
      )}
    </div>
  )
}
function Distribution({ assets }: { assets: Asset[] }) {
  const counts = allBands.map((b) => assets.filter((a) => a.band === b).length)
  const fractions = counts.map((n) => (n / Math.max(1, assets.length)) * 100)
  let offset = 0
  return (
    <section className="panel distribution-panel">
      <div className="panel-head">
        <div>
          <h2>Exposure distribution</h2>
          <p>Assets by current screening level</p>
        </div>
      </div>
      <div className="distribution">
        <div className="donut">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            <circle cx="60" cy="60" r="48" fill="none" stroke="#f0f1f4" strokeWidth="11" />
            {fractions.map((n, i) => {
              const start = offset
              offset += n
              return n > 0 ? (
                <circle
                  key={allBands[i]}
                  className={'stroke-' + allBands[i]}
                  cx="60"
                  cy="60"
                  r="48"
                  pathLength="100"
                  fill="none"
                  strokeWidth="11"
                  strokeDasharray={
                    Math.max(0.1, n - (fractions.filter((x) => x > 0).length > 1 ? 1.1 : 0)) +
                    ' 100'
                  }
                  strokeDashoffset={-start}
                  transform="rotate(-90 60 60)"
                />
              ) : null
            })}
          </svg>
          <div>
            <strong>{assets.length}</strong>
            <span>assets</span>
          </div>
        </div>
        <div className="distribution-key">
          {allBands.map(
            (band, i) =>
              (band !== 'unknown' || counts[i] > 0) && (
                <div key={band}>
                  <span>
                    <i className={'dot ' + band} />
                    {bandNames[band]}
                  </span>
                  <b>{counts[i]}</b>
                  <small>{Math.round(fractions[i])}%</small>
                </div>
              ),
          )}
        </div>
      </div>
    </section>
  )
}
export function Overview({ data, onAsset, onImport, onWeather }: ViewProps) {
  const assets = data.assets,
    review = assets.filter(isReview).sort(byPriority)
  const high = assets.filter((a) => a.band === 'high').length
  const scored = assets.filter((a) => a.score !== null).length
  const areas = new Set(assets.map((a) => a.area).filter(Boolean)).size
  const mean = data.history.at(-1)?.score
  const sevenHistory = recentHistory(data.history, 7)
  return (
    <>
      <div className="coop-context">
        <span />
        {data.name}
        {data.mode === 'demo' && !data.public_demo && <small>Synthetic dataset</small>}
      </div>
      <PageHeading title="System overview">
        <ImportButton onClick={() => onImport('assets')} />
        {data.mode === 'utility' && data.storage_mode === 'workstation' && (
          <a href="#review" className="btn">
            72-hour review
          </a>
        )}
        <a className="btn primary" href="#reports">
          <FileText size={15} />
          Generate report
        </a>
      </PageHeading>
      <div className="kpi-grid">
        <Kpi
          title="Registered assets"
          value={String(assets.length)}
          note={
            areas
              ? areas + ' service area' + (areas === 1 ? '' : 's')
              : 'Equipment in this workspace'
          }
          icon={Layers3}
          theme="purple"
          href="#assets"
        >
          <span className="kpi-unit">assets</span>
        </Kpi>
        <Kpi
          title="High exposure"
          value={scored ? String(high) : '—'}
          note={scored ? 'Score of 70 or above' : 'Awaiting observations'}
          icon={ShieldAlert}
          theme="coral"
          href="#map?band=high"
        >
          <Sparkline values={data.history.slice(-14).map((p) => p.high_count)} />
        </Kpi>
        <Kpi
          title="Inspection queue"
          value={String(review.length)}
          note="Open items for review"
          icon={ClipboardCheck}
          theme="amber"
          href="#inspections"
        >
          <span className="kpi-unit">open</span>
        </Kpi>
        <Kpi
          title="Fleet mean stress"
          value={mean == null ? '—' : mean.toFixed(1)}
          note={scored + ' of ' + assets.length + ' assets scored'}
          icon={Activity}
          theme="mint"
          href="#forecast"
        >
          <Sparkline
            values={data.history.slice(-14).flatMap((p) => (p.score == null ? [] : [p.score]))}
          />
        </Kpi>
      </div>
      {(!assets.length || !scored) && (
        <div className="setup-callout">
          <span className="setup-icon">
            <Radar size={20} />
          </span>
          <div>
            <strong>
              {assets.length ? 'Add environmental observations' : 'Start your utility workspace'}
            </strong>
            <p>
              {assets.length
                ? 'Import hourly weather or request NASA POWER history for your service area.'
                : 'Import an equipment CSV to place assets on the map and build your inspection list.'}
            </p>
          </div>
          <button
            className="btn"
            onClick={() => (assets.length ? onWeather() : onImport('assets'))}
          >
            {assets.length ? 'Load public weather' : 'Import assets'}
            <ArrowRight size={14} />
          </button>
        </div>
      )}
      <div className="overview-grid">
        <section className="panel territory-card">
          <div className="territory-stage">
            <div className="territory-title">
              <div>
                <span className="map-region">
                  <MapPin size={12} />
                  {data.area}
                </span>
                <h2>Territory map</h2>
              </div>
              <a
                className="map-expand"
                href="#map"
                aria-label="Expand territory map"
                title="Open territory map"
              >
                <Expand size={16} />
              </a>
            </div>
            <MapView
              basemapInfo={data.basemap}
              assets={assets}
              onAsset={onAsset}
              demo={data.mode === 'demo'}
            />
          </div>
          <footer className="map-footer">
            <MapLegend unknown={scored < assets.length} />
            <CardLink page="map">Open map</CardLink>
          </footer>
        </section>
        <section className="panel priorities-panel">
          <div className="panel-head">
            <div>
              <h2>Inspection priorities</h2>
              <p>Ranked by daily exposure</p>
            </div>
            <span className="count-badge">{review.length} open</span>
          </div>
          <div className="priorities-list">
            {review.slice(0, 4).map((asset) => (
              <AssetPriority key={asset.asset_id} asset={asset} onAsset={onAsset} />
            ))}
            {!review.length && (
              <EmptyPanel icon={ClipboardCheck} title="Queue clear">
                {scored
                  ? 'No open assets meet the review threshold.'
                  : 'Add observations to identify review candidates.'}
              </EmptyPanel>
            )}
          </div>
          <footer className="panel-foot">
            <CardLink page="inspections">View inspection queue</CardLink>
          </footer>
        </section>
        <section className="panel outlook-panel">
          <div className="panel-head">
            <div>
              <h2>Stress outlook</h2>
              <p>
                Daily fleet mean <span>·</span> 0–100 scale
              </p>
            </div>
            <span className="subtle-chip">
              {data.forecast.length ? data.forecast.length + ' forecast days' : 'Awaiting data'}
            </span>
          </div>
          <div className="overview-chart">
            <StressChart
              synthetic={data.mode === 'demo'}
              history={sevenHistory}
              forecast={data.forecast}
            />
          </div>
          <footer className="chart-footer">
            <ChartKey synthetic={data.mode === 'demo'} />
            <CardLink page="forecast">Explore forecast</CardLink>
          </footer>
        </section>
        <Distribution assets={assets} />
      </div>
      <div className="overview-source">
        <span className="source-dot" />
        {data.mode === 'demo'
          ? 'Synthetic equipment and weather · Cascade Electric Cooperative'
          : 'Utility equipment · Operator workspace'}
        <a href="#methodology">
          Methodology <ChevronRight size={12} />
        </a>
      </div>
    </>
  )
}
export function TerritoryPage({ data, onAsset, onImport }: ViewProps) {
  const initial = new URLSearchParams(location.hash.split('?')[1]).get('band')
  const [band, setBand] = useState<Band | ''>(
    allBands.includes(initial as Band) ? (initial as Band) : '',
  )
  const [area, setArea] = useState('')
  const areas = [...new Set(data.assets.map((a) => a.area).filter(Boolean))].sort()
  const assets = useMemo(
    () => data.assets.filter((a) => (!band || a.band === band) && (!area || a.area === area)),
    [data.assets, area, band],
  )
  return (
    <>
      <PageHeading title="Territory map">
        <ImportButton onClick={() => onImport('assets')} />
      </PageHeading>
      <section className="panel">
        <div className="map-page-toolbar">
          <div className="map-loc">
            <MapPinned size={17} />
            <strong>{data.area}</strong>
          </div>
          <div className="map-filters">
            <label className="select-label">
              <SlidersHorizontal size={14} />
              <select
                aria-label="Map exposure filter"
                value={band}
                onChange={(e) => setBand(e.target.value as Band | '')}
              >
                <option value="">All exposure levels</option>
                {allBands.map((b) => (
                  <option value={b} key={b}>
                    {bandNames[b]}
                  </option>
                ))}
              </select>
            </label>
            <label className="select-label">
              <ListFilter size={14} />
              <select
                value={area}
                aria-label="Map service area"
                onChange={(e) => setArea(e.target.value)}
              >
                <option value="">All service areas</option>
                {areas.map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
            </label>
          </div>
        </div>
        {assets.length ? (
          <MapView
            basemapInfo={data.basemap}
            assets={assets}
            onAsset={onAsset}
            expanded
            demo={data.mode === 'demo'}
          />
        ) : (
          <EmptyPanel
            title={data.assets.length ? 'No matching assets' : 'Your territory starts here'}
            icon={MapPinned}
            action={
              data.assets.length ? (
                <button
                  className="btn"
                  onClick={() => {
                    setArea('')
                    setBand('')
                  }}
                >
                  Clear filters
                </button>
              ) : (
                <ImportButton onClick={() => onImport('assets')} />
              )
            }
          >
            {data.assets.length
              ? 'Adjust the exposure or area filter.'
              : 'Import equipment coordinates to explore this map.'}
          </EmptyPanel>
        )}
        <footer className="map-footer">
          <MapLegend unknown={assets.some((a) => a.band === 'unknown')} />
          <span>
            {assets.length} of {data.assets.length} assets
          </span>
        </footer>
      </section>
      <div className="geo-help">
        <ChartNoAxesCombined size={16} />
        <p>
          Numbered markers group nearby assets and take the highest exposure color in the group.
          Select a marker to review its equipment. Regional terrain and worldwide reference maps are
          stored locally.
        </p>
      </div>
    </>
  )
}
