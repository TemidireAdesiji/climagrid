import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const views = [
  ['overview', 'System overview'],
  ['map', 'Territory map'],
  ['assets', 'Asset inventory'],
  ['inspections', 'Inspection queue'],
  ['forecast', 'Stress forecast'],
  ['reports', 'Maintenance reports'],
  ['methodology', 'Methodology'],
] as const

test('every workspace view opens directly with accessible controls', async ({ page }) => {
  test.setTimeout(120_000)
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  for (const [route, title] of views) {
    await test.step(title, async () => {
      await page.goto('/#' + route)
      await expect(page.getByRole('heading', { level: 1 })).toHaveText(title)
      const audit = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze()
      const findings = audit.violations.map((rule) => ({
        rule: rule.id,
        targets: rule.nodes.map((node) => node.target),
      }))
      expect.soft(findings, title).toEqual([])
    })
  }
  expect(errors).toEqual([])
})

for (const width of [390, 768]) {
  test('workspace views fit a ' + width + 'px viewport', async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    for (const [route, title] of views) {
      await test.step(title, async () => {
        await page.goto('/#' + route)
        await expect(page.getByRole('heading', { level: 1 })).toHaveText(title)
        await page.evaluate(() => document.fonts.ready)
        const contentWidth = await page.evaluate(() => document.documentElement.scrollWidth)
        expect.soft(contentWidth, title).toBeLessThanOrEqual(width)
      })
    }
  })
}

test('methodology offers sanitized feedback and pilot email drafts', async ({ page }) => {
  await page.goto('/#methodology')
  await expect(page.getByText(/do not represent actual utility infrastructure/)).toBeVisible()
  for (const [name, subject, guidance] of [
    ['Email feedback', 'ClimaGrid engineering feedback', 'Exclude all utility data.'],
    ['Request a pilot', 'ClimaGrid controlled pilot', 'without sensitive data.'],
  ]) {
    const href = await page.getByRole('link', { name, exact: true }).getAttribute('href')
    const draft = new URL(href!)
    expect(draft.protocol).toBe('mailto:')
    expect(draft.pathname).toBe('temidire_adesiji@brown.edu')
    expect(draft.searchParams.get('subject')).toBe(subject)
    expect(draft.searchParams.get('body')).toContain(guidance)
  }
})

test('evaluation context, reference date and import guidance are distinct', async ({ page }) => {
  // Use the normal local fixture with the public workspace presentation enabled.
  await page.route('**/api/workspace', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), public_demo: true } })
  })
  await page.goto('/')
  const context = page.getByRole('complementary', { name: 'Evaluation context' })
  await expect(context).toContainText('Evaluation workspace · Representative synthetic dataset.')
  await expect(context).not.toContainText('confidential')
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(page.locator('.data-date:visible, .mobile-scenario-date:visible')).toHaveText(
      'Reference scenario date · Aug 18, 2025',
    )
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.getByRole('button', { name: 'Import assets', exact: true }).first().click()
  const upload = page.getByRole('button', { name: /Choose CSV or GeoJSON/ })
  await expect(upload).toHaveAccessibleDescription(/Use synthetic files only.*confidential/)
  await expect(page.getByRole('dialog').locator('.wf-notice')).toHaveCount(1)
})

test('leaving a resized map discards pending move events', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await page.locator('.geo-pin').first().waitFor()
  // Change the container size on the frame Leaflet measures it, then leave
  // before the debounced moveend event fires.
  await page.locator('.map-canvas').evaluate((host) => {
    requestAnimationFrame(() => {
      host.style.transition = 'none'
      host.style.height = '175px'
    })
    window.dispatchEvent(new Event('resize'))
    requestAnimationFrame(() => {
      host.style.height = ''
      document.querySelector<HTMLAnchorElement>('nav a[href="#forecast"]')!.click()
    })
  })
  await expect(page.locator('h1')).toHaveText('Stress forecast')
  await page.waitForTimeout(300) // Leaflet defers resize moveend by 200 ms.
  expect(errors).toEqual([])
})
