import { readFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

test('synthetic workstation review and local schedule', async ({ page, baseURL }) => {
  const url = new URL(baseURL!)
  url.port = String(Number(url.port) + 1)
  await page.goto(url.href + '#review')
  const refresh = page.getByRole('button', { name: 'Refresh now' })
  await expect(refresh).toBeDisabled()
  await page.getByText('Coordinates to send (3)').click()
  await expect(page.locator('pre')).toContainText('40.0000,-120.0000')
  await page.getByLabel('Allow these locations').check()
  await page.getByLabel('Maximum source age').fill('6')
  await page.getByText('Enable schedule').click()
  await expect(page.getByText(/Next check/)).toBeVisible()
  await page.getByText('Disable schedule').click()
  await expect(page.getByText('Save age limit')).toBeVisible()
  await refresh.click()
  await expect(page.getByText('2 cells checked · 0 failures')).toBeVisible()
  await page.getByText('Cell checks and source times').click()
  await expect(page.getByText(/18 m\/s · 72\/72/)).toBeVisible()
  await page.getByText('Local refresh', { exact: false }).first().click()
  await refresh.click()
  await expect(page.getByText(/23 m\/s · 72\/72/)).toBeVisible()
  await page.getByText('Cell checks and source times').click()
  await page.getByText('Local refresh', { exact: false }).first().click()
  await page.getByRole('button', { name: 'Custom' }).click()
  await page.getByLabel('Time zone').fill('America/New_York')
  await page.getByLabel('Capacity').fill('1')
  await page.getByText('Compare with a utility list').click()
  await page.getByLabel('Utility IDs').fill('0002')
  await page.getByText('Planner override and local watch').click()
  await page.getByLabel('Watch threshold').fill('20')
  await page.getByRole('button', { name: 'Save review and watch' }).click()
  const frozen = page.locator('.frozen')
  await expect(frozen).toContainText('2 of 3 covered')
  await expect(frozen).toContainText('14:00 GMT-5')
  await expect(frozen).toContainText('17:00 GMT-5')
  await expect(frozen).toContainText('New · Active · AAA/1,2 · 0001, 0002')
  await expect(page.locator('.gust-line').filter({ hasText: '18 → 23 m/s (+5)' })).toHaveCount(2)
  const id = await frozen.locator('code').innerText()
  const row = page.locator('.gust-line').filter({ hasText: '0001' })
  await row.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog')).toContainText(id)
  await expect(page.getByRole('dialog')).toContainText('18 → 23 m/s (+5)')
  await page.keyboard.press('Escape')
  await expect(row).toBeFocused()
  const marker = page.getByRole('button', { name: '0001 · 23 m/s · Selected', exact: true })
  await marker.click()
  await expect(page.getByRole('dialog')).toContainText(id)
  await expect(page.getByRole('dialog')).toContainText('NWS v3')
  if (process.env.AUDIT)
    await page.screenshot({
      path: process.env.AUDIT + '/1440-gust-drawer.png',
      animations: 'disabled',
    })
  await page.keyboard.press('Escape')
  const download = async () => {
    const event = page.waitForEvent('download')
    await page.getByText('Printable brief').click()
    return readFile((await (await event).path())!, 'utf8')
  }
  const html = await download()
  const brief = await page.context().newPage()
  await brief.setContent(html)
  await brief.emulateMedia({ media: 'print' })
  await expect(brief.locator('tbody tr')).toHaveCount(3)
  await expect(brief.locator('body')).toContainText(id)
  if (process.env.AUDIT)
    await brief.screenshot({ path: process.env.AUDIT + '/1440-brief.png', fullPage: true })
  await brief.close()
  for (const v of [id, '0001', '0002', '0003', '18 → 23 (+5)', '14:00:00-05:00', 'm/s', 'v3'])
    expect(html).toContain(v)
  await page.getByText('Local refresh', { exact: false }).first().click()
  await refresh.click()
  await expect(page.getByLabel('Saved reviews').locator('option')).toHaveCount(3)
  await page.reload()
  await page.getByLabel('Saved reviews').selectOption(id)
  await expect(frozen).toContainText(id)
  expect(await download()).toBe(html)
  await page.getByRole('combobox', { name: 'Line ID', exact: true }).selectOption('0001')
  await page.getByLabel('Visit time (UTC)').fill('2027-01-12T19:00:00')
  await page
    .getByRole('combobox', { name: 'Verification', exact: true })
    .selectOption('inaccessible')
  await page.getByLabel('Finding category').fill('Vegetation')
  await page.getByLabel('Evidence source').fill('Synthetic')
  await page.getByLabel('Minutes', { exact: true }).fill('12')
  await page.getByText('Save visit').click()
  await expect(page.locator('.findings')).toContainText('1 list visit · 0 repeat · 12 min')
  await page.getByRole('button', { name: 'Correct visit' }).click()
  await page.getByRole('combobox', { name: 'Verification', exact: true }).selectOption('actionable')
  await page.getByText('Append correction').click()
  await expect(page.locator('.findings')).toContainText('1/1 confirmed')
  await expect(page.locator('.findings')).toContainText('Superseded')
  await page.locator('.findings summary').click()
  const layer = {
    type: 'FeatureCollection',
    features: ['0001', '0002', '0002', '0009'].map((asset_id) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [-120, 40] },
      properties: { asset_id },
    })),
  }
  await page.getByLabel('Check point GeoJSON').setInputFiles({
    name: 'copy.geojson',
    mimeType: 'application/geo+json',
    buffer: Buffer.from(JSON.stringify(layer)),
  })
  for (const expected of [
    'matched · 0001',
    'duplicates · 0002',
    'unmatched · 0009',
    'missing · 0003',
  ])
    await expect(page.locator('.findings')).toContainText(expected)
  await page.locator('.findings summary').click()
  await page.evaluate(() => window.scrollTo(0, 0))
  const audit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(audit.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    )
    if (process.env.AUDIT)
      await page.screenshot({
        animations: 'disabled',
        path: process.env.AUDIT + '/' + width + '-review.png',
        fullPage: true,
      })
  }
})
