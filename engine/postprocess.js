// ---------- Optional post-processing (additive, with graceful fallback) ----------
// GTAO + restrained bloom + subtle colour grading + OutputPass tone mapping.
// Every addon is imported dynamically: if a CDN addon is unavailable the viewer
// keeps using the engine's direct WebGLRenderer path, with no visual "fake".
//
// Usage (from the viewer):
//   const ok = await setupPostProcessing({ renderer, scene, camera, preset });
//   H.setRenderOverride(dt => { if (!render(dt)) H.renderDirect(); });

import * as THREE from 'three';

let composer = null;
let passes = { gtao: null, bloom: null, grading: null, output: null, smaa: null };
let ready = false;
let enabled = false;
let lastSize = [0, 0];

// Very small filmic grade: contrast around middle grey, gentle desaturation and
// a slight warm lift. Deliberately subtle — architectural visualisation, not Instagram.
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null },
    contrast: { value: 1.04 },
    saturation: { value: 0.97 },
    temperature: { value: 0.012 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float contrast;
    uniform float saturation;
    uniform float temperature;
    varying vec2 vUv;
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb = mix(vec3(l), c.rgb, saturation);
      c.rgb = (c.rgb - 0.5) * contrast + 0.5;
      c.rgb += vec3(temperature, temperature * 0.25, -temperature * 0.5) * (1.0 - l);
      gl_FragColor = vec4(clamp(c.rgb, 0.0, 1.0), c.a);
    }
  `,
};

async function loadAddons(needSmaa) {
  const paths = [
    'three/addons/postprocessing/EffectComposer.js',
    'three/addons/postprocessing/RenderPass.js',
    'three/addons/postprocessing/ShaderPass.js',
    'three/addons/postprocessing/OutputPass.js',
  ];
  if (needSmaa) paths.push('three/addons/postprocessing/SMAAPass.js');
  const mods = await Promise.all(paths.map(p => import(/* @vite-ignore */ p)));
  const [composerMod, renderMod, shaderMod, outputMod, smaaMod] = mods;
  const optional = {};
  if (needSmaa) optional.SMAAPass = smaaMod.SMAAPass;
  return {
    EffectComposer: composerMod.EffectComposer,
    RenderPass: renderMod.RenderPass,
    ShaderPass: shaderMod.ShaderPass,
    OutputPass: outputMod.OutputPass,
    ...optional,
  };
}

/**
 * Build the composer. Returns true on success, false on any failure.
 * `preset` is a qualityPreset object (ssao / bloom / postProcessing flags).
 */
export async function setupPostProcessing({ renderer, scene, camera, preset = {}, width, height } = {}) {
  teardown();
  if (!renderer || !scene || !camera || !preset.postProcessing) return false;
  const w = width || renderer.domElement.clientWidth || window.innerWidth;
  const h = height || renderer.domElement.clientHeight || window.innerHeight;
  const wantAA = preset.antialias && renderer.getPixelRatio() <= 1.25;

  try {
    const { EffectComposer, RenderPass, ShaderPass, OutputPass, SMAAPass } =
      await loadAddons(Boolean(wantAA));

    const c = new EffectComposer(renderer);
    c.setSize(w, h);
    c.addPass(new RenderPass(scene, camera));

    if (preset.ssao) {
      try {
        const { GTAOPass } = await import(/* @vite-ignore */ 'three/addons/postprocessing/GTAOPass.js');
        const ao = new GTAOPass(scene, camera, w, h, undefined, {
          radius: 0.12, distanceExponent: 1.5, thickness: 0.25, scale: 1.0, samples: 12,
        });
        ao.output = GTAOPass.OUTPUT.Default;
        ao.blendIntensity = 0.55;
        c.addPass(ao);
        passes.gtao = ao;
      } catch (e) {
        console.warn('[VIZU] GTAO unavailable, continuing without screen-space AO:', e.message);
      }
    }

    if (preset.bloom) {
      try {
        const { UnrealBloomPass } = await import(/* @vite-ignore */ 'three/addons/postprocessing/UnrealBloomPass.js');
        // High threshold + low strength: only emissive lamp globes and highlights bloom.
        const bloom = new UnrealBloomPass(new THREE.Vector2(w, h), 0.32, 0.5, 0.92);
        c.addPass(bloom);
        passes.bloom = bloom;
      } catch (e) {
        console.warn('[VIZU] Bloom unavailable, continuing without it:', e.message);
      }
    }

    passes.grading = new ShaderPass(GradeShader);
    c.addPass(passes.grading);
    passes.output = new OutputPass();
    c.addPass(passes.output);

    if (SMAAPass) {
      try {
        passes.smaa = new SMAAPass(w * renderer.getPixelRatio(), h * renderer.getPixelRatio());
        c.addPass(passes.smaa);
      } catch (e) {
        console.warn('[VIZU] SMAA unavailable:', e.message);
      }
    }

    composer = c;
    ready = true;
    enabled = true;
    lastSize = [w, h];
    return true;
  } catch (e) {
    console.warn('[VIZU] Post-processing unavailable, using direct rendering:', e.message);
    teardown();
    return false;
  }
}

export function setPostProcessingEnabled(on) { enabled = Boolean(on && composer); }
export function isPostProcessingActive() { return enabled && ready && !!composer; }

export function setSize(width, height) {
  if (!composer || !width || !height) return;
  if (width === lastSize[0] && height === lastSize[1]) return;
  lastSize = [width, height];
  composer.setSize(width, height);
  passes.gtao?.setSize?.(width, height);
  passes.smaa?.setSize?.(width * (composer.renderer?.getPixelRatio?.() || 1), height * (composer.renderer?.getPixelRatio?.() || 1));
}

export function render(delta = 0.016) {
  if (!isPostProcessingActive()) return false;
  composer.render(delta);
  return true;
}

/** Cinematic still-only depth of field. Not enabled during walkthroughs. */
export async function enableDepthOfField({ focus = 5, aperture = 0.00012, maxblur = 0.006 } = {}) {
  if (!composer || !passes.output) return false;
  try {
    const { BokehPass } = await import(/* @vite-ignore */ 'three/addons/postprocessing/BokehPass.js');
    const scene = composer.passes[0]?.scene, camera = composer.passes[0]?.camera;
    if (!scene || !camera) return false;
    const bokeh = new BokehPass(scene, camera, { focus, aperture, maxblur });
    composer.insertPass(bokeh, composer.passes.indexOf(passes.output));
    return true;
  } catch (e) {
    console.warn('[VIZU] Depth of field unavailable:', e.message);
    return false;
  }
}

export function teardown() {
  if (composer) {
    try { composer.dispose?.(); } catch (e) {}
    Object.values(passes).forEach(p => { try { p?.dispose?.(); } catch (e) {} });
  }
  composer = null;
  passes = { gtao: null, bloom: null, grading: null, output: null, smaa: null };
  ready = false;
  enabled = false;
  lastSize = [0, 0];
}
