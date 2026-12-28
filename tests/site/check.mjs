// Page checks over the DevTools protocol: sideways scroll, smallest text, outside requests, no JavaScript, reduced motion, phone sheet, fixed menu.
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pages, serve } from './serve.mjs';
// Pictures go to the folder OUT, by default a new temporary one. CHROME is the browser.
const out_dir = process.env.OUT ? resolve(process.env.OUT) : mkdtempSync(join(tmpdir(), 'site-'));
const site = await serve();
const port = 20000 + process.pid % 20000, profile = mkdtempSync(join(tmpdir(), 'chrome-'));
const chrome = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ['--headless=new', '--disable-gpu', '--hide-scrollbars', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1280,900', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, id = 0; const waiting = new Map(); const requests = [];
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; waiting.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => { const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400)); return r.result.value; };
const shot = async name => writeFileSync(join(out_dir, name + '.png'), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
const full = async name => { const h = await ev('document.documentElement.scrollHeight'), w = await ev('window.innerWidth');
  writeFileSync(join(out_dir, name + '.png'), Buffer.from((await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: w, height: Math.min(h, 5000), scale: w < 500 ? .5 : 1 } })).data, 'base64')); };
const out = []; let fails = 0;
const check = (name, ok, detail = '') => { out.push((ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  [' + detail + ']' : '')); if (!ok) fails++; };
const SMALL = `(function(){var min=99,who='';[].forEach.call(document.querySelectorAll('body *'),function(e){
  var own=[].some.call(e.childNodes,function(n){return n.nodeType===3&&n.nodeValue.trim()}); if(!own) return;
  var r=e.getBoundingClientRect(); if(!r.width||!r.height) return; var cs=getComputedStyle(e); if(cs.visibility==='hidden') return;
  var fs=parseFloat(cs.fontSize), svg=e.ownerSVGElement; if(svg){var vb=svg.viewBox.baseVal; if(vb&&vb.width) fs*=svg.getBoundingClientRect().width/vb.width;}
  if(fs<min){min=fs; who=(e.className&&e.className.baseVal!==undefined?e.className.baseVal:e.className)+' "'+e.textContent.trim().slice(0,24)+'"';}});
  return {min:Math.round(min*100)/100, who:who, sw:document.documentElement.scrollWidth, iw:window.innerWidth}})()`;
async function open(page, w, h, mobile) {
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile: !!mobile });
  await send('Emulation.setTouchEmulationEnabled', { enabled: !!mobile });
  await send('Page.navigate', { url: 'about:blank' });   // so that an address with # is a fresh load, not a jump inside the open page
  await send('Page.navigate', { url: site.url + page });
  // the evaluation can hit the page that is going away, so ask again until the new one is ready
  for (let i = 0; i < 60; i++) { await sleep(150);
    try { if (await ev(`document.readyState==='complete' && location.href===${JSON.stringify(site.url + page)} && document.fonts.status==='loaded'`)) break; } catch (e) {} }
  await sleep(300);
}
try {
  let target;
  for (let i = 0; i < 50 && !target; i++) { await sleep(200); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch (e) {} }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener('open', r));
  ws.addEventListener('message', m => { const d = JSON.parse(m.data);
    if (d.method === 'Network.requestWillBeSent') requests.push(d.params.request.url);
    if (d.id && waiting.has(d.id)) { const w = waiting.get(d.id); waiting.delete(d.id); d.error ? w.rej(new Error(d.error.message)) : w.res(d.result); } });
  await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
  for (const page of pages()) for (const [w, h, mobile] of [[1280, 900, false], [390, 844, true]]) {
    await open(page, w, h, mobile);
    if (process.env.OUT) await full(`${page.replace(/\W+/g, '-') || 'home'}${w}`);
    await ev(`(function(){var d=document.querySelector('.sq-how'); if(d) d.open=true; [].forEach.call(document.querySelectorAll('details'),function(x){x.open=true}); return 1})()`);
    const r = await ev(SMALL);
    check(`${page} at ${w}: no sideways scroll`, r.sw <= r.iw, `content ${r.sw}, window ${r.iw}`);
    check(`${page} at ${w}: smallest text at least 11 px`, r.min >= 10.95, r.min + ' px: ' + r.who);
  }
  const outside = requests.filter(u => !u.startsWith(site.url) && !u.startsWith('data:') && !u.startsWith('about:'));
  check('no outside requests', outside.length === 0, requests.length + ' requests, ' + outside.length + ' outside ' + outside.slice(0, 3).join(' '));
  // the fixed menu, at desktop and phone size
  for (const [w, h, mobile] of [[1280, 800, false], [390, 844, true]]) {
    await open('', w, h, mobile);
    const first = await ev(`(function(){var s=document.querySelector('a.sq').getBoundingClientRect(); return Math.round(s.top)})()`);
    if (!mobile) check('1280 x 800: the squares begin on the first screen', first < 800 - 26 * 7, 'first square at y ' + first);
    for (const b of ['harnesses', 'systems', 'types', 'tests']) {
      const p = await ev(`(function(){var a=document.querySelector('.menu .btn[data-b="${b}"]').getBoundingClientRect(); return {x:a.left+a.width/2,y:a.top+a.height/2}})()`);
      if (mobile) { await send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: p.x, y: p.y }] }); await send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); }
      else { await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: p.x, y: p.y }); await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: p.x, y: p.y, button: 'left', clickCount: 1 }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: p.x, y: p.y, button: 'left', clickCount: 1 }); }
      await sleep(1300);
      const r = await ev(`(function(){var h=document.getElementById('h-${b}').getBoundingClientRect(), m=document.querySelector('.mbar').getBoundingClientRect(), cur=document.querySelector('.menu .btn[aria-current]');
        return {top:Math.round(h.top), bottom:Math.round(h.bottom), bar:Math.round(m.bottom), barTop:Math.round(m.top), cur:cur?cur.getAttribute('data-b'):null, vh:window.innerHeight, three:[].every.call(document.querySelectorAll('.menu .btn[data-b]'),function(a){var q=a.getBoundingClientRect(); return q.top>=0&&q.bottom<=60&&q.left>=0&&q.right<=window.innerWidth})}})()`);
      check(`${w}: menu link "${b}" lands with its heading visible under the menu`, r.top >= r.bar && r.bottom < r.vh && r.barTop === 0, `heading ${r.top}..${r.bottom}, menu bottom ${r.bar}`);
      check(`${w}: "${b}" is marked as the current block`, r.cur === b, 'marked: ' + r.cur);
      if (mobile) check(`390: the four links stay fixed in one row`, r.three);
    }
    if (!mobile) {   // real wheel events: the mark follows the scroll
      await ev('window.scrollTo(0,0)'); await sleep(300);
      const seen = [];
      for (let i = 0; i < 60; i++) { await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 640, y: 400, deltaX: 0, deltaY: 120 }); await sleep(120);
        const cur = await ev(`(function(){var c=document.querySelector('.menu .btn[aria-current]'); return c?c.getAttribute('data-b'):'none'})()`); if (seen[seen.length - 1] !== cur) seen.push(cur); }
      check('wheel scrolling: the current mark goes tests, types, systems, harnesses', seen.join('>').endsWith('tests>types>systems>harnesses'), seen.join(' > '));
      // tiles lead to the problem pages
      const tiles = await ev(`[].map.call(document.querySelectorAll('.tilea'),function(a){return a.getAttribute('href')})`);
      await ev(`document.querySelector('.tilea').scrollIntoView({block:'center',behavior:'instant'})`); await sleep(300);
      const t = await ev(`(function(){var a=document.querySelector('.tilea').getBoundingClientRect(); return {x:a.left+a.width/2,y:a.top+30}})()`);
      await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: t.x, y: t.y }); await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: t.x, y: t.y, button: 'left', clickCount: 1 }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: t.x, y: t.y, button: 'left', clickCount: 1 });
      await sleep(900);
      const loc = await ev('location.pathname');
      check('a click on the drawing of the first tile opens its problem page', loc === '/' + tiles[0], loc);
      // a withdrawn page stays at its address and has no tile
      const gone = readFileSync(new URL('../../tracker/withdrawn.jsonl', import.meta.url), 'utf8').trim().split('\n').map(l => `problems/${JSON.parse(l).slug}/`);
      const problems = pages().filter(p => p.startsWith('problems/') && !gone.includes(p));
      check('one tile for every problem page', [...tiles].sort().join() === problems.join(), tiles.join(' '));
      await open('', w, h, mobile);
      const ids = ['paperclip-11978', 'hermes-77862', 'puppetmaster-332', 'puppetmaster-331', 'oh-my-hermes-3732', 'multica-12944', 'multica-7615'];
      const have = await ev(`${JSON.stringify(ids)}.filter(function(i){var e=document.getElementById(i); return e&&e.closest('#systems')&&e.querySelector('a.iss')})`);
      check('all seven finding anchors exist in the Systems block', have.length === 7, have.length + ' of 7');
      check('the old anchor of the withdrawn finding is still there', await ev(`!!document.querySelector('#systems #openworker-1074')`));
      await open('#paperclip-11978', w, h, mobile); await sleep(900);
      const a = await ev(`(function(){var e=document.getElementById('paperclip-11978').getBoundingClientRect(), m=document.querySelector('.mbar').getBoundingClientRect(); return {top:Math.round(e.top), bar:Math.round(m.bottom), vh:window.innerHeight}})()`);
      check('an old link to a finding lands on it, under the menu', a.top >= a.bar && a.top < a.vh, JSON.stringify(a));
      await shot('finding-anchor');
      for (const id of ['table', 'problems']) {
        await open('#' + id, w, h, mobile); await sleep(900);
        const o = await ev(`(function(){var e=document.querySelector('#${id} h2').getBoundingClientRect(), m=document.querySelector('.mbar').getBoundingClientRect(); return {top:Math.round(e.top), bar:Math.round(m.bottom), vh:window.innerHeight}})()`);
        check(`the old address #${id} lands on its block`, o.top >= o.bar && o.top < o.vh / 2, JSON.stringify(o));
      }
      await open('#by=system&round=2', w, h, mobile);
      const kept = await ev(`new Promise(function(res){document.querySelector('.menu .btn[data-b="types"]').click(); setTimeout(function(){res({by:document.querySelector('input[name="sq-by"]:checked').value, off:document.querySelectorAll('.sq-strip a.sq.off').length, hash:location.hash})},900)})`);
      check('a menu link keeps the grouping and the filter of the squares', kept.by === 'system' && kept.off > 0 && kept.hash === '#types', JSON.stringify(kept));
    }
  }
  for (const page of pages().filter(p => p)) {
    await open(page, 1280, 800, false);
    const hr = await ev(`[].map.call(document.querySelectorAll('.menu .btn[data-b]'),function(a){return a.getAttribute('href')}).join(' ')`);
    check(page + ': the menu leads to the blocks of the home page', hr === '../../#tests ../../#types ../../#systems ../../#harnesses', hr);
  }
  // phone: a tap opens a sheet at the bottom
  await open('', 390, 844, true);
  await ev(`document.querySelectorAll('a.sq')[30].scrollIntoView({block:'center',behavior:'instant'})`); await sleep(300); // the page scrolls smoothly: wait before measuring
  const p = await ev(`(function(){var s=document.querySelectorAll('a.sq')[30]; var r=s.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2,i:s.getAttribute('data-i')}})()`);
  await send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: p.x, y: p.y }] });
  await send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(300);
  let s = await ev(`(function(){var c=document.querySelector('.sq-card'), q=document.querySelector('a.sq.on'); if(!c) return null; var r=c.getBoundingClientRect(), a=q.getBoundingClientRect();
     return {pos:getComputedStyle(c).position, bottom:Math.round(window.innerHeight-r.bottom), left:Math.round(r.left), w:Math.round(r.width), top:Math.round(r.top), sqBottom:Math.round(a.bottom), on:q.getAttribute('data-i')}})()`);
  const bar = await ev(`Math.round(document.querySelector('.mbar').getBoundingClientRect().bottom)`);
  const sheetBottom = s ? 844 - s.bottom : 0;
  check('phone: a tap opens the card as a sheet at the bottom, or at the top for a square in the lower half', !!s && s.pos === 'fixed' && s.w >= 360 && s.on === p.i && (s.bottom <= 12 || s.top <= bar + 12), JSON.stringify(s));
  check('phone: the sheet does not cover its square', !!s && (s.top >= s.sqBottom || sheetBottom <= s.sqBottom - 26), s ? `sheet ${s.top}..${sheetBottom}, square bottom ${s.sqBottom}` : '');
  check('phone: the sheet is not under the fixed menu', !!s && s.top >= bar, s ? `sheet top ${s.top}, menu bottom ${bar}` : '');
  await shot('phone-sheet');
  // no JavaScript
  await send('Emulation.setScriptExecutionDisabled', { value: true });
  for (const [w, h, mobile] of [[1280, 900, false], [390, 844, true]]) {
    await open('', w, h, mobile); await shot('nojs-' + w);
  }
  await send('Emulation.setScriptExecutionDisabled', { value: false });
  // what the page is before its script runs = what a reader without JavaScript gets: read it from the source text
  // reduced motion
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await open('', 1280, 900, false);
  const rm = await ev(`(function(){var r=document.querySelector('.sq-top input[value="system"]')||document.querySelectorAll('.sq-top input[type=radio]')[1]; r.click();
     return new Promise(function(res){requestAnimationFrame(function(){res({n:document.getAnimations().length, groups:document.querySelectorAll('.sq-g').length})})})})()`);
  check('reduced motion: regrouping runs no animation', rm.n === 0, JSON.stringify(rm));
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
  await open('', 1280, 900, false);
  const mo = await ev(`(function(){var r=document.querySelectorAll('.sq-top input[type=radio]')[1]; r.click();
     return new Promise(function(res){requestAnimationFrame(function(){res({n:document.getAnimations().length})})})})()`);
  out.push('     (with motion allowed the same click runs ' + mo.n + ' animations)');
} catch (e) { out.push('ERROR ' + e.message); fails++; }
finally { try { ws && ws.close(); } catch (e) {} chrome.kill(); site.close(); await sleep(400); rmSync(profile, { recursive: true, force: true }); }
out.push(fails ? fails + ' FAILED' : 'ALL PASS');
console.log(out.join('\n'));
process.exit(fails ? 1 : 0);
