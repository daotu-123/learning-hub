// 验证：仅本机模式下打开 SPA 不应被送到登录页
import puppeteer from 'puppeteer-core'

const BASE = process.argv[2] || 'http://127.0.0.1:8637'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'

const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox'] })
const page = await browser.newPage()
await page.setViewport({ width: 390, height: 844 })
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
await page.goto(BASE + '/app/', { waitUntil: 'networkidle2', timeout: 30000 })
await new Promise((r) => setTimeout(r, 1500))
const hash = await page.evaluate(() => location.hash)
const hasLoginInput = await page.evaluate(() => !!document.querySelector('input[name="password"]'))
const title = await page.title()

console.log(JSON.stringify({ hash, hasLoginInput, title, consoleErrors: errors.slice(0, 5) }, null, 2))
await browser.close()
