import { chromium } from 'playwright'
const b = await chromium.launch()
const p = await b.newPage({ viewport: { width: 1500, height: 1100 } })
const errs = []; p.on('pageerror', e => errs.push(e.message))
await p.goto('http://localhost:5173/?gameId=skq&team=1&boards=2&timer=0', { waitUntil: 'networkidle' })
await p.waitForTimeout(1000)
// click the Shadowlord (find its glyph). It's at board0 [9,8]. Use the unit name text.
async function clickUnitByName(name, ownerColor) {
  const c = await p.evaluate(({name}) => {
    const texts = [...document.querySelectorAll('.board-svg text')].filter(t => t.textContent && t.textContent.startsWith(name.slice(0,6)))
    if (!texts.length) return null
    const r = texts[0].getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2}
  }, {name})
  if (c) await p.mouse.click(c.x, c.y)
  return c
}
const sl = await clickUnitByName('Shadow')
await p.waitForTimeout(400)
const atkCount = await p.locator('.unit-glyph').count()  // not used
await p.screenshot({ path: '/tmp/win1.png' })
// the enemy necromancer should be highlighted as attackable (red outline). Click it.
const necClicked = await p.evaluate(() => {
  // find polygon with red attack-target stroke
  const polys = [...document.querySelectorAll('.board-svg polygon')].filter(pl => pl.getAttribute('stroke') === '#ff3b3b')
  if (!polys.length) return false
  const r = polys[0].getBoundingClientRect()
  const ev = new MouseEvent('click', {bubbles:true, clientX:r.x+r.width/2, clientY:r.y+r.height/2})
  polys[0].dispatchEvent(ev)
  return true
})
await p.waitForTimeout(700)
await p.screenshot({ path: '/tmp/win2.png' })
// read state
let st = await (await fetch('http://localhost:5173/api/games/skq?team=1&num_boards=2')).json()
console.log('after attack: board0 ended_reason =', st.boards[0].ended_reason, '| necClicked', necClicked)
// end turn
await p.locator('button.end-turn').click(); await p.waitForTimeout(800)
st = await (await fetch('http://localhost:5173/api/games/skq?team=1&num_boards=2')).json()
console.log('after end turn: vp =', st.vp, 'phase', st.phase, 'current_side', st.current_side)
console.log('board0 necro_choices for side2:', st.boards[0].necro_choices['2'] ? 'offered' : 'none')
await p.screenshot({ path: '/tmp/win3.png' })
console.log('errors:', errs.length?errs.join('\n'):'none')
await b.close()
