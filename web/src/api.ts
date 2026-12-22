import type { Asset, ImportKind, Status, Workspace, WorkspaceMode } from './types'

export async function request<T = Workspace>(url: string, init?: RequestInit): Promise<T> {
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
export function uploadFile(kind: ImportKind, file: File, idField: string) {
  const form = new FormData()
  form.append('file', file)
  return request('/api/import/' + kind + '?id_field=' + encodeURIComponent(idField), {
    method: 'POST',
    body: form,
  })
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

export const resetDemo = () => request('/api/workspace/reset', { method: 'POST' })
