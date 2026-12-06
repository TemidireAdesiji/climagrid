import type { Asset, ImportKind, Status, Workspace, WorkspaceMode } from './types'

async function request(url: string, init?: RequestInit): Promise<Workspace> {
  const response = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: { 'X-ClimaGrid-Request': 'workspace', ...init?.headers },
  })
  if (!response.ok) {
    const json = await response.json().catch(() => ({}))
    const message = json.detail ?? json.error
    throw new Error(
      typeof message === 'string'
        ? message
        : 'The request could not be completed. Check the data and try again.',
    )
  }
  return response.json()
}

export const loadWorkspace = () => request('/api/workspace')
export const selectWorkspace = (mode: WorkspaceMode) =>
  request('/api/workspace/select', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
  })
export function uploadCsv(kind: ImportKind, file: File) {
  const form = new FormData()
  form.append('file', file)
  return request('/api/import/' + kind, { method: 'POST', body: form })
}
export const updateInspection = (
  asset: Asset,
  mode: WorkspaceMode,
  status: Status,
  note: string,
  plannedDate: string | null,
) =>
  request('/api/inspections', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      asset_id: asset.asset_id,
      status,
      note,
      mode,
      planned_date: plannedDate,
      previous_update: asset.inspection_updated_at,
    }),
  })

export const fetchPublicWeather = (id: string, endDate: string) =>
  request('/api/weather/nasa-power', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ asset_id: id, end_date: endDate }),
  })
