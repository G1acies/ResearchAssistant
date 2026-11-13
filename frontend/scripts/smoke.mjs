import { existsSync } from 'node:fs'
import { chromium } from 'playwright-core'

const chromeCandidates = [
  process.env.CHROME_PATH,
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/usr/bin/google-chrome',
  '/snap/bin/chromium',
].filter(Boolean)
const executablePath = chromeCandidates.find((candidate) => existsSync(candidate)) ?? chromeCandidates[0]
const baseUrl = process.env.APP_URL || 'http://127.0.0.1:5173'
const screenshotDir = process.env.SCREENSHOT_DIR || '/tmp'

const browser = await chromium.launch({
  executablePath,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu'],
})

const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } })
const errors = []
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(message.text())
})

try {
  await page.goto(baseUrl, { waitUntil: 'networkidle' })
  await page.getByText('ResearchAssistant').first().waitFor()
  await page.getByRole('button', { name: /新建会话/ }).first().waitFor()
  await page.screenshot({ path: `${screenshotDir}/ra-home.png` })

  await page.getByRole('button', { name: '设置', exact: true }).click()
  await page.getByText('模型 Provider').first().waitFor()
  await page.screenshot({ path: `${screenshotDir}/ra-settings.png` })

  console.log(
    JSON.stringify(
      {
        ok: true,
        url: page.url(),
        consoleErrors: errors,
      },
      null,
      2,
    ),
  )
} finally {
  await browser.close()
}
