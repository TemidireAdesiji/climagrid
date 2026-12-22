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
  const audit = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(audit.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    )
    if (process.env.AUDIT)
      await page.screenshot({
        animations: 'disabled',
        path: process.env.AUDIT + '/' + width + '-status.png',
        fullPage: true,
      })
  }
})
