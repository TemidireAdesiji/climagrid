import { useEffect, useRef, useState } from 'react'
import type { DragEvent, FormEvent } from 'react'
import { Check, Download, FileSpreadsheet, FileUp, Info, LoaderCircle, Upload } from 'lucide-react'
import { uploadCsv } from '../api'
import type { ImportKind, Workspace } from '../types'
import { Dialog } from './shared'

// Only the first few records are previewed. The server parses and validates the complete file.
function previewRecords(text: string): string[][] {
  const rows: string[][] = []
  let row: string[] = [],
    field = '',
    quoted = false
  const input = text.replace(/^\uFEFF/, '')
  for (let i = 0; i < input.length && rows.length < 4; i++) {
    const c = input[i]
    if (c === '"') {
      if (quoted && input[i + 1] === '"') {
        field += '"'
        i++
      } else quoted = !quoted
    } else if (!quoted && c === ',') {
      row.push(field)
      field = ''
    } else if (!quoted && (c === '\n' || c === '\r')) {
      if (c === '\r' && input[i + 1] === '\n') i++
      row.push(field)
      if (row.some(Boolean)) rows.push(row)
      row = []
      field = ''
    } else field += c
  }
  if (rows.length < 4 && !quoted && (field || row.length)) {
    row.push(field)
    rows.push(row)
  }
  return rows
}

export function ImportDialog({
  kind,
  data,
  onClose,
  onUpdate,
}: {
  kind: ImportKind
  data: Workspace
  onClose: () => void
  onUpdate: (data: Workspace) => void
}) {
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string[][]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [done, setDone] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const isAssets = kind === 'assets'
  const isForecast = kind === 'forecast'
  const importLabel = isAssets ? 'assets' : isForecast ? 'forecast' : 'weather'
  const required = isAssets ? ['asset_id', 'lat', 'lon'] : ['asset_id', 'timestamp']
  const missing = preview.length
    ? required.filter((key) => !preview[0].map((s) => s.trim().toLowerCase()).includes(key))
    : []
  useEffect(() => {
    let current = true
    if (file)
      file
        .slice(0, 128 * 1024)
        .text()
        .then((raw) => {
          if (current) {
            const rows = previewRecords(raw)
            setPreview(rows)
            if (!rows.length) setError('This file has no readable CSV records.')
          }
        })
        .catch(() => {
          if (current) setError('This file could not be read. Choose it again.')
        })
    return () => {
      current = false
    }
  }, [file])
  const choose = (selected?: File) => {
    if (!selected || busy) return
    setError('')
    setPreview([])
    setFile(null)
    if (!selected.name.toLowerCase().endsWith('.csv')) {
      setError('Choose a CSV file. Export spreadsheets as comma-separated values first.')
      return
    }
    if (selected.size > 2 * 1024 * 1024) {
      setError('Choose a CSV of 2 MiB or less.')
      return
    }
    if (!selected.size) {
      setError('The selected CSV is empty.')
      return
    }
    setFile(selected)
  }
  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    if (e.dataTransfer.files.length > 1) {
      setError('Import one CSV at a time.')
      return
    }
    choose(e.dataTransfer.files[0])
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file || busy) return
    setBusy(true)
    setError('')
    try {
      const result = await uploadCsv(kind, file)
      onUpdate(result)
      setDone(true)
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Import failed. Check the CSV and try again.',
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      title={
        'Import ' + (isAssets ? 'assets' : isForecast ? 'forecast weather' : 'weather observations')
      }
      onClose={onClose}
      busy={busy}
    >
      {done ? (
        <>
          <div className="wf-import-success">
            <span>
              <Check size={26} />
            </span>
            <h3>Import complete</h3>
            <p>
              <strong>{file?.name}</strong> was added to your utility workspace.
            </p>
            <p>
              {isAssets
                ? 'Import hourly observations to assess environmental stress for your equipment.'
                : isForecast
                  ? 'The stress outlook now uses the supplied forecast hours.'
                  : 'Your workspace now reflects the updated weather observations.'}
            </p>
          </div>
          <div className="wf-modal-footer">
            <button className="wf-btn wf-primary" onClick={onClose}>
              Done <Check size={15} />
            </button>
          </div>
        </>
      ) : (
        <form onSubmit={submit}>
          <div className="wf-modal-body">
            <p className="wf-intro">
              {isAssets
                ? 'Map your equipment using a CSV with stable asset IDs and WGS84 decimal coordinates.'
                : isForecast
                  ? 'Upload forecast weather for the seven UTC days after your latest observations. The engine applies the same indicators to these inputs.'
                  : 'Calculate exposure from hourly weather measurements linked to your equipment IDs.'}
            </p>
            {data.mode === 'demo' && (
              <div className="wf-notice">
                <Info size={17} />
                <span>
                  Your file goes into your <strong>utility workspace</strong>. The demonstration has
                  its own inventory.
                </span>
              </div>
            )}
            <div className="wf-spec">
              <div>
                <strong>
                  {isAssets
                    ? 'Equipment template'
                    : isForecast
                      ? 'Forecast template'
                      : 'Hourly weather template'}
                </strong>
                <span>
                  {isAssets
                    ? 'Required columns'
                    : 'ID, UTC timestamp, and at least one weather measure'}
                </span>
                {isAssets && <code>asset_id, lat, lon</code>}
              </div>
              <a
                className="wf-btn wf-secondary wf-small"
                download
                href={'/api/templates/' + kind + '.csv'}
              >
                <Download size={14} />
                Template
              </a>
            </div>
            <input
              ref={input}
              type="file"
              accept=".csv,text/csv"
              className="wf-sr"
              tabIndex={-1}
              aria-label="Choose CSV file"
              disabled={busy}
              onChange={(e) => {
                choose(e.target.files?.[0])
                e.target.value = ''
              }}
            />
            <button
              type="button"
              disabled={busy}
              className={'wf-drop ' + (dragging ? 'is-dragging' : '')}
              onClick={() => input.current?.click()}
              onDragOver={(e) => {
                e.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <span className="wf-file-icon">
                {file ? <FileSpreadsheet size={22} /> : <FileUp size={22} />}
              </span>
              <strong>{file ? file.name : 'Choose a CSV file'}</strong>
              <small>
                {file
                  ? Math.max(1, Math.ceil(file.size / 1024)) + ' KB · Click to replace'
                  : 'or drag and drop it here'}
              </small>
            </button>
            {preview.length > 0 && (
              <div className="wf-preview">
                <h3>File preview</h3>
                <div className="wf-preview-scroll">
                  <table>
                    <thead>
                      <tr>
                        {preview[0].map((cell, i) => (
                          <th key={i}>{cell}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.slice(1).map((row, i) => (
                        <tr key={i}>
                          {row.map((cell, j) => (
                            <td key={j}>{cell}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
            {(missing.length > 0 || error) && (
              <p className="wf-error" role="alert">
                {error || 'Missing required columns: ' + missing.join(', ') + '.'}
              </p>
            )}
            <p className="wf-import-note">
              {isAssets
                ? 'Matching asset IDs update existing records. Other equipment stays in your inventory.'
                : isForecast
                  ? 'This file replaces the previous outlook for your utility. Only the assets and dates supplied will be forecast.'
                  : 'Matching asset IDs and hours update existing measurements. A newer observation day resets the outlook to persistence.'}
            </p>
          </div>
          <div className="wf-modal-footer">
            <button type="button" className="wf-btn wf-secondary" disabled={busy} onClick={onClose}>
              Cancel
            </button>
            <button
              type="submit"
              className="wf-btn wf-primary"
              disabled={busy || !file || !preview.length || !!missing.length}
            >
              {busy ? <LoaderCircle className="wf-spin" size={15} /> : <Upload size={15} />}
              {busy ? 'Importing…' : 'Import ' + importLabel}
            </button>
          </div>
        </form>
      )}
    </Dialog>
  )
}
