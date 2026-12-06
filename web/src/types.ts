export type Band = 'high' | 'elevated' | 'low' | 'unknown'
export type Status = 'open' | 'scheduled' | 'complete'
export type ImportKind = 'assets' | 'weather' | 'forecast'
export type WorkspaceMode = 'demo' | 'utility'

export interface Point {
  driver?: string
  date: string
  score: number | null
}

export interface PortfolioPoint extends Point {
  high_count: number
  elevated_count: number
  asset_count: number
}

export interface Asset {
  asset_id: string
  name: string
  asset_type: string
  lat: number
  lon: number
  area: string
  score: number | null
  band: Band
  driver: string
  action: string
  metrics: { label: string; value: number | string | null; unit: string }[]
  history: Point[]
  forecast: Point[]
  observed_at: string | null
  status: Status
  note: string
  driver_value: number | null
  driver_unit: string
  standard: string
  sample_hours: number
  indicator_count: number
  fleet_percentile: number | null
  planned_date: string | null
  source: string
  voltage_kv?: number
  install_year?: number
  manufacturer?: string
  inspection_updated_at: string | null
  events: { status: Status; note: string; updated_at: string; planned_date: string | null }[]
}

export interface Basemap {
  name: string
  credit: string
  min_zoom: number
  max_zoom: number
}

export interface Workspace {
  basemap: Basemap | null
  pdf_available: boolean
  storage_mode: 'browser' | 'workstation'
  mode: WorkspaceMode
  name: string
  area: string
  as_of: string | null
  forecast_method: string
  methodology: string
  assets: Asset[]
  history: PortfolioPoint[]
  forecast: PortfolioPoint[]
}
