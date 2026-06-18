import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 1500, height: 1000 } })
const reqs404 = []
p.on('response', r => { if (r.status() === 404) reqs404.push(r.url()) })
const errs = []
p.on('pageerror', e => errs.push(e.message))
await p.goto('http://localhost:5173/?gameId=qa&team=1&boards=1&timer=0', { waitUntil: 'networkidle' })
await p.waitForTimeout(1000)
// hover a zombie to trigger tooltip (would 404 before)
const c = await p.evaluate(() => {
  const pl = [...document.querySelectorAll('.board-svg polygon')].find(x => x.getAttribute('fill')==='#d9b43a')
  const r = pl.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2}
})
await p.mouse.move(c.x, c.y); await p.waitForTimeout(600)
const timerText = await p.locator('.stat-chip.timer').textContent()
await p.screenshot({ path: '/tmp/qa.png' })
console.log('timer chip:', timerText)
console.log('404s:', reqs404.length ? reqs404.join('\n') : 'none')
console.log('errors:', errs.length ? errs.join('\n') : 'none')
await b.close()
