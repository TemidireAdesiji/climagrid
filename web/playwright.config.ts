import { defineConfig } from '@playwright/test'
import { delimiter, resolve } from 'node:path'

const port = Number(process.env.CLIMAGRID_E2E_PORT || 39171)
const baseURL = `http://127.0.0.1:${port}`
const venvBin = resolve('..', '.venv', process.platform === 'win32' ? 'Scripts' : 'bin')

export default defineConfig({
  testDir: './e2e',
  reporter: 'list',
  timeout: 45_000,
  workers: 2,
  use: {
    baseURL,
    browserName: 'chromium',
    viewport: { width: 1440, height: 960 },
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: 'npm run build && python e2e/serve.py',
      env: {
        PATH: [venvBin, process.env.PATH].join(delimiter),
        CLIMAGRID_E2E_PORT: String(port),
      },
      url: baseURL + '/api/health',
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: 'python e2e/workstation.py',
      env: {
        PATH: [venvBin, process.env.PATH].join(delimiter),
        PYTHONPATH: resolve('..'),
        CLIMAGRID_E2E_PORT: String(port),
      },
      url: 'http://127.0.0.1:' + (port + 1) + '/api/health',
      timeout: 120000,
    },
  ],
})
