// 重跑：cd src && npm install && node build.mjs
// 產物：repo 根目錄 index.html（單檔自包含：Three.js+GLTFLoader 打包 minify + 輕量 GLB base64 內嵌；LIFF SDK 走 CDN）
import { build } from 'esbuild';
import { readFileSync, writeFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
const here = dirname(fileURLToPath(import.meta.url));
// 必須用輕量模型（約 6 萬三角形），產物約 1.8MB
const GLB = resolve(here, '../assets/pomeranian-lite.glb');
const OUT = resolve(here, '../index.html');
const r = await build({
  entryPoints: [resolve(here, 'pet3d.js')], bundle: true, minify: true, format: 'iife',
  target: ['es2020'], write: false, legalComments: 'none',
});
let js = r.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
const b64 = readFileSync(GLB).toString('base64').replace(/.{1,2000}/g, '$&\n');
let html = readFileSync(resolve(here, 'template.html'), 'utf8');
if (!html.includes('/*__PET3D_BUNDLE__*/') || !html.includes('__GLB_B64__')) throw new Error('template placeholders missing');
html = html.replace('/*__PET3D_BUNDLE__*/', () => '/* three.js r' + JSON.parse(readFileSync(resolve(here, 'node_modules/three/package.json'))).version + ' (MIT) + GLTFLoader, bundled */\n' + js)
           .replace('__GLB_B64__', () => b64);
writeFileSync(OUT, html);
const kb = (n) => (n / 1024).toFixed(0) + ' KB';
console.log('glb', GLB.split('/').pop(), '| bundle', kb(js.length), '| glb b64', kb(b64.length), '| index.html', (statSync(OUT).size / 1048576).toFixed(2) + ' MB');
// v6.4-pets：其他四隻寵物不內嵌，網頁執行時從相對路徑 assets/<物種>-lite.glb 載入（GitHub Pages 同源 https）
// assets/ 就是來源（由 blender/build_<物種>.py 產出的 lite 模型），這裡只檢查都在
const PETS = ['fox', 'hamster', 'rabbit', 'cat'];
let total = 0;
for (const k of PETS) {
  const f = resolve(here, `../assets/${k}-lite.glb`);
  let n = 0; try { n = statSync(f).size; } catch (e) { /* missing */ }
  if (!n) throw new Error(`缺少 assets/${k}-lite.glb（外部載入的寵物模型）`);
  total += n;
}
console.log('assets', PETS.map((k) => k + '-lite.glb').join(' '), '|', (total / 1048576).toFixed(2) + ' MB');
