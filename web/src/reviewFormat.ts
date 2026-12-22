export function stamp(s?: string, zone = 'UTC') {
  return s
    ? new Intl.DateTimeFormat('en-US', {
        timeZone: zone,
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23',
        timeZoneName: 'shortOffset',
        second: new Date(s).getUTCSeconds() ? '2-digit' : undefined,
      }).format(new Date(s))
    : 'Unknown'
}
export const post = (data: unknown) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})
