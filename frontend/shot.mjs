import { chromium } from 'playwright'
const url = process.argv[2] || 'http://localhost:5173/?gameId=demo&team=1'
const out = process.argv[3] || '/tmp/shot.png'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 1600, height: 1000 } })
const errs = []
p.on('console', m => { if (m.type()==='error') errs.push(m.text()) })
p.on('pageerror', e => errs.push('PAGEERR: '+e.message))
await p.goto(url, { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
await p.screenshot({ path: out, fullPage: true })
console.log('ERRORS:', errs.length ? errs.join('\n') : 'none')
await b.close()
