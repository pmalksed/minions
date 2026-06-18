import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 1500, height: 1000 } })
const errs = []
p.on('pageerror', e => errs.push('PAGEERR: '+e.message))
await p.goto('http://localhost:5173/?gameId=e2e&team=1&boards=1', { waitUntil: 'networkidle' })
await p.waitForTimeout(1000)
// try each yellow unit until one yields move highlights
const centers = await p.evaluate(() => {
  return [...document.querySelectorAll('.board-svg polygon')]
    .filter(pl => pl.getAttribute('fill') === '#d9b43a')
    .map(pl => { const r = pl.getBoundingClientRect(); return { x: r.x+r.width/2, y: r.y+r.height/2 } })
})
let moved = false
for (const c of centers) {
  await p.mouse.click(c.x, c.y); await p.waitForTimeout(250)
  const n = await p.locator('.hl-move').count()
  if (n > 0) {
    await p.screenshot({ path: '/tmp/sel2.png' })
    await p.locator('.hl-move').first().click(); await p.waitForTimeout(600)
    moved = true
    console.log('moved a unit with', n, 'options')
    break
  }
}
await p.screenshot({ path: '/tmp/moved.png' })
console.log('moved:', moved, '| ERRORS:', errs.length?errs.join('\n'):'none')
await b.close()
