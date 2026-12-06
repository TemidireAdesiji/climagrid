import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const assets =
  'asset_id,name,asset_type,area,lat,lon\nTX-001,Training Bank,transformer,North valley,47.41,-120.35\nLN-002,Training Span,overhead_line,East valley,47.46,-120.21\n'
function csv(name: string, contents: string) {
  return { name, mimeType: 'text/csv', buffer: Buffer.from(contents) }
}

async function importCsv(
  page: Page,
  opener: string,
  filename: string,
  contents: string,
  submit: string,
) {
  await page.getByRole('button', { name: opener, exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Choose CSV file').setInputFiles(csv(filename, contents))
  await expect(dialog.getByRole('heading', { name: 'File preview' })).toBeVisible()
  await dialog.getByRole('button', { name: submit, exact: true }).click()
  await expect(dialog.getByRole('heading', { name: 'Import complete' })).toBeVisible()
  await dialog.getByRole('button', { name: 'Done' }).click()
}

test('an operator imports equipment and weather, plans work and exports the saved decision', async ({
  page,
}) => {
  await page.goto('/#assets')
  await expect(page.getByRole('heading', { name: 'Asset inventory' })).toBeVisible()
  await importCsv(page, 'Import assets', 'equipment.csv', assets, 'Import assets')
  await expect(page.getByRole('button', { name: 'Utility workspace' })).toBeVisible()
  await expect(page.locator('.wf-table tbody tr')).toHaveCount(2)
  await expect(page.locator('.wf-table').getByText('Unscored')).toHaveCount(2)

  // Exercise the rejected path through the same visible form as a successful import.
  await page.getByRole('button', { name: 'Import weather', exact: true }).click()
  let dialog = page.getByRole('dialog')
  await dialog
    .getByLabel('Choose CSV file')
    .setInputFiles(
      csv('wrong.csv', 'asset_id,timestamp,soil_moisture_pct\nTYPO,2025-08-18T14:00:00Z,40\n'),
    )
  await dialog.getByRole('button', { name: 'Import weather', exact: true }).click()
  await expect(dialog.getByRole('alert')).toContainText('Unknown asset_id')
  await dialog.getByRole('button', { name: 'Cancel' }).click()

  const weather =
    'asset_id,timestamp,soil_moisture_pct,temperature_c,solar_w_m2,wind_m_s\nTX-001,2025-08-18T14:00:00Z,40,30,,\nLN-002,2025-08-18T14:00:00Z,,30,250,4\n'
  await importCsv(page, 'Import weather', 'observed.csv', weather, 'Import weather')
  await page.getByLabel('Search assets').fill('TX-001')
  await expect(page.locator('.wf-table tbody tr')).toHaveCount(1)
  await page.getByRole('button', { name: 'Training Bank', exact: true }).click()
  dialog = page.getByRole('dialog')
  await expect(dialog.getByText('Peak soil moisture')).toBeVisible()
  await dialog.getByRole('button', { name: 'Manage inspection' }).click()
  await dialog.getByLabel('Inspection status').selectOption('scheduled')
  await dialog.getByLabel('Planned date').fill('2025-08-20')
  await dialog.getByLabel('Field notes').fill('Review drainage with the line crew.')
  await dialog.getByRole('button', { name: 'Save inspection' }).click()
  await expect(dialog.getByRole('status')).toHaveText('Inspection record saved.')
  await page.keyboard.press('Escape')
  await page.reload()
  await page
    .locator('nav')
    .getByRole('link', { name: /Inspections/ })
    .click()
  await page.getByRole('button', { name: /Scheduled/ }).click()
  await expect(page.getByRole('button', { name: 'Training Bank', exact: true })).toBeVisible()

  await page.locator('nav').getByRole('link', { name: 'Stress forecast' }).click()
  await expect(page.locator('.forecast-source')).toContainText('Persistence baseline')
  const forecast =
    'asset_id,timestamp,soil_moisture_pct\nTX-001,2025-08-19T14:00:00Z,26\nTX-001,2025-08-20T14:00:00Z,40\n'
  await importCsv(page, 'Import forecast', 'outlook.csv', forecast, 'Import forecast')
  await expect(page.locator('.forecast-source')).toContainText('Imported weather forecast')
  await page.getByRole('button', { name: /Wed Aug 20/ }).click()
  await expect(page.locator('.daily-heading')).toContainText('1 high exposure')
  await page.locator('nav').getByRole('link', { name: 'Reports' }).click()
  await page.getByLabel('Include equipment').selectOption('scheduled')
  const downloadEvent = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export CSV' }).click()
  const download = await downloadEvent
  expect(download.suggestedFilename()).toContain('utility-scheduled')
  const rows = await readFile((await download.path())!, 'utf8')
  expect(rows).toContain('TX-001')
  expect(rows).toContain('Review drainage with the line crew.')
  expect(rows).not.toContain('LN-002')
  const briefEvent = page.waitForEvent('download')
  await page.getByRole('button', { name: /Download (PDF|brief)/ }).click()
  const brief = await briefEvent
  const bytes = await readFile((await brief.path())!)
  expect(bytes.length).toBeGreaterThan(1000)
  if (brief.suggestedFilename().endsWith('.pdf'))
    expect(bytes.subarray(0, 4).toString()).toBe('%PDF')
  else expect(bytes.toString()).toContain('Review drainage with the line crew.')

  await page.getByRole('button', { name: 'Utility workspace' }).click()
  await page.getByRole('button', { name: /Cascade Electric Cooperative/ }).click()
  await expect(page.locator('.kpi').first()).toContainText('48')
  await page.getByRole('button', { name: 'Demo workspace' }).click()
  await page.getByRole('button', { name: /My utility/ }).click()
  await expect(page.locator('.kpi').first()).toContainText('2')
})

test('territory markers, layer controls and filtered maps are usable', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /High exposure.*Score of 70/ }).click()
  await expect(page.getByLabel('Map exposure filter')).toHaveValue('high')
  await expect(page.locator('.map-footer')).toContainText('3 of 48')
  await page.getByRole('button', { name: 'Zoom in', exact: true }).click()
  await page.getByRole('button', { name: 'Fit map to assets' }).click()
  await page.getByRole('button', { name: /map layers/i }).click()
  const relief = page.getByRole('button', { name: 'Terrain relief' })
  await relief.click()
  await expect(relief).toHaveAttribute('aria-pressed', 'false')
  await page.keyboard.press('Escape')
  await page.getByLabel('Map service area').selectOption('Entiat')
  await expect(page.locator('.map-footer')).toContainText('1 of 48')
  await page.getByRole('button', { name: 'Orchard Recloser · High exposure' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', { name: 'Orchard Recloser' })).toBeVisible()
  const audit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(audit.violations.map((rule) => [rule.id, rule.nodes.map((node) => node.target)])).toEqual(
    [],
  )
})

test('mobile navigation and keyboard chart exploration work', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.locator('nav').getByRole('link', { name: 'Stress forecast' }).click()
  await expect(page.locator('h1')).toHaveText('Stress forecast')
  await page.getByRole('button', { name: '3 days', exact: true }).click()
  await expect(page.locator('.day-strip button')).toHaveCount(3)
  const chart = page.getByRole('img', { name: /Forecast fleet mean/ })
  await chart.focus()
  await page.keyboard.press('End')
  await expect(page.getByRole('status').filter({ hasText: 'Outlook' })).toContainText('Aug 21')
  await page.getByLabel('Forecast asset').selectOption('DL-107')
  await expect(page.locator('.forecast-rows button')).toHaveCount(1)
})

test('public weather refresh shows partial progress and preserves an imported register on provider errors', async ({
  page,
}) => {
  await page.goto('/#assets')
  await importCsv(page, 'Import assets', 'equipment.csv', assets, 'Import assets')
  await page.getByRole('button', { name: 'Load public weather', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Service area').selectOption('North valley')
  await dialog.getByLabel('Last day of requested week').fill('2025-08-18')
  let requested: { asset_id?: string; end_date?: string } = {}
  await page.route('**/api/weather/nasa-power', async (route) => {
    requested = route.request().postDataJSON()
    await route.fulfill({
      status: 502,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'NASA POWER is unavailable for this period.' }),
    })
  })
  await dialog.getByRole('button', { name: 'Load weather for 1 asset' }).click()
  await expect(dialog.getByRole('alert')).toContainText('TX-001')
  await expect(dialog.getByRole('status')).toContainText('0 of 1 sites updated')
  expect(requested).toEqual({ asset_id: 'TX-001', end_date: '2025-08-18' })
  await dialog.getByRole('button', { name: 'Done' }).click()
  await expect(page.locator('.wf-table tbody tr')).toHaveCount(2)
})
