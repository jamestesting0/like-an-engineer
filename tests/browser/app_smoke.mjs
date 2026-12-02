// Drives the real web app in headless Chrome over the DevTools protocol: every route renders, without script
// errors or leaked "undefined"; optional screenshots. Usage:
//   node app_smoke.mjs <login-url> <routes.json> [screenshot-dir] [width] [theme]
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [login, routesFile, shots, width = '1440', theme = 'light'] = process.argv.slice(2);
const routes = JSON.parse(readFileSync(routesFile, 'utf8'));
const CHROME = process.env.CHROME || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
if (!CHROME) { console.log('SKIP no Chrome'); process.exit(0); }
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), 'lae-chrome-'))}`,
  '--no-first-run', ...(process.platform === 'linux' ? ['--no-sandbox'] : []), '--no-default-browser-check', `--window-size=${width},1100`, 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let target;
for (let i = 0; i < 300 && !target; i++) {  // CI machines can take many seconds to start Chrome
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); } catch { await sleep(100); }
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let seq = 0; const pending = new Map(); const errors = [];
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map(a => a.value ?? a.description).join(' '));
});
const send = (method, params = {}) => new Promise(r => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const evaluate = async expr => (await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }] });
// Headless windows have a minimum width; phone widths need device emulation.
await send('Emulation.setDeviceMetricsOverride', { width: Number(width), height: 1100, deviceScaleFactor: 1, mobile: Number(width) < 700 });
await send('Page.navigate', { url: login });
for (let i = 0; i < 300; i++) { await sleep(100); if (await evaluate(`typeof D !== 'undefined' && D !== null && !!document.querySelector('#main h1')`)) break; }
let fail = 0;
for (const route of routes) {
  errors.length = 0;
  await evaluate(`location.hash = ${JSON.stringify(route)}`);
  await sleep(150);
  const r = await evaluate(`(() => { const m = document.getElementById('main'), t = m.innerText;
    return { h1: !!m.querySelector('h1'), len: t.trim().length, bad: (t.match(/\\b(undefined|NaN|null|invalid-id|\\[object Object\\])\\b/) || [])[0] || '',
      notFound: t.includes('Page not found'), overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      diagram: [...m.querySelectorAll('.flowwrap svg')].flatMap(svg => {
        // Every flow box lies inside the diagram, and no arrow runs through a box (it would seem to lead there).
        const W = +svg.getAttribute('width'), H = +svg.getAttribute('height'), out = [];
        const boxes = [...svg.querySelectorAll('.fstep rect')].map(b => ['x', 'y', 'width', 'height'].map(k => +b.getAttribute(k)));
        for (const [x, y, w, h] of boxes) if (x < 0 || y < 0 || x + w > W || y + h > H) out.push('box outside the diagram at ' + x + ',' + y);
        for (const path of svg.querySelectorAll('path.edge')) {
          const pts = path.getAttribute('d').slice(1).split(' L').map(p => p.trim().split(/\\s+/).map(Number));
          for (let k = 1; k < pts.length; k++) for (const [x, y, w, h] of boxes) {
            const [[ax, ay], [bx, by]] = [pts[k - 1], pts[k]];
            if (Math.max(ax, bx) > x + 1 && Math.min(ax, bx) < x + w - 1 && Math.max(ay, by) > y + 1 && Math.min(ay, by) < y + h - 1)
              out.push('an arrow runs through the box at ' + x + ',' + y);
          }
        }
        return out; }) }; })()`);
  const ok = r && r.h1 && r.len > 20 && !r.bad && !r.notFound && !r.overflow && !r.diagram.length && !errors.length;
  if (!ok) fail++;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${route}${ok ? '' : ' :: ' + JSON.stringify({ ...r, errors })}`);
  if (shots) {
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    writeFileSync(join(shots, `${route.replace(/[#/]+/g, '_').replace(/^_/, '') || 'home'}-${width}-${theme}.png`), Buffer.from(shot.result.data, 'base64'));
  }
}
console.log(`DONE ${routes.length - fail} pass, ${fail} fail`);
ws.close(); chrome.kill();
process.exit(fail ? 1 : 0);
