import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 1400, height: 6000 } })
const errs=[]; p.on('pageerror',e=>errs.push(e.message))
await p.goto('http://localhost:5173/?gameId=special&team=1&boards=10&timer=0', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
// screenshot just the Chaos Diamond board cell
const cells = p.locator('.board-cell')
const n = await cells.count()
console.log('board cells:', n)
// find the cell containing 'Chaos Diamond'
for (let i=0;i<n;i++){
  const t = await cells.nth(i).locator('.board-title').textContent()
  if (t && t.includes('Chaos')) { await cells.nth(i).screenshot({path:'/tmp/chaos.png'}); console.log('shot Chaos at',i); break }
}
console.log('errors:', errs.length?errs.join('\n'):'none')
await b.close()
