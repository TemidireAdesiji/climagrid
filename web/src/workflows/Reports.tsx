import { useState } from 'react'
import { ArrowDownToLine, FileSpreadsheet, FileText, Layers, LoaderCircle } from 'lucide-react'
import { byPriority, dateLabel } from '../format'
import { BandPill, PageHeading, isPriority } from './shared'
import type { ViewProps } from './shared'

export function Reports({ data, onAsset }: ViewProps) {
  const [scope, setScope] = useState<'priority' | 'scheduled' | 'all'>('priority')
  const assets = data.assets
    .filter(
      (a) => scope === 'all' || (scope === 'scheduled' ? a.status === 'scheduled' : isPriority(a)),
    )
    .sort((a, b) => {
      const byDate =
        scope === 'scheduled'
          ? (a.planned_date ?? '9999').localeCompare(b.planned_date ?? '9999')
          : 0
      return byDate || byPriority(a, b)
    })
  const [download, setDownload] = useState(''),
    [downloadError, setDownloadError] = useState(''),
    [receipt, setReceipt] = useState('')
  async function exportFile(ext: 'pdf' | 'csv' | 'html' | 'geojson') {
    setDownload(ext)
    setDownloadError('')
    setReceipt('')
    try {
      const response = await fetch(scopedUrl + ext + query)
      if (!response.ok) {
        const problem = await response.json().catch(() => ({}))
        throw new Error(problem.detail || 'Report download failed. Try again.')
      }
      const blob = await response.blob(),
        url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download =
        response.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] ??
        'climagrid-report.' + ext
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 60000)
      setReceipt(ext.toUpperCase() + ' report prepared for download.')
    } catch (err) {
      setDownloadError((err as Error).message)
    } finally {
      setDownload('')
    }
  }
  const scopedUrl = '/api/reports/maintenance.'
  const query = '?scope=' + scope + '&mode=' + data.mode
  return (
    <section className="wf-page">
      <PageHeading
        title="Maintenance reports"
        action={
          data.storage_mode === 'workstation' && data.mode === 'utility' ? (
            <a className="btn" href="#review">
              Saved gust briefs
            </a>
          ) : undefined
        }
      />
      <div className="report-layout">
        <section className="wf-panel report-options">
          <div className="wf-panel-title">
            <h2>Report settings</h2>
          </div>
          <div className="report-form">
            <label htmlFor="report-scope">Include equipment</label>
            <select
              id="report-scope"
              value={scope}
              onChange={(e) => {
                setScope(e.target.value as typeof scope)
                setReceipt('')
                setDownloadError('')
              }}
            >
              <option value="priority">Elevated and high exposure</option>
              <option value="scheduled">Scheduled inspections</option>
              <option value="all">All assets</option>
            </select>
            <dl className="report-info">
              <div>
                <dt>Workspace</dt>
                <dd>{data.name}</dd>
              </div>
              <div>
                <dt>{data.mode === 'demo' ? 'Reference scenario date' : 'Observation date'}</dt>
                <dd>{dateLabel(data.as_of)}</dd>
              </div>
              <div>
                <dt>Equipment in scope</dt>
                <dd>{assets.length} assets</dd>
              </div>
              <div>
                <dt>Weather inputs</dt>
                <dd>
                  {data.mode === 'demo'
                    ? 'Synthetic demonstration data'
                    : 'Utility workspace records'}
                </dd>
              </div>
            </dl>
            {assets.length > 0 ? (
              <div className="report-actions">
                <button
                  disabled={!!download}
                  onClick={() => exportFile(data.pdf_available ? 'pdf' : 'html')}
                  className="wf-btn wf-primary"
                >
                  {download === 'html' || download === 'pdf' ? (
                    <LoaderCircle className="wf-spin" size={16} />
                  ) : (
                    <ArrowDownToLine size={16} />
                  )}
                  {download === 'html' || download === 'pdf'
                    ? 'Preparing brief…'
                    : data.pdf_available
                      ? 'Download PDF'
                      : 'Download brief'}
                </button>
                <button
                  disabled={!!download}
                  onClick={() => exportFile('csv')}
                  className="wf-btn wf-secondary"
                >
                  <FileSpreadsheet size={16} />
                  Export CSV
                </button>
              </div>
            ) : (
              <p className="wf-hint">Choose a scope containing equipment to export the report.</p>
            )}
            {assets.length > 0 && (
              <div className="gis-export">
                <strong>
                  <Layers size={16} />
                  GIS exposure layer
                </strong>
                <p>
                  WGS84 point locations, asset IDs, scores and evidence for the selected scope. Crew
                  notes and inspection records are excluded.
                </p>
                <button
                  className="wf-btn wf-secondary"
                  disabled={!!download}
                  onClick={() => exportFile('geojson')}
                >
                  <ArrowDownToLine size={16} />
                  {download === 'geojson' ? 'Preparing layer…' : 'Export GeoJSON'}
                </button>
              </div>
            )}
            {receipt && (
              <p role="status" className="wf-success-note">
                {receipt}
              </p>
            )}
            {downloadError && (
              <p role="alert" className="wf-error">
                {downloadError}
              </p>
            )}
            <p className="wf-hint">
              {data.pdf_available
                ? 'The printable brief includes each site’s evidence, outlook, planned date and field notes.'
                : 'The brief is a standalone HTML file. Open it in a browser to print or save as PDF.'}
            </p>
          </div>
        </section>
        <section className="report-paper">
          <div className="paper-brand">
            <img src="/climagrid.svg" alt="" />
            ClimaGrid<span>Report preview</span>
          </div>
          <div className="paper-heading">
            <small>{data.name}</small>
            <h2>Maintenance brief</h2>
            <p>
              {scope === 'all'
                ? 'Equipment register'
                : scope === 'scheduled'
                  ? 'Scheduled field inspections'
                  : 'Priority inspection list'}{' '}
              <span>·</span> {data.mode === 'demo' && 'Reference scenario date · '}
              {dateLabel(data.as_of)}
            </p>
          </div>
          <div className="paper-summary">
            <div>
              <strong>{assets.length}</strong>
              <small>Assets in scope</small>
            </div>
            <div>
              <strong>{assets.filter((a) => a.band === 'high').length}</strong>
              <small>High exposure</small>
            </div>
            <div>
              <strong>{assets.filter((a) => a.status === 'scheduled').length}</strong>
              <small>Scheduled</small>
            </div>
          </div>
          <h3>{scope === 'scheduled' ? 'Visit schedule' : 'Field review priorities'}</h3>
          {assets.slice(0, 3).map((asset) => (
            <div className="paper-item" key={asset.asset_id}>
              <div>
                <button onClick={() => onAsset(asset.asset_id)}>{asset.name}</button>
                <BandPill band={asset.band} />
              </div>
              <small>
                {asset.asset_id} · {asset.driver}
                {scope === 'scheduled' && asset.planned_date
                  ? ' · ' + dateLabel(asset.planned_date)
                  : ''}
              </small>
              <p>{asset.action}</p>
            </div>
          ))}
          {!assets.length && <p className="quiet">No equipment meets this selection.</p>}
          {assets.length > 3 && (
            <p className="wf-hint">
              Showing the first 3 of {assets.length} records in this preview.
            </p>
          )}
          <div className="paper-note">
            <FileText size={14} />
            {data.mode === 'demo' ? 'Synthetic demonstration data' : 'Utility workspace'} ·
            Environmental screening
          </div>
        </section>
      </div>
    </section>
  )
}
