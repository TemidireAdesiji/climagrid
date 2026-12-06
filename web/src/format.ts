import type { Asset, Band } from './types'

export function dateLabel(
  iso: string | null | undefined,
  options: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' },
): string {
  if (!iso) return 'No observations'
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? 'Unknown date'
    : new Intl.DateTimeFormat('en-US', { ...options, timeZone: 'UTC' }).format(date)
}

export const bandNames: Record<Band, string> = {
  high: 'High',
  elevated: 'Elevated',
  low: 'Low',
  unknown: 'Unscored',
}
export const byPriority = (a: Asset, b: Asset) =>
  (b.score ?? -1) - (a.score ?? -1) || a.asset_id.localeCompare(b.asset_id)
export const isReview = (asset: Asset) =>
  asset.status === 'open' && (asset.band === 'high' || asset.band === 'elevated' || !!asset.note)
