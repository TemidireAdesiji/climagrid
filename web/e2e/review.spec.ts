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
  await page.keyboard.press('Escape')
  await expect(row).toBeFocused()
  const download = async () => {
    const event = page.waitForEvent('download')
    await page.getByText('Printable brief').click()
    return readFile((await (await event).path())!, 'utf8')
  }
  const html = await download()
  for (const v of [id, '0001', '0002', '0003', '18 → 23 (+5)', '14:00:00-05:00', 'm/s', 'v3'])
    expect(html).toContain(v)
  await page.getByText('Local refresh', { exact: false }).first().click()
  await refresh.click()
  await expect(page.getByLabel('Saved reviews').locator('option')).toHaveCount(3)
  await page.reload()
  await page.getByLabel('Saved reviews').selectOption(id)
  await expect(frozen).toContainText(id)
  expect(await download()).toBe(html)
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
        path: process.env.AUDIT + '/' + width + '-review.png',
        fullPage: true,
      })
  }
})
