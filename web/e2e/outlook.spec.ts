import { test, expect } from '@playwright/test'
import type { Workspace } from '../src/types'

for (const timezoneId of ['UTC', 'America/Los_Angeles']) {
  test.describe(timezoneId, () => {
    test.use({ timezoneId })
    test('Peshastin retains its forecast day and separate observation', async ({ page }) => {
      if (timezoneId !== 'UTC') await page.setViewportSize({ width: 390, height: 844 })
      await page.goto('/#forecast')
      await page.getByRole('button', { name: '3 days' }).click()
      await page.getByLabel('Forecast asset').selectOption('DL-107')
      const row = page.locator('.forecast-rows button').filter({ hasText: 'Peshastin' })
      await expect(row).toContainText('96')
      await row.focus()
      await page.keyboard.press('Enter')
      const drawer = page.getByRole('dialog')
      const observed = drawer.getByRole('region', { name: 'Latest observation' })
      const future = drawer.getByRole('region', { name: 'Selected outlook' })
      await expect(future).toContainText('Aug 19, 2025', { timeout: 2000 })
      await expect(future).toContainText('96')
      await expect(future).toContainText('Synthetic weather scenario')
      await expect(future).toContainText('Line heating')
      await expect(future).not.toContainText('22:00 UTC')
      await expect(observed).toContainText('Aug 18, 2025')
      await expect(observed).toContainText('87')
      await expect(observed).toContainText('22:00 UTC')
      await page.keyboard.press('Escape')
      await expect(row).toBeFocused()
      await page.getByRole('button', { name: /Wed Aug 20/ }).click()
      await row.click()
      await expect(future).toContainText('100')
      await expect(future).toContainText('Aug 20')
      await drawer.getByText('Inspection record', { exact: true }).click()
      await drawer.getByLabel('Field notes').fill('Synthetic visit')
      await drawer.getByText('Save inspection').click()
      await expect(drawer.getByRole('status')).toContainText('saved')
      await page.keyboard.press('Escape')
      await expect(page.locator('.day-strip button')).toHaveCount(3)
      await expect(page.getByLabel('Forecast asset')).toHaveValue('DL-107')
      await row.click()
      await expect(future).toContainText('100')
      await expect(observed).toContainText('87')
      await page.keyboard.press('Escape')
      await page.goto('/#assets')
      await page.getByRole('button', { name: 'Peshastin Feeder', exact: true }).click()
      await expect(future).toHaveCount(0)
      await expect(observed).toContainText('87')
      await drawer.getByText('Inspection record', { exact: true }).click()
      await expect(drawer.getByLabel('Field notes')).toHaveValue('Synthetic visit')
    })
  })
}
for (const change of ['gap', 'null', 'zero']) {
  test('outlook refresh with ' + change, async ({ page }) => {
    await page.route(/\/api\/(workspace|inspections)$/, async (route) => {
      const response = await route.fetch()
      const data: Workspace = await response.json()
      const a = data.assets.find((a) => a.asset_id === 'DL-107')!
      a.observed_at = null
      a.forecast[0].driver = 'Test wind'
      if (route.request().method() === 'PATCH') {
        if (change === 'gap') a.forecast.shift()
        else a.forecast[0] = { date: a.forecast[0].date, score: change === 'null' ? null : 0 }
      }
      await route.fulfill({ response, json: data })
    })
    await page.goto('/#forecast')
    await page.locator('.forecast-rows button').filter({ hasText: 'Peshastin' }).click()
    const dialog = page.getByRole('dialog')
    const future = dialog.getByRole('region', { name: 'Selected outlook' })
    await expect(future).toContainText('Test wind')
    await expect(dialog.getByRole('region', { name: 'Latest observation' })).toContainText(
      'Unavailable',
    )
    await dialog.getByText('Inspection record', { exact: true }).click()
    await dialog.getByText('Save inspection').click()
    await expect(dialog.getByRole('status')).toContainText('saved')
    await dialog.getByText('Exposure evidence').click()
    await expect(future).toContainText('Aug 19')
    await expect(future).toContainText(change === 'zero' ? '0 / 100' : 'Score unavailable')
    await expect(future).toContainText('Driver unavailable')
    await expect(future).not.toContainText('Line heating')
  })
}
