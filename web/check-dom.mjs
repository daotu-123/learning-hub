import puppeteer from 'puppeteer-core'
const BASE = process.argv[2] || 'http://127.0.0.1:8637'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox'] })
const page = await browser.newPage()
await page.setViewport({ width: 390, height: 844 })
const logs = []
page.on('console', (m) => logs.push(m.type() + ': ' + m.text()))
page.on('pageerror', (e) => logs.push('pageerror: ' + e.message))
await page.goto(BASE + '/app/', { waitUntil: 'networkidle2', timeout: 30000 })
await new Promise((r) => setTimeout(r, 2500))
const d = await page.evaluate(() => ({
  hash: location.hash,
  navBtns: [...document.querySelectorAll('nav button')].map((b) => b.textContent.trim()),
  activeSections: [...document.querySelectorAll('section.view')].map((s) => s.id + ':' + (s.className.includes('active') ? 'on' : 'off')),
  bodyText: document.body.innerText.slice(0, 400),
  assetScripts: [...document.querySelectorAll('script[src]')].map((s) => s.getAttribute('src')),
}))
console.log(JSON.stringify({ ...d, logs: logs.slice(0, 10) }, null, 2))
await browser.close()
