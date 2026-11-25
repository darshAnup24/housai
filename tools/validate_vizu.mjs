// End-to-end validation for the enhanced VIZU viewer.
// Checks geometry, PBR materials, HDRI lighting, quality presets, camera presets,
// first-person movement/collision, WebGL capability, and the original viewer API.
//
// Usage:
//   python3 -m http.server 8123 --bind 127.0.0.1 &
//   node tools/validate_vizu.mjs
// Optional: BASE_URL=http://127.0.0.1:8123 VALIDATION_SHOT=docs/screenshots/final.png
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8123';
const port = 9400 + Math.floor(Math.random() * 300);
const profile = mkdtempSync(join(tmpdir(), 'vizu-validate-'));
const chrome = spawn('google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-dev-shm-usage',
  '--enable-unsafe-swiftshader', '--use-gl=angle', '--use-angle=swiftshader',
  `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--window-size=1280,800', 'about:blank',
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));
let wsUrl = null;
for (let i = 0; i < 100 && !wsUrl; i++) {
  try {
    const res = await fetch(`http://127.0.0.1:${port}/json/list`);
    if (res.ok) wsUrl = (await res.json()).find(t => t.type === 'page')?.webSocketDebuggerUrl || null;
  } catch {}
  if (!wsUrl) await sleep(120);
}
if (!wsUrl) { chrome.kill('SIGKILL'); throw new Error('Chrome DevTools did not start'); }

const ws = new WebSocket(wsUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
let seq = 0;
const pending = new Map();
let logs = [];
ws.onmessage = ev => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  if (msg.method === 'Runtime.consoleAPICalled') {
    const text = (msg.params.args || []).map(a => a.value ?? a.description ?? '').join(' ');
    logs.push({ type: msg.params.type, text });
  }
  if (msg.method === 'Runtime.exceptionThrown') logs.push({ type: 'exception', text: msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text });
};
function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise(resolve => pending.set(id, resolve));
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
  return r.result?.result?.value;
}
async function waitFor(expression, timeout = 45000) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    if (await evaluate(`(() => { try { return Boolean(${expression}); } catch { return false; } })()`)) return true;
    await sleep(250);
  }
  throw new Error(`Timed out waiting for ${expression}`);
}
async function navigate(path) {
  logs = [];
  await send('Page.navigate', { url: `${BASE}${path}` });
}
async function capture(path) {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  if (r.result?.data && path) writeFileSync(path, Buffer.from(r.result.data, 'base64'));
}
function assert(cond, message) { if (!cond) throw new Error(message); }

const checks = [];
async function check(name, fn) {
  try {
    const detail = await fn();
    checks.push({ name, ok: true, detail });
    console.log(`PASS  ${name}${detail ? ' — ' + JSON.stringify(detail) : ''}`);
  } catch (e) {
    checks.push({ name, ok: false, error: e.message });
    console.error(`FAIL  ${name} — ${e.message}`);
  }
}
const consoleProblems = () => logs.filter(l => ['error', 'warning', 'exception'].includes(l.type));

await send('Runtime.enable');
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });

try {
  // ---------- Enhanced viewer, standard Karnataka test house ----------
  await navigate('/frontend/vizu-viewer.html?house=karnataka-standard');
  await waitFor('window.__vizu && window.__house && window.__vizu.assetStats.placed > 0', 60000);

  await check('standard house renders real geometry', async () => {
    const d = await evaluate(`(() => {
      const h = window.__house;
      let meshes=0, pbr=0, maps=0, normalMapped=0, instanced=0, roof=0;
      h.scene.traverse(o => {
        if (!o.isMesh) return;
        meshes++;
        if (o.isInstancedMesh) instanced += o.count || 1;
        if (o.userData?.isRoofTiles) roof += o.count || 1;
        const m = o.material;
        if (m?.name?.startsWith('vizu:')) pbr++;
        if (m?.map) maps++;
        if (m?.normalMap) normalMapped++;
      });
      const fg = h.scene.children.find(c => c.isGroup && c.children.some(k => k.userData?.item));
      return { meshes, pbr, maps, normalMapped, instanced, roof,
        furniture: fg?.children.filter(c => c.userData?.item).length || 0,
        lights: (() => { let n=0; h.scene.traverse(o => { if (o.isLight) n++; }); return n; })(),
        env: !!h.scene.environment, calls: h.renderer.info.render.calls };
    })()`);
    assert(d.meshes > 600 && d.roof > 2000 && d.furniture >= 20 && d.lights >= 10, 'missing geometry/furniture/lights');
    assert(d.pbr > 300 && d.normalMapped > 100 && d.env, 'PBR/HDRI materials missing');
    return d;
  });

  await check('GLB assets loaded as real instanced meshes', async () => {
    const d = await evaluate(`(() => {
      const s = window.__vizu.assetStats;
      let assets=0;
      window.__house.scene.traverse(o => { if (o.userData?.isInstancedAsset) assets += o.count || 1; });
      return { placed: s.placed, failed: s.failed, groups: s.groups, assetInstances: assets };
    })()`);
    assert(d.placed >= 10 && d.failed === 0 && d.assetInstances >= 10, 'optional GLB pipeline did not place assets');
    return d;
  });

  await check('lighting presets change sun and interior lights', async () => {
    const d = await evaluate(`(async () => {
      const v = window.__vizu, h = window.__house;
      const read = () => {
        let sun=null, interior=0, ceiling=0;
        h.scene.traverse(o => {
          if (o.userData?.vizuSun) sun = { color: o.color.getHexString(), intensity: o.intensity };
          if (o.userData?.vizuInterior) { interior += o.intensity; ceiling++; }
        });
        return { sun, interior, ceiling, mode: v.lighting?.mode };
      };
      v.setLightingMode('warm'); await new Promise(r => setTimeout(r, 150)); const warm = read();
      v.setLightingMode('night'); await new Promise(r => setTimeout(r, 150)); const night = read();
      v.setLightingMode('day'); await new Promise(r => setTimeout(r, 150)); const day = read();
      return { warm, night, day };
    })()`);
    assert(d.warm.interior > 0 && d.night.interior > d.warm.interior && d.day.interior === 0, 'interior lights did not follow the preset');
    assert(d.night.sun.intensity < d.day.sun.intensity, 'sun did not follow the preset');
    return { daySun: d.day.sun.intensity, nightSun: d.night.sun.intensity, interiorLights: d.day.ceiling };
  });

  await check('quality presets update renderer and shadow maps', async () => {
    const d = await evaluate(`(async () => {
      const v = window.__vizu, h = window.__house;
      const state = () => {
        let sunSize = 0;
        h.scene.traverse(o => { if (o.userData?.vizuSun) sunSize = o.shadow.mapSize.x; });
        return { quality: v.quality, pixelRatio: h.renderer.getPixelRatio(), sunSize, post: v.postProcessing,
          tone: h.renderer.toneMapping, shadows: h.renderer.shadowMap.enabled };
      };
      v.setQuality('performance'); await new Promise(r => setTimeout(r, 250)); const low = state();
      v.setQuality('ultra'); await new Promise(r => setTimeout(r, 2500)); const ultra = state();
      v.setQuality('balanced'); await new Promise(r => setTimeout(r, 1200)); const balanced = state();
      return { low, ultra, balanced };
    })()`);
    assert(d.low.quality === 'low' && d.low.sunSize === 1024 && d.low.pixelRatio <= 1, 'performance preset incorrect');
    assert(d.ultra.quality === 'ultra' && d.ultra.sunSize === 4096, 'ultra preset incorrect');
    assert(d.balanced.quality === 'medium' && d.balanced.sunSize === 2048, 'balanced alias incorrect');
    return { low: d.low.sunSize, ultra: d.ultra.sunSize, balanced: d.balanced.sunSize, postAtUltra: d.ultra.post };
  });

  // Software rendering is slow in CI, so use the performance preset while testing
  // interactions and wait for real frames rather than wall-clock time.
  await evaluate(`window.__vizu.setQuality('performance')`);
  await sleep(400);

  await check('camera presets move the camera without unmounting the house', async () => {
    const d = await evaluate(`(async () => {
      const v = window.__vizu, h = window.__house;
      const waitFrames = async (n, max = 10000) => {
        const f0 = h.renderer.info.render.frame, t0 = performance.now();
        while (h.renderer.info.render.frame < f0 + n && performance.now() - t0 < max)
          await new Promise(r => setTimeout(r, 100));
        return h.renderer.info.render.frame - f0;
      };
      const out = {};
      const frames = {};
      const beforeCount = h.scene.children.length;
      for (const [name, fn] of Object.entries(v.presets)) {
        const before = h.camera.position.clone();
        fn();
        frames[name] = await waitFrames(2);
        out[name] = Number(before.distanceTo(h.camera.position).toFixed(2));
      }
      v.presets.vFull();
      return { moves: out, frames, sceneChildren: [beforeCount, h.scene.children.length], orbit: h.controls.autoRotate };
    })()`);
    const still = ['vFull', 'vFront', 'vSide', 'vTop', 'vIso'];
    for (const key of still) assert(d.moves[key] > 0.1, `${key} did not move the camera`);
    assert(d.moves.vOrbitExt !== undefined && d.moves.vOrbitInt !== undefined, 'orbit presets missing');
    assert(d.sceneChildren[0] === d.sceneChildren[1], 'camera preset changed the mounted scene');
    return d;
  });

  await check('walkthrough moves and collides with walls', async () => {
    const d = await evaluate(`(async () => {
      const h = window.__house, V = h.camera.position.constructor;
      const key = (type, code) => window.dispatchEvent(new KeyboardEvent(type, { code, bubbles: true }));
      const waitFrames = async (n, max = 14000) => {
        const f0 = h.renderer.info.render.frame, t0 = performance.now();
        while (h.renderer.info.render.frame < f0 + n && performance.now() - t0 < max)
          await new Promise(r => setTimeout(r, 100));
        return h.renderer.info.render.frame - f0;
      };
      h.startWalk(); await waitFrames(2);
      const entered = h.walk.active;
      const start = h.camera.position.clone();
      key('keydown', 'KeyW'); const walkFrames = await waitFrames(5); key('keyup', 'KeyW');
      const walked = h.camera.position.clone();
      h.walk.exit(); await new Promise(r => setTimeout(r, 200));
      // Start 1 m from the north wall, face it and try to walk through.
      h.walk.enter(new V(3.0, 0, 1.0), new V(3.0, 0, 0.0));
      await waitFrames(2);
      key('keydown', 'KeyW'); const collideFrames = await waitFrames(6); key('keyup', 'KeyW');
      const stopped = h.camera.position.clone();
      h.walk.exit(); await new Promise(r => setTimeout(r, 200));
      return { entered, walkFrames, collideFrames, moved: Number(start.distanceTo(walked).toFixed(2)),
        wallZ: Number(stopped.z.toFixed(2)), eyeY: Number(stopped.y.toFixed(2)), activeAfterExit: h.walk.active };
    })()`);
    assert(d.entered, 'walk did not enter (pointer-lock fallback failed)');
    assert(d.moved > 0.2, 'walk did not move forward');
    assert(d.wallZ > 0.2, 'walked through the north wall');
    assert(!d.activeAfterExit, 'walk did not exit');
    return d;
  });

  await check('renderer capability and frame rate are reported', async () => {
    const d = await evaluate(`(async () => {
      const h = window.__house, gl = h.renderer.getContext();
      let frames = 0; const t0 = performance.now();
      await new Promise(res => {
        const done = setTimeout(res, 2500);
        const step = () => { frames++; if (performance.now() - t0 < 2000) requestAnimationFrame(step); else { clearTimeout(done); res(); } };
        requestAnimationFrame(step);
      });
      return { webgl2: h.renderer.capabilities.isWebGL2, glVersion: gl.getParameter(gl.VERSION),
        fps: Number((frames / ((performance.now() - t0) / 1000)).toFixed(1)),
        memoryMB: performance.memory ? Number((performance.memory.usedJSHeapSize / 1048576).toFixed(1)) : null,
        userAgent: navigator.userAgent, secure: window.isSecureContext };
    })()`);
    assert(d.webgl2, 'WebGL2 context not available');
    return d;
  });

  await capture(process.env.VALIDATION_SHOT || '/tmp/opencode/vizu-final.png');
  await check('enhanced viewer has no console errors or warnings', async () => {
    const problems = consoleProblems();
    assert(problems.length === 0, problems.map(p => `${p.type}: ${p.text}`).join(' | '));
    return { messages: logs.length };
  });

  // ---------- Original viewer: unchanged API and existing house ----------
  await navigate('/viewer.html?house=apartment-4a');
  await waitFor('window.__house && document.querySelector("#app canvas")', 45000);
  await check('original viewer.html still works', async () => {
    const d = await evaluate(`(() => {
      const h = window.__house;
      const api = ['scene','camera','controls','renderer','house','rooms','showSingle','exitSingle','openPlan','startWalk','interactives','setCamera','render'];
      let meshes=0; h.scene.traverse(o => { if (o.isMesh) meshes++; });
      return { missing: api.filter(k => !(k in h)), meshes, house: h.house?.name?.en || null,
        lights: (() => { let n=0; h.scene.traverse(o => { if (o.isLight) n++; }); return n; })() };
    })()`);
    assert(d.missing.length === 0 && d.meshes > 0, 'original window.__house API regressed');
    return d;
  });
  await check('original viewer has no console errors or warnings', async () => {
    const problems = consoleProblems();
    assert(problems.length === 0, problems.map(p => `${p.type}: ${p.text}`).join(' | '));
    return { messages: logs.length };
  });

  // ---------- Enhanced viewer on the pre-existing house ----------
  await navigate('/frontend/vizu-viewer.html?house=apartment-4a');
  await waitFor('window.__vizu && window.__house', 45000);
  await check('existing apartment house works in enhanced viewer', async () => {
    const d = await evaluate(`(() => {
      let meshes=0; window.__house.scene.traverse(o => { if (o.isMesh) meshes++; });
      return { meshes, quality: window.__vizu.quality, title: document.title };
    })()`);
    assert(d.meshes > 100, 'apartment geometry missing');
    return d;
  });
  await check('apartment viewer has no console errors or warnings', async () => {
    const problems = consoleProblems();
    assert(problems.length === 0, problems.map(p => `${p.type}: ${p.text}`).join(' | '));
    return { messages: logs.length };
  });
} finally {
  writeFileSync('docs/validation-report.json', JSON.stringify({
    generatedAt: new Date().toISOString(), base: BASE, checks,
  }, null, 2) + '\n');
  ws.close();
  chrome.kill('SIGKILL');
}

const failed = checks.filter(c => !c.ok);
console.log(`\n${checks.length - failed.length}/${checks.length} checks passed. Report: docs/validation-report.json`);
if (failed.length) process.exitCode = 1;
