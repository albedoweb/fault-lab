// Real mouse test over the Chrome DevTools protocol (Input.dispatchMouseEvent in small steps).
//   node tests/site/mouse.mjs            (starts and stops its own headless Chrome)
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pages, serve } from './serve.mjs';
// Pictures go to the folder OUT, by default a new temporary one. CHROME is the browser.
const out_dir = process.env.OUT ? resolve(process.env.OUT) : mkdtempSync(join(tmpdir(), 'site-'));
const site = await serve();
const port = 20000 + process.pid % 20000, profile = mkdtempSync(join(tmpdir(), 'chrome-'));
const chrome = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ['--headless=new', '--disable-gpu', '--hide-scrollbars', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
   '--window-size=1280,900', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, id = 0; const waiting = new Map();
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; waiting.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => { const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails)); return r.result.value; };
let mx = 5, my = 5;
async function moveTo(x, y, each) { // many small steps, about 3 px each
  const n = Math.max(2, Math.ceil(Math.hypot(x - mx, y - my) / 3)), sx = mx, sy = my;
  for (let i = 1; i <= n; i++) { mx = sx + (x - sx) * i / n; my = sy + (y - sy) * i / n;
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: mx, y: my, button: 'none' }); if (each) await each(); }
}
async function click() {
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: mx, y: my, button: 'left', clickCount: 1 });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: mx, y: my, button: 'left', clickCount: 1 });
}
const key = async k => { for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code: k, windowsVirtualKeyCode: k === 'Escape' ? 27 : k === 'Enter' ? 13 : 39 }); };
const state = () => ev(`(function(){var c=document.querySelector('.sq-card'),t=document.querySelector('.sq-tip'),on=document.querySelector('a.sq.on');
  var e=document.elementFromPoint(${mx},${my}); var s=e&&e.closest?e.closest('a.sq'):null;
  return {card:c?c.innerText.replace(/\\s+/g,' '):null, on:on?on.getAttribute('data-i'):null, tip:t?t.textContent:null, over:s?s.getAttribute('data-i'):null,
          inCard:!!(c&&e&&c.contains(e)), focus:document.activeElement&&document.activeElement.getAttribute?document.activeElement.getAttribute('data-i'):null}})()`);
const rect = sel => ev(`(function(){var e=document.querySelector(${JSON.stringify(sel)}); if(!e) return null; var r=e.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2,l:r.left,t:r.top,r:r.right,b:r.bottom}})()`);
const out = []; let fails = 0;
const check = (name, ok, detail = '') => { out.push((ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  [' + detail + ']' : '')); if (!ok) fails++; };
try {
  let target;
  for (let i = 0; i < 50 && !target; i++) { await sleep(200); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch (e) {} }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener('open', r));
  ws.addEventListener('message', m => { const d = JSON.parse(m.data); if (d.id && waiting.has(d.id)) { const w = waiting.get(d.id); waiting.delete(d.id); d.error ? w.rej(new Error(d.error.message)) : w.res(d.result); } });
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: site.url });
  await sleep(1200);
  // links must not leave the page during the test; remember what was clicked
  await ev(`window.__clicked=null; document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.sq-card a'); if(a){e.preventDefault(); window.__clicked=a.getAttribute('href');}},true); 1`);
  // scroll the page with the wheel first, so that the fixed menu lies over the top of the page and the strip sits close under it
  await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 640, y: 500, deltaX: 0, deltaY: 170 }); await sleep(700);
  const scrolled = await ev('Math.round(window.scrollY)');
  check('the page is scrolled for this test', scrolled > 100, 'scrollY ' + scrolled);
  // a square in the middle of the strip: 4th row, 7th column of the widest group, with three runs
  const pick = await ev(`(function(){var g=[].slice.call(document.querySelectorAll('.sq-g')).sort(function(a,b){return b.querySelectorAll('a.sq').length-a.querySelectorAll('a.sq').length})[0];
     var s=g.querySelectorAll('a.sq'); return s[6*7+3].getAttribute('data-i')})()`);
  const sq = await rect(`a.sq[data-i="${pick}"]`);
  await moveTo(sq.x, sq.y); await click(); await sleep(150);
  let st = await state();
  const card0 = st.card;
  check('click opens the card and marks the square', !!st.card && st.on === pick, 'square ' + pick);
  const cardR = await rect('.sq-card');
  const barB = await ev(`document.querySelector('.mbar').getBoundingClientRect().bottom`);
  check('the card is not under the fixed menu', cardR.t >= barB, `card top ${Math.round(cardR.t)}, menu bottom ${Math.round(barB)}`);
  check('the card does not cover its own square', cardR.t >= sq.b || cardR.b <= sq.t || cardR.l >= sq.r || cardR.r <= sq.l, `card top ${Math.round(cardR.t)}, square bottom ${Math.round(sq.b)}`);
  // the path: along the row over other squares, then down into the card and on to a run link
  const seen = new Set(), tips = new Set(); let same = true, steps = 0;
  const each = async () => { const s = await state(); steps++; if (s.card !== card0 || s.on !== pick) same = false; if (s.over && s.over !== pick) { seen.add(s.over); if (s.tip) tips.add(s.over + ':' + s.tip); } };
  await moveTo(sq.x - 26 * 5.5, sq.y - 26, each);       // up one row and left over six squares
  await moveTo(sq.x - 26 * 5.5, sq.y, each);
  await moveTo(sq.x - 26 * 4, sq.y + 8, each);
  const link = await rect('.sq-card .runs a');
  await moveTo(link.x, link.y, each);
  st = await state();
  check('the path crossed at least five other squares', seen.size >= 5, seen.size + ' squares, ' + steps + ' mouse steps');
  check('each crossed square showed its name tag', tips.size === seen.size, tips.size + ' tags');
  check('the card stayed the same all the way', same && st.card === card0);
  check('the cursor arrived inside the card', st.inCard);
  await click(); await sleep(100);
  const clicked = await ev('window.__clicked');
  check('the click landed on a run link', !!clicked && /github\.com\/albedoweb\/fault-lab/.test(clicked), clicked || 'nothing');
  st = await state(); check('the card is still open after that click', st.card === card0);
  writeFileSync(join(out_dir, 'mouse-card.png'), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  // click on another square: the card changes to it
  const other = await rect(`a.sq[data-i="${[...seen][0]}"]`);
  await moveTo(other.x, other.y); await click(); await sleep(120);
  st = await state(); check('a click on another square moves the card there', st.on === [...seen][0] && st.card !== card0);
  // Esc closes and the focus returns to the square
  await key('Escape'); await sleep(80); st = await state();
  check('Esc closes the card, focus is on the square', st.card === null && st.focus === [...seen][0], 'focus on ' + st.focus);
  // click on the same square closes
  await click(); await sleep(80); st = await state(); const wasOpen = !!st.card;
  await click(); await sleep(80); st = await state();
  check('a second click on the same square closes it', wasOpen && st.card === null && st.focus === [...seen][0]);
  // the cross closes
  await click(); await sleep(80); const cx = await rect('.sq-card .c-x'); await moveTo(cx.x, cx.y); await click(); await sleep(80); st = await state();
  check('the cross closes it, focus is on the square', st.card === null && st.focus === [...seen][0]);
  // click outside closes
  await moveTo(other.x, other.y); await click(); await sleep(80); await moveTo(640, 60); await click(); await sleep(80); st = await state();
  check('a click outside closes it', st.card === null);
  // Enter opens, arrow keys move the focus
  await moveTo(other.x, other.y); await click(); await sleep(60); await click(); await sleep(60); // focus the square, card closed
  await key('ArrowRight'); await sleep(60); const f1 = (await state()).focus;
  await key('Enter'); await sleep(100); st = await state();
  check('arrow key moves the focus, Enter opens the card', f1 !== [...seen][0] && st.on === f1 && !!st.card, 'focus ' + f1);
  await key('Escape'); await sleep(60);
  // hover ten squares in a row: ten name tags
  const row = await ev(`(function(){var g=[].slice.call(document.querySelectorAll('.sq-g')).sort(function(a,b){return b.querySelectorAll('a.sq').length-a.querySelectorAll('a.sq').length})[0];
     var s=[].slice.call(g.querySelectorAll('a.sq')), o=[]; for(var c=0;c<10;c++){var r=s[c*7+2].getBoundingClientRect(); o.push({i:s[c*7+2].getAttribute('data-i'),x:r.left+r.width/2,y:r.top+r.height/2});} return o})()`);
  const tags = []; let cardSeen = false;
  await moveTo(row[0].x - 40, row[0].y);
  for (const p of row) { await moveTo(p.x, p.y); await sleep(30); const s = await state(); if (s.card) cardSeen = true;
    const tr = await rect('.sq-tip'); tags.push({ i: p.i, over: s.over, tip: s.tip, x: tr ? Math.round(tr.x) : null }); }
  writeFileSync(join(out_dir, 'mouse-tag.png'), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  check('ten squares in a row: a name tag at each', tags.every(t => t.tip && t.over === t.i), tags.filter(t => t.tip).length + ' tags');
  check('the tag moved with the cursor each time', new Set(tags.map(t => t.x)).size === 10, new Set(tags.map(t => t.x)).size + ' places');
  check('hover alone never opened a card', !cardSeen);
  out.push('     texts: ' + new Set(tags.map(t => t.tip)).size + ' different of 10'); tags.forEach(t => out.push('       ' + t.tip));
} catch (e) { out.push('ERROR ' + e.message); fails++; }
finally { try { ws && ws.close(); } catch (e) {} chrome.kill(); site.close(); await sleep(400); rmSync(profile, { recursive: true, force: true }); }
out.push(fails ? fails + ' FAILED' : 'ALL PASS');
console.log(out.join('\n'));
process.exit(fails ? 1 : 0);
