// Headless browser smoke test: captures console errors, renders a frame and
// reports renderer/scene stats. Usage:
//   node tools/check_viewer.mjs 'http://127.0.0.1:8123/frontend/vizu-viewer.html?house=karnataka-standard'
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const url = process.argv[2] || 'http://127.0.0.1:8123/frontend/vizu-viewer.html?house=apartment-4a';
const port = 9333 + Math.floor(Math.random() * 300);
const profile = mkdtempSync(join(tmpdir(), 'vizu-chrome-'));
const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
  '--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader',
  `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--window-size=1280,800', 'about:blank',
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function connect() {
  for (let i = 0; i < 80; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const targets = await res.json();
        const page = targets.find(t => t.type === 'page');
        if (page) return page.webSocketDebuggerUrl;
      }
    } catch {}
    await sleep(150);
  }
  throw new Error('Chrome DevTools did not start');
}

const wsUrl = await connect();
const ws = new WebSocket(wsUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
let seq = 0;
const waiting = new Map();
const logs = [];
ws.onmessage = ev => {
  const msg = JSON.parse(ev.data);
  if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); }
  if (msg.method === 'Runtime.consoleAPICalled') {
    const text = (msg.params.args || []).map(a => a.value ?? a.description ?? '').join(' ');
    if (['error', 'warning', 'info'].includes(msg.params.type)) logs.push(`${msg.params.type}: ${text}`);
  }
  if (msg.method === 'Runtime.exceptionThrown') logs.push(`exception: ${msg.params.exceptionDetails.text} ${msg.params.exceptionDetails.exception?.description || ''}`);
};
function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise(resolve => waiting.set(id, resolve));
}
await send('Runtime.enable');
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url });
await sleep(Number(process.env.WAIT_MS || 9000));
const expr = `(() => {
  const h = window.__house, v = window.__vizu;
  if (!h) return { ok: false, reason: 'engine did not start' };
  let meshes=0, lights=0, tris=0, materials=new Set(), roofTiles=0, instanced=0, textured=0, pbr=0;
  h.scene.traverse(o => {
    if (o.isMesh) {
      meshes++;
      const nm = o.material?.name || 'unnamed';
      materials.add(nm);
      if (nm.startsWith('vizu:')) pbr++;
      if (o.material?.map) textured++;
      if (o.userData?.isRoofTiles) roofTiles += o.count || 1;
      if (o.isInstancedMesh) instanced += o.count || 1;
      const g=o.geometry; if (g?.index) tris+=g.index.count/3; else if (g?.attributes?.position) tris+=g.attributes.position.count/3;
    }
    if (o.isLight) lights++;
  });
  const fg = h.scene.children.find(c => c.type === 'Group' && c.children.some(k => k.userData?.item));
  return { ok: true, canvas: !!h.renderer?.domElement, meshes, lights, tris: Math.round(tris),
    roofTiles, instanced, textured, pbr, furniture: fg?.children.filter(c=>c.userData?.item).length || 0,
    materials: [...materials].length, calls: h.renderer.info.render.calls,
    shadowMap: [...h.scene.children].filter(o=>o.isDirectionalLight).map(o=>o.shadow.mapSize.x),
    quality: v?.quality, hud: document.getElementById('stats')?.textContent,
    env: !!h.scene.environment, textureMaps: h.scene.children.length };
})()`;
const result = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
console.log(JSON.stringify({ url, result: result.result?.result?.value ?? result, errors: logs }, null, 2));
await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false }).then(r => {
  if (r.result?.data) {
    const path = process.env.SHOT_PATH || '/tmp/opencode/vizu-check.png';
    writeFileSync(path, Buffer.from(r.result.data, 'base64'));
    console.log('screenshot:', path);
  }
}).catch(() => {});
ws.close();
chrome.kill('SIGKILL');
