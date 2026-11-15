// 仪表盘截图与健康检查（方向 B）
import puppeteer from 'puppeteer-core'

const BASE = process.argv[2] || 'http://127.0.0.1:8637'
const OUT = process.argv[3] || '<工作区>/tmp/dashboard.png'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'

const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox'] })
const page = await browser.newPage()
await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 })
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
await page.goto(BASE + '/app/', { waitUntil: 'networkidle2', timeout: 30000 })
await new Promise((r) => setTimeout(r, 2000))

const info = await page.evaluate(() => ({
  hash: location.hash,
  cards: [...document.querySelectorAll('.card h3')].map((e) => e.textContent),
  stats: [...document.querySelectorAll('.stat')].map((e) => e.textContent.replace(/\s+/g, ' ').trim()),
  entries: [...document.querySelectorAll('.entry')].map((e) => e.textContent),
  overflowX: document.documentElement.scrollWidth > document.documentElement.clientWidth,
}))
await page.screenshot({ path: OUT, fullPage: true })
console.log(JSON.stringify({ ...info, consoleErrors: errors.slice(0, 5) }, null, 2))
await browser.close()
