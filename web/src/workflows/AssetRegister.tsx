import { useMemo, useState } from 'react'
import {
  ArrowUpDown,
  CalendarDays,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Download,
  Layers3,
  ListFilter,
  Search,
} from 'lucide-react'
import { bandNames } from '../format'
import type { Band, Status } from '../types'
import {
  BandPill,
  StateMark,
  PageHeading,
  EmptyState,
  UploadButton,
  statusNames,
  isPriority,
  displayType,
} from './shared'
import type { ViewProps } from './shared'

const PAGE_SIZE = 12

function Pager({
  count,
  page,
  onChange,
}: {
  count: number
  page: number
  onChange: (page: number) => void
}) {
  if (!count) return null
  const pages = Math.ceil(count / PAGE_SIZE)
  return (
    <div className="wf-pager">
      <span>
        {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, count)} of {count} assets
      </span>
      {pages > 1 && (
        <div>
          <button
            className="wf-icon-btn"
            aria-label="Previous page"
            onClick={() => onChange(page - 1)}
            disabled={page === 0}
          >
            <ChevronLeft size={16} />
          </button>
          <span>
            Page {page + 1} of {pages}
          </span>
          <button
            className="wf-icon-btn"
            aria-label="Next page"
            onClick={() => onChange(page + 1)}
            disabled={page >= pages - 1}
          >
            <ChevronRight size={16} />
          </button>
        </div>
      )}
    </div>
  )
}

interface AssetListProps extends ViewProps {
  inspections: boolean
}

function AssetList({ data, inspections, onAsset, onImport, onWeather }: AssetListProps) {
  const [search, setSearch] = useState('')
  const [band, setBand] = useState<Band | ''>('')
  const [type, setType] = useState('')
  const [status, setStatus] = useState<Status>('open')
  const [order, setOrder] = useState<'score' | 'name' | 'reverse'>('score')
  const [currentPage, setPage] = useState(0)
  const queue = useMemo(
    () =>
      data.assets.filter((asset) => isPriority(asset) || asset.status !== 'open' || !!asset.note),
    [data.assets],
  )
  const source = inspections ? queue : data.assets
  const types = Array.from(new Set(source.map((asset) => asset.asset_type)))
    .filter(Boolean)
    .sort()
  const query = search.trim().toLowerCase()
  const filtered = useMemo(
    () =>
      source
        .filter(
          (asset) =>
            (!inspections || asset.status === status) &&
            (!band || asset.band === band) &&
            (!type || asset.asset_type === type) &&
            (!query ||
              [
                asset.name,
                asset.asset_id,
                asset.area,
                asset.asset_type,
                displayType(asset.asset_type),
              ].some((value) => value?.toLowerCase().includes(query))),
        )
        .sort((a, b) => {
          if (order === 'name')
            return a.name.localeCompare(b.name) || a.asset_id.localeCompare(b.asset_id)
          if (a.score == null || b.score == null)
            return a.score == null
              ? b.score == null
                ? a.asset_id.localeCompare(b.asset_id)
                : 1
              : -1
          return (
            (order === 'score' ? b.score - a.score : a.score - b.score) ||
            a.name.localeCompare(b.name)
          )
        }),
    [source, inspections, status, band, type, query, order],
  )
  const page = Math.min(currentPage, Math.max(0, Math.ceil(filtered.length / PAGE_SIZE) - 1))
  const shown = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)
  const filteredByUser = !!(query || type || band)
  const clear = () => {
    setSearch('')
    setBand('')
    setType('')
    setPage(0)
  }
  return (
    <section className="wf-page">
      <PageHeading
        title={inspections ? 'Inspection queue' : 'Asset inventory'}
        action={
          !inspections && (
            <div className="wf-actions">
              {data.mode === 'utility' && data.assets.length > 0 && (
                <button className="wf-btn wf-secondary" onClick={onWeather}>
                  <Download size={15} />
                  Load public weather
                </button>
              )}
              <UploadButton quiet onClick={() => onImport('weather')}>
                Import weather
              </UploadButton>
              <UploadButton onClick={() => onImport('assets')}>Import assets</UploadButton>
            </div>
          )
        }
      >
        {inspections
          ? 'Review exposure, plan inspections, and record field findings.'
          : 'Explore the equipment, observations, and inspection history in your workspace.'}
      </PageHeading>
      {inspections && (
        <div className="wf-status-filters" role="group" aria-label="Inspection status">
          {(Object.keys(statusNames) as Status[]).map((s) => {
            const Icon =
              s === 'complete' ? CheckCheck : s === 'scheduled' ? CalendarDays : ClipboardList
            return (
              <button
                type="button"
                key={s}
                className={status === s ? 'is-current' : ''}
                aria-pressed={status === s}
                onClick={() => {
                  setStatus(s)
                  setPage(0)
                }}
              >
                <span className={'wf-status-icon wf-status-' + s}>
                  <Icon size={19} />
                </span>
                <span>
                  <small>{statusNames[s]}</small>
                  <strong>{queue.filter((a) => a.status === s).length}</strong>
                </span>
              </button>
            )
          })}
        </div>
      )}
      <div className="wf-panel">
        <div className="wf-panel-title">
          <div>
            <h2>{inspections ? statusNames[status] + ' inspections' : 'Asset register'}</h2>
            {inspections && (
              <p>
                {status === 'open'
                  ? 'Elevated and high exposure assets and items with inspection notes.'
                  : status === 'scheduled'
                    ? 'Assets marked for a planned field inspection.'
                    : 'Assets with a completed inspection record.'}
              </p>
            )}
          </div>
          <span className="wf-count">
            {filtered.length} {filtered.length === 1 ? 'asset' : 'assets'}
          </span>
        </div>
        <div className="wf-toolbar">
          <label className="wf-search">
            <Search size={16} aria-hidden="true" />
            <input
              aria-label="Search assets"
              type="search"
              value={search}
              placeholder="Search by asset, ID, or area…"
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(0)
              }}
            />
          </label>
          <div className="wf-filters">
            <label className="wf-select-wrap">
              <ListFilter size={14} />
              <select
                aria-label="Filter by exposure"
                value={band}
                onChange={(e) => {
                  setBand(e.target.value as Band | '')
                  setPage(0)
                }}
              >
                <option value="">All stress levels</option>
                {Object.entries(bandNames).map(([key, value]) => (
                  <option key={key} value={key}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            {!inspections && (
              <label className="wf-select-wrap">
                <Layers3 size={14} />
                <select
                  aria-label="Filter by asset type"
                  value={type}
                  onChange={(e) => {
                    setType(e.target.value)
                    setPage(0)
                  }}
                >
                  <option value="">All asset types</option>
                  {types.map((value) => (
                    <option key={value} value={value}>
                      {displayType(value)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="wf-select-wrap">
              <ArrowUpDown size={14} />
              <select
                aria-label="Sort assets"
                value={order}
                onChange={(e) => {
                  setOrder(e.target.value as typeof order)
                  setPage(0)
                }}
              >
                <option value="score">Highest stress</option>
                <option value="reverse">Lowest stress</option>
                <option value="name">Name A–Z</option>
              </select>
            </label>
          </div>
        </div>
        {shown.length > 0 ? (
          <>
            <div
              className="wf-table-scroll"
              tabIndex={0}
              role="region"
              aria-label={inspections ? 'Inspection queue table' : 'Asset register table'}
            >
              <table className="wf-table">
                <thead>
                  <tr>
                    <th>Asset</th>
                    <th>{inspections ? 'Leading stressor' : 'Service area'}</th>
                    <th>Stress level</th>
                    <th>{inspections ? 'Recommended action' : 'Inspection'}</th>
                    <th>
                      <span className="wf-sr">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((asset) => (
                    <tr key={asset.asset_id} onClick={() => onAsset(asset.asset_id)}>
                      <td>
                        <button
                          className="wf-row-link"
                          onClick={(e) => {
                            e.stopPropagation()
                            onAsset(asset.asset_id)
                          }}
                        >
                          {asset.name}
                        </button>
                        <small>
                          {asset.asset_id === asset.name
                            ? displayType(asset.asset_type)
                            : asset.asset_id + ' · ' + displayType(asset.asset_type)}
                        </small>
                      </td>
                      <td>{(inspections ? asset.driver : asset.area) || '—'}</td>
                      <td>
                        <BandPill band={asset.band} />
                      </td>
                      <td>
                        {inspections ? (
                          <span className="wf-action-text">{asset.action}</span>
                        ) : (
                          <StateMark status={asset.status} />
                        )}
                      </td>
                      <td>
                        <ChevronRight size={16} className="wf-row-chevron" aria-hidden="true" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager count={filtered.length} page={page} onChange={setPage} />
          </>
        ) : (
          <EmptyState
            title={
              filteredByUser
                ? 'No matching assets'
                : inspections
                  ? 'No ' + statusNames[status].toLowerCase() + ' inspections'
                  : 'Build your asset inventory'
            }
            action={
              filteredByUser ? (
                <button className="wf-btn wf-secondary" onClick={clear}>
                  Clear filters
                </button>
              ) : !data.assets.length ? (
                <UploadButton onClick={() => onImport('assets')}>Import assets</UploadButton>
              ) : undefined
            }
          >
            {filteredByUser
              ? 'Adjust your search or clear the filters to see more assets.'
              : inspections
                ? 'Inspection items will appear here as exposure and fieldwork change.'
                : 'Import a CSV of equipment IDs and coordinates to map your service territory.'}
          </EmptyState>
        )}
      </div>
    </section>
  )
}

export function Inventory(props: ViewProps) {
  return <AssetList key={props.data.mode} inspections={false} {...props} />
}
export function Inspections(props: ViewProps) {
  return <AssetList key={props.data.mode} inspections {...props} />
}
