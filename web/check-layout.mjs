// 验收：底部导航固定 / 顶部导航 4+更多 / 复习列表内部滚动
import puppeteer from 'puppeteer-core'

const BASE = process.argv[2] || 'http://127.0.0.1:8637'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'

const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox'] })
const page = await browser.newPage()
await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 })
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })

async function navState() {
  return page.evaluate(() => {
    const nav = document.querySelector('.shell-nav')
    const r = nav?.getBoundingClientRect()
    const cs = nav ? getComputedStyle(nav) : null
    return {
      hash: location.hash,
      navPosition: cs?.position,
      navBottom: r ? Math.round(window.innerHeight - r.bottom) : null,
      navHeight: r ? Math.round(r.height) : null,
      primaryNav: [...document.querySelectorAll('.nav button')].map((b) => b.textContent.trim()),
      moreVisible: !!document.querySelector('.more-sheet'),
    }
  })
}

await page.goto(BASE + '/app/', { waitUntil: 'networkidle2', timeout: 30000 })
await new Promise((r) => setTimeout(r, 1500))
console.log('— 概览 —')
console.log(JSON.stringify(await navState(), null, 2))

// 打开「更多」
await page.click('.more-btn')
await new Promise((r) => setTimeout(r, 300))
const more = await page.evaluate(() => [...document.querySelectorAll('.more-item')].map((b) => b.textContent.trim()))
console.log('更多面板:', JSON.stringify(more))

// 切到复习视图，检查滚动容器
await page.evaluate(() => { location.hash = '#/hub/review' })
await new Promise((r) => setTimeout(r, 1800))
const review = await page.evaluate(() => {
  const areas = [...document.querySelectorAll('.scroll-area')]
  return {
    hash: location.hash,
    scrollAreas: areas.map((a) => ({
      clientH: Math.round(a.clientHeight),
      scrollH: Math.round(a.scrollHeight),
      scrollable: a.scrollHeight > a.clientHeight + 4,
      overflowY: getComputedStyle(a).overflowY,
    })),
    pageOverflowX: document.documentElement.scrollWidth > document.documentElement.clientWidth,
  }
})
console.log('— 复习 —')
console.log(JSON.stringify(review, null, 2))
await page.screenshot({ path: '<工作区>/tmp/review.png', fullPage: false })
console.log('consoleErrors:', JSON.stringify(errors.slice(0, 5)))
await browser.close()
