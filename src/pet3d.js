// 圓圓 3D 模組：Three.js + GLTFLoader，打包成 IIFE 後內嵌進 index.html。
// 對外 API：window.Pet3D（由 MVP 主程式呼叫），window.__yuanyuan（驗證用 debug hook）。
import {
  WebGLRenderer, Scene, PerspectiveCamera, Group, HemisphereLight, DirectionalLight, AmbientLight,
  Mesh, MeshStandardMaterial, MeshBasicMaterial, PlaneGeometry, SphereGeometry, CylinderGeometry,
  ConeGeometry, TorusGeometry, BoxGeometry, CanvasTexture, Box3, Vector3, Color, SRGBColorSpace,
  ACESFilmicToneMapping, MathUtils, LatheGeometry, RingGeometry, Vector2, DoubleSide,
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const TAU = Math.PI * 2;
const PITCH_BASE = 0.04, PITCH_MIN = -0.3, PITCH_MAX = 0.35;
const GRAV = 9.5; // 以「模型高度/秒²」為單位
const hook = (window.__yuanyuan = { loaded: false, error: null, setYaw() {}, getYaw() { return 0; }, species: 'pomeranian', loadCount: {} });

const P = {
  ok: false,
  init, drag, release, poke, cuddle, spin, action, setLook, screenPos, busy: () => !!th, setName,
  setSpecies, species: () => curSp, cached: (sp) => !!RIGS[sp],
};
window.Pet3D = P;

let renderer, scene, camera, root, jumpG, squashG, poseG, model, shadow, rabbit, rabbitShadow;
let hat, scarf, furMats = [], canvasEl, onStatus = () => {};
let yaw = 0, yawV = 0, pitch = PITCH_BASE, dragging = false;
let jump = 0, jumpV = 0, squash = 0, effects = [], lastT = 0;
let look = { acc: '', skin: '', pet2: '', sleepy: false };
const tmpV = new Vector3();
// 照顧小劇場：th = 進行中的劇場；pr = 預先建立、平時隱藏的 3D 道具；offX/offZ = 圓圓在舞台上的位移
let th = null, pr = null, offX = 0, offZ = 0;

// ===== 多物種（v6.4-pets） =====
// 每隻寵物一個 rig（模型 Group + 配件 + 臉部/吊牌狀態），載入一次後快取，切換只換掉 poseG 底下的 model（同一幀，不閃爍）。
// size：相對博美的大小（所有 GLB 由同一套 common.py 建模、原始單位一致 → 以博美全高正規化成 1 再乘 size）
// hat：草帽在 GLB 原始座標的位置（頭頂 Fur 頂端為基準）與縮放；ears=耳朵穿過帽簷（「有耳洞的小草帽」）
// tagGlyph：GLB Tag_Char 代表的字（博美是「圓」字；其他物種是愛心圖樣 → 一律用 canvas 寫名字首字）
const SPECIES = {
  pomeranian: { size: 1, legacyHat: true, tagGlyph: '圓', furLift: 0.35 },
  fox: { size: 0.95, hat: { dx: 0, dy: 0.005, dz: -0.01, rx: 0.08, rz: 0.1, sc: 0.8 }, furLift: 0.08 },
  hamster: { size: 0.86, hat: { dx: 0, dy: -0.025, dz: -0.01, rx: 0.1, rz: 0.12, sc: 0.85 }, furLift: 0.1 },
  rabbit: { size: 0.9, hat: { dx: -0.05, dy: -0.02, dz: -0.01, rx: 0.08, rz: 0.2, sc: 0.78 }, furLift: 0.05 },
  cat: { size: 0.95, hat: { dx: 0, dy: 0.005, dz: -0.01, rx: 0.08, rz: 0.12, sc: 0.8 }, furLift: 0.08 },
};
const POM_H = 0.894; // 博美 lite GLB 全高（原始單位）
const RIGS = {}, loading = {};
let curSp = 'pomeranian', rigH = 1, swapReq = 0;

function init(canvas, b64, status, opts = {}) {
  canvasEl = canvas; onStatus = status || onStatus;
  hook.setYaw = (deg) => { yaw = MathUtils.degToRad(deg); yawV = 0; };
  hook.getYaw = () => { const d = MathUtils.radToDeg(yaw) % 360; return d < 0 ? d + 360 : d; };
  // 驗證用：把進行中的劇場停在第 sec 秒（截圖用），resume() 從該處繼續
  hook.hold = (sec) => { if (th) th.hold = sec; return !!th; };
  hook.resume = () => { if (th && th.hold != null) { th.start = performance.now() - th.hold / th.rate * 1000; th.hold = null; } };
  try {
    renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, premultipliedAlpha: true });
  } catch (e) { return fail('這台裝置不支援 WebGL', e); }
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));

  scene = new Scene();
  camera = new PerspectiveCamera(28, 1, 0.05, 20);
  setupLights();

  root = new Group(); scene.add(root);
  jumpG = new Group(); root.add(jumpG);
  squashG = new Group(); jumpG.add(squashG);
  poseG = new Group(); squashG.add(poseG);
  shadow = makeShadow(0.62, 0.36); root.add(shadow);
  buildRabbit();
  buildProps();
  resize();
  if (typeof ResizeObserver !== 'undefined') { try { new ResizeObserver(resize).observe(canvas); } catch (e) { /* ignore */ } }
  window.addEventListener('resize', resize);

  onStatus('loading');
  // 讓 loading 提示先畫出來再做 base64 解碼與解析
  setTimeout(() => {
    let buf;
    try {
      const bin = atob(b64); const u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      buf = u8.buffer;
    } catch (e) { return fail('模型資料解碼失敗', e); }
    try {
      new GLTFLoader().parse(buf, '', (gltf) => {
        try { RIGS.pomeranian = buildRig(gltf.scene, 'pomeranian'); } catch (e) { return fail('模型初始化失敗', e); }
        const ready = (sp, why) => {
          activateRig(RIGS[sp]);
          P.ok = true; hook.loaded = true; hook.error = null; onStatus('ok');
          if (why) onStatus('species-fail', why);
        };
        // 存檔的目前寵物不是博美：先載入那隻再一起顯示（不先閃一下博美）；失敗就留在博美（內嵌、離線保底）
        const sp0 = opts.species;
        if (sp0 && sp0 !== 'pomeranian' && SPECIES[sp0] && opts.url) {
          loadRig(sp0, opts.url).then(() => ready(sp0), (e) => ready('pomeranian', String((e && e.message) || e)));
        } else ready('pomeranian');
      }, (e) => fail('模型解析失敗', e));
    } catch (e) { fail('模型解析失敗', e); }
  }, 30);
  // 看門狗：太久沒載完先給提示（之後若載入成功會自動隱藏）
  setTimeout(() => { if (!hook.loaded && !hook.error) onStatus('slow'); }, 20000);
  lastT = performance.now();
  renderer.setAnimationLoop(tick);
}

function fail(msg, e) {
  hook.error = msg + (e && e.message ? '：' + e.message : '');
  console.warn('[圓圓]', hook.error);
  onStatus('error', hook.error);
}

function setupLights() {
  scene.add(new HemisphereLight(0xfff6ea, 0xd2ad88, 1.35));
  scene.add(new AmbientLight(0xffeedd, 0.25));
  const key = new DirectionalLight(0xffeedc, 2.1); key.position.set(-1.6, 2.6, 2.8); scene.add(key);
  const fill = new DirectionalLight(0xffe3ee, 0.7); fill.position.set(2.2, 0.8, 1.6); scene.add(fill);
  const rim = new DirectionalLight(0xfff6e8, 1.3); rim.position.set(0.6, 2.0, -2.6); scene.add(rim);
}

function makeShadow(rx, rz) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62);
  gr.addColorStop(0, 'rgba(60,35,20,0.42)'); gr.addColorStop(0.55, 'rgba(60,35,20,0.2)'); gr.addColorStop(1, 'rgba(60,35,20,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const tex = new CanvasTexture(c); tex.colorSpace = SRGBColorSpace;
  const m = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, toneMapped: false }));
  m.rotation.x = -Math.PI / 2; m.scale.set(rx * 2, rz * 2, 1); m.position.y = 0.002; m.renderOrder = -1;
  m.userData.base = [rx * 2, rz * 2];
  return m;
}

// 外部 GLB：XHR（file:// 在 --allow-file-access-from-files 下可讀；fetch 不支援 file://）；同一隻同時只載一次
function loadRig(sp, url) {
  if (RIGS[sp]) return Promise.resolve(RIGS[sp]);
  if (loading[sp]) return loading[sp];
  hook.loadCount[sp] = (hook.loadCount[sp] || 0) + 1;
  const p = new Promise((res, rej) => {
    let x;
    try {
      x = new XMLHttpRequest(); x.open('GET', url, true); x.responseType = 'arraybuffer'; x.timeout = 45000;
    } catch (e) { rej(e); return; }
    x.onload = () => {
      const buf = x.response;
      if (!((x.status === 200 || x.status === 0) && buf && buf.byteLength > 1000)) { rej(new Error('載入失敗 HTTP ' + x.status)); return; }
      try {
        new GLTFLoader().parse(buf, '', (gltf) => {
          try { RIGS[sp] = buildRig(gltf.scene, sp); res(RIGS[sp]); } catch (e) { rej(e); }
        }, (e) => rej(e || new Error('模型解析失敗')));
      } catch (e) { rej(e); }
    };
    x.onerror = () => rej(new Error('網路錯誤'));
    x.ontimeout = () => rej(new Error('逾時'));
    try { x.send(); } catch (e) { rej(e); }
  });
  loading[sp] = p;
  const clear = () => { delete loading[sp]; };
  p.then(clear, clear);
  return p;
}
// 切換寵物：已快取 → 立刻換；否則載入完成才換（載入中維持原寵物）。回傳 Promise<{ok, species, cached}>，失敗 reject。
function setSpecies(sp, url) {
  if (!SPECIES[sp]) return Promise.reject(new Error('未知寵物 ' + sp));
  if (!P.ok) return Promise.reject(new Error('3D 尚未就緒'));
  const id = ++swapReq;
  if (sp === curSp) return Promise.resolve({ ok: true, species: sp, cached: true });
  const cached = !!RIGS[sp];
  return loadRig(sp, url).then((r) => {
    if (id !== swapReq) return { ok: false, stale: true, species: sp };
    activateRig(r); hop(1.5); squash = 0.18;
    return { ok: true, species: sp, cached };
  });
}
function activateRig(r) {
  if (!r) return;
  if (model && model !== r.model) poseG.remove(model);
  model = r.model; hat = r.hat; scarf = r.scarf; furMats = r.furMats; rigH = r.h; curSp = r.sp;
  FACE = r.face; TAG = r.tag;
  // 臉部狀態重置（新寵物從睜眼、正視開始）
  FACE.blinks = []; FACE.squint = null; FACE.gaze = null; FACE.gx = 0; FACE.gy = 0;
  if (FACE.act && !FACE.frozen) FACE.act = null;
  if (!model.parent) poseG.add(model);
  if (TAG.ok && TAG.name !== lastName) setName(lastName);
  applyLook(); resize();
  hook.species = curSp;
  // 驗證用：目前模型投影到畫面上的框（CSS px，相對 canvas）→ 檢查整隻都在舞台內
  hook.modelBox = () => {
    if (!model) return null;
    scene.updateMatrixWorld(true);
    // 只算看得到的 mesh（隱藏的舌頭/口腔/配件不算），投影實際頂點（每 3 個取 1）→ 畫面上的真實輪廓框
    const r = canvasEl.getBoundingClientRect();
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    model.traverseVisible((o) => {
      const pos = o.isMesh && o.geometry && o.geometry.attributes.position;
      if (!pos) return;
      for (let i = 0; i < pos.count; i += 3) {
        tmpV.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld).project(camera);
        const x = (tmpV.x + 1) / 2 * r.width, y = (1 - tmpV.y) / 2 * r.height;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      }
    });
    if (x0 > x1) return null;
    return { x0: Math.round(x0), y0: Math.round(y0), x1: Math.round(x1), y1: Math.round(y1), w: Math.round(r.width), h: Math.round(r.height), species: curSp, h3d: +rigH.toFixed(3) };
  };
}
const newFace = () => ({
  ok: false, eyes: [], mouth: null, tongue: null, hole: null,
  open: 1, blinks: [], nextBlink: 2, nextMouth: 7, nextGaze: 5,
  squint: null, act: null, lastAct: '', gate: 1,
  gx: 0, gy: 0, gaze: null, frozen: null, err: null,
});
const newTag = () => ({ ok: false, name: '', ch: null, plane: null, canvas: null, tex: null, glyph: '', fixed: '圓' });

function buildRig(gscene, sp) {
  const spec = SPECIES[sp] || SPECIES.pomeranian;
  gscene.updateMatrixWorld(true);
  const box = new Box3().setFromObject(gscene), size = box.getSize(new Vector3());
  // 博美：正規化成高度 1（與 v6.3 完全相同）；其他物種：與博美同比例 × size（頭身大小一致，耳朵高的就高一點）
  const s = sp === 'pomeranian' ? 1 / size.y : spec.size / POM_H;
  const collar = gscene.getObjectByName('Collar');
  const cb = collar ? new Box3().setFromObject(collar) : null; // 原始座標
  const fur = gscene.getObjectByName('Fur_Main') || gscene.getObjectByName('Pom_Fur');
  const fb = fur ? new Box3().setFromObject(fur) : box;
  const model = new Group(); model.add(gscene);
  const furMats = [];
  gscene.scale.setScalar(s);
  // 以身體（不含尾巴）中心當旋轉軸：x 置中，z 取前後中點偏前
  // 其他物種的尾巴長在側邊（bbox 不對稱）→ 用身體 Fur_Main 置中，旋轉軸同博美（臉前緣往後約 0.34）
  const cx = sp === 'pomeranian' ? (box.min.x + box.max.x) / 2 : (fb.min.x + fb.max.x) / 2;
  const cz = sp === 'pomeranian' ? box.min.z * 0.35 + box.max.z * 0.65 : fb.max.z - 0.34;
  gscene.position.set(-cx * s, -box.min.y * s, -cz * s);

  gscene.traverse((o) => {
    if (!o.isMesh) return;
    const m = o.material; const n = (m.name || '');
    if (n.startsWith('Fur') && !m.userData.orig) { m.color.lerp(new Color(1, 0.97, 0.93), spec.furLift); m.roughness = 0.9; if (m.sheen !== undefined) m.sheen = 0.5; m.userData.orig = m.color.clone(); furMats.push(m); }
    if (n === 'Tag_Gold') { m.metalness = 0.35; m.roughness = 0.35; }
    if (n === 'Blush') { m.transparent = true; m.opacity = 0.55; m.depthWrite = false; o.renderOrder = 2; }
    if (n === 'Bow_Pink') m.roughness = 0.55;
  });

  // 以 GLB 的 bbox / 項圈 bbox 定位配件；掛在 model 底下，跟著旋轉/彈跳/擠壓
  const toM = (v) => new Vector3((v.x - cx) * s, (v.y - box.min.y) * s, (v.z - cz) * s); // 原始座標 → model 座標
  const hat = buildHat();
  if (spec.legacyHat) { hat.position.set(0.0, 0.95, 0.01); hat.rotation.set(0.1, 0, 0.12); hat.scale.setScalar(0.85); }
  else {
    // 頭頂（Fur 頂端）往下一點；帽子跟著寵物大小縮放；耳朵從帽簷穿出（有耳洞的小草帽）
    const H = spec.hat, top = toM(new Vector3(cx + H.dx, fb.max.y + H.dy, 0.04 + H.dz));
    hat.position.copy(top); hat.rotation.set(H.rx, 0, H.rz); hat.scale.setScalar(H.sc * spec.size);
  }
  model.add(hat);
  let neckY = 0.36, neckR = 0.28, neckZ = 0;
  if (cb) {
    const c = toM(cb.getCenter(new Vector3())), sz = cb.getSize(new Vector3());
    neckY = c.y + 0.02; neckZ = c.z; neckR = Math.max(sz.x, sz.z) * s / 2 + 0.03;
  }
  const scarf = buildScarf(neckR); scarf.position.set(0, neckY, neckZ); model.add(scarf);
  // 臉部/吊牌：setupFace/setupTag 寫入全域 FACE/TAG → 暫時換成這隻的新狀態，建完再還原（切換時由 activateRig 換上）
  const pf = FACE, pt = TAG;
  FACE = newFace(); TAG = newTag(); TAG.fixed = spec.tagGlyph || ''; TAG.name = lastName;
  try { setupFace(gscene); } catch (e) { FACE.ok = false; console.warn('[圓圓] face setup', e); }
  try { setupTag(gscene); } catch (e) { TAG.ok = false; console.warn('[圓圓] tag setup', e); }
  const rig = { sp, model, hat, scarf, furMats, face: FACE, tag: TAG, h: size.y * s };
  FACE = pf; TAG = pt;
  return rig;
}

// ===== 項圈金吊牌名字（v6.3-naming） =====
// GLB 吊牌：Tag（金色圓片，局部座標 xz 半徑 1、厚度 y ±0.08，+y 面朝前）＋ Tag_Char（「圓」字 mesh，貼在 +y 面）。
// 名字首字是「圓」→ 保留原 GLB 字；否則隱藏 Tag_Char，改在 Tag 底下掛一片 canvas 貼圖的小平面（跟著吊牌一起旋轉/劇場 pose）。
// v6.4-pets：其他物種的 Tag_Char 是愛心圖樣（TAG.fixed=''）→ 一律寫名字首字；沒有 Tag_Char 也照常（防呆）
let TAG = newTag();
let tagCam = false, lastName = '';
function setName(name) { lastName = String(name || ''); TAG.name = lastName; if (TAG.ok) { try { applyTagName(); } catch (e) { tagDisable(e); } } }
function tagDisable(e) {
  TAG.ok = false; console.warn('[圓圓] tag disabled', e);
  try { if (TAG.ch) TAG.ch.visible = true; if (TAG.plane) TAG.plane.visible = false; } catch (e2) { /* ignore */ }
}
function setupTag(gscene) {
  const tag = gscene.getObjectByName('Tag'), ch = gscene.getObjectByName('Tag_Char') || null;
  if (!tag || !tag.isMesh) return; // 辨識不到：保留原樣
  tag.geometry.computeBoundingBox();
  const bb = tag.geometry.boundingBox, top = bb.max.y, rad = Math.min(bb.max.x, bb.max.z);
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const tex = new CanvasTexture(c); tex.colorSpace = SRGBColorSpace;
  const mat = new MeshStandardMaterial({
    map: tex, transparent: true, roughness: 0.5, metalness: 0, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
  });
  const plane = new Mesh(new PlaneGeometry(rad * 1.5, rad * 1.5), mat);
  plane.rotation.x = -Math.PI / 2; // 平面法線 +z → 吊牌局部 +y（正面）；字的上方 → 吊牌上緣
  plane.position.y = top + 0.012; plane.renderOrder = 2; plane.visible = false;
  tag.add(plane);
  Object.assign(TAG, { ok: true, ch, plane, canvas: c, tex });
  hook.tagState = () => ({ ok: TAG.ok, name: TAG.name, glyph: TAG.glyph, glbChar: !!(TAG.ch && TAG.ch.visible && TAG.fixed), glbMark: !!(TAG.ch && TAG.ch.visible), overlay: !!(TAG.plane && TAG.plane.visible), species: curSp });
  hook.zoomTag = (on) => { tagCam = !!on; if (!tagCam) resize(); return tagCam; };
  applyTagName();
}
function applyTagName() {
  const g = Array.from(TAG.name.trim())[0] || '';
  if (TAG.fixed && TAG.ch && (!g || g === TAG.fixed)) { TAG.glyph = g || TAG.fixed; TAG.ch.visible = true; TAG.plane.visible = false; return; }
  if (!g) { TAG.glyph = ''; if (TAG.ch) TAG.ch.visible = true; TAG.plane.visible = false; return; }
  const c = TAG.canvas, x = c.getContext('2d'), W = c.width;
  x.clearRect(0, 0, W, W);
  const font = (px) => `900 ${px}px "PingFang TC","Noto Sans CJK TC","Noto Serif CJK TC","Microsoft JhengHei",sans-serif`;
  let px = 92; x.font = font(px);
  const w = x.measureText(g).width; if (w > 96) { px = Math.floor(px * 96 / w); x.font = font(px); }
  x.textAlign = 'center'; x.textBaseline = 'middle';
  // 刻字感：下緣一道淺金高光 + 深棕字（與 GLB Tag_Engrave 同色系）
  x.fillStyle = 'rgba(255,232,170,0.55)'; x.fillText(g, W / 2 + 1, W / 2 + 5);
  x.fillStyle = '#4a2a10'; x.fillText(g, W / 2, W / 2 + 3);
  TAG.tex.needsUpdate = true; TAG.glyph = g;
  if (TAG.ch) TAG.ch.visible = false;
  TAG.plane.visible = true;
}
function aimTagCam() {
  if (!TAG.ok || !TAG.plane) return;
  const a = new Vector3(); TAG.plane.getWorldPosition(a);
  camera.position.set(a.x, a.y + 0.05, a.z + 0.42);
  camera.lookAt(a); camera.updateProjectionMatrix();
}

function buildHat() {
  const g = new Group();
  const straw = new MeshStandardMaterial({ color: 0xf0cf73, roughness: 0.9 });
  const band = new MeshStandardMaterial({ color: 0xff7d9c, roughness: 0.7 });
  const brim = new Mesh(new CylinderGeometry(0.27, 0.29, 0.018, 40), straw);
  const crown = new Mesh(new CylinderGeometry(0.12, 0.15, 0.12, 32), straw); crown.position.y = 0.065;
  const cap = new Mesh(new SphereGeometry(0.12, 24, 12, 0, TAU, 0, Math.PI / 2), straw); cap.position.y = 0.125; cap.scale.y = 0.4;
  const rib = new Mesh(new TorusGeometry(0.148, 0.016, 10, 40), band); rib.rotation.x = Math.PI / 2; rib.position.y = 0.025;
  const flower = new Mesh(new SphereGeometry(0.03, 12, 8), new MeshStandardMaterial({ color: 0xfff3a6, roughness: 0.6 }));
  flower.position.set(0.13, 0.035, 0.07);
  g.add(brim, crown, cap, rib, flower);
  return g;
}

function buildScarf(r) {
  const g = new Group();
  const mat = new MeshStandardMaterial({ color: 0xe8534f, roughness: 0.85 });
  const stripe = new MeshStandardMaterial({ color: 0xfff3e0, roughness: 0.85 });
  const ring = new Mesh(new TorusGeometry(r, 0.05, 14, 48), mat); ring.rotation.x = Math.PI / 2 + 0.15; ring.scale.y = 1.18;
  const tail = new Mesh(new BoxGeometry(0.09, 0.2, 0.035), mat); tail.position.set(0.12, -0.15, r * 1.2); tail.rotation.set(0.25, 0, 0.12);
  const s1 = new Mesh(new BoxGeometry(0.094, 0.022, 0.04), stripe); s1.position.set(0.122, -0.19, r * 1.2 + 0.01); s1.rotation.copy(tail.rotation);
  const s2 = s1.clone(); s2.position.y = -0.22;
  g.add(ring, tail, s1, s2);
  return g;
}

function buildRabbit() {
  rabbit = new Group();
  const white = new MeshStandardMaterial({ color: 0xfffaf4, roughness: 0.85 });
  const pink = new MeshStandardMaterial({ color: 0xffa3b8, roughness: 0.8 });
  const dark = new MeshStandardMaterial({ color: 0x1d1715, roughness: 0.15 });
  const sph = (r, mat, x, y, z, sx = 1, sy = 1, sz = 1) => { const m = new Mesh(new SphereGeometry(r, 28, 18), mat); m.position.set(x, y, z); m.scale.set(sx, sy, sz); rabbit.add(m); return m; };
  sph(0.15, white, 0, 0.14, 0, 1, 0.95, 0.95);           // 身體
  sph(0.12, white, 0, 0.33, 0.03);                       // 頭
  for (const sd of [-1, 1]) {
    const ear = sph(0.045, white, sd * 0.045, 0.5, 0, 1, 2.6, 0.6); ear.rotation.z = -sd * 0.18;
    const inn = sph(0.026, pink, sd * 0.045, 0.5, 0.022, 1, 2.6, 0.4); inn.rotation.z = -sd * 0.18;
    sph(0.017, dark, sd * 0.05, 0.35, 0.135);            // 眼睛
    sph(0.03, pink, sd * 0.075, 0.305, 0.11, 1, 0.6, 0.4); // 腮紅
    sph(0.05, white, sd * 0.07, 0.03, 0.08, 1, 0.7, 1.3); // 腳
  }
  sph(0.016, pink, 0, 0.315, 0.148);                     // 鼻子
  sph(0.05, white, 0, 0.12, -0.15);                      // 尾巴
  rabbit.position.set(0.56, 0, 0.12); rabbit.rotation.y = -0.45; rabbit.visible = false;
  root.add(rabbit);
  rabbitShadow = makeShadow(0.2, 0.12); rabbitShadow.position.set(0.56, 0.002, 0.12); rabbitShadow.visible = false; root.add(rabbitShadow);
}

function resize() {
  if (!renderer) return;
  const r = canvasEl.getBoundingClientRect(); const W = Math.max(1, r.width), H = Math.max(1, r.height);
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(W, H, false);
  const aspect = W / H; camera.aspect = aspect;
  // 讓模型（高 1）約佔舞台高度 68%，腳底落在舞台約 89% 處；窄螢幕時拉遠確保旁邊的小兔子也放得下
  // v6.4-pets：較高的物種（兔耳）依模型高度 rigH 拉遠，頭頂（耳尖）留邊不切
  const fill = look.acc === '👒' ? 0.6 : 0.68, vis = Math.max(1 / fill, rigH / 0.8, 1.6 / aspect * (look.pet2 ? 1 : 0.8));
  const fovR = MathUtils.degToRad(camera.fov), dist = vis / 2 / Math.tan(fovR / 2);
  const centerY = (0.89 - 0.5) * vis; // 地面以上，畫面中心的高度
  camera.position.set(0, centerY + dist * 0.12, dist);
  camera.lookAt(0, centerY, 0);
  camera.updateProjectionMatrix();
  // lookAt 後些微俯角會讓腳往上移，修正：把地面投影回 89%
  tmpV.set(0, 0, 0).project(camera);
  const want = 1 - 2 * 0.89, err = tmpV.y - want;
  camera.position.y += err * vis / 2; camera.lookAt(0, centerY + err * vis / 2, 0);
  camera.updateProjectionMatrix();
  P.vis = vis;
}

function setLook(l) {
  const pet2Changed = !!l.pet2 !== !!look.pet2 || (l.acc !== undefined && (l.acc === '👒') !== (look.acc === '👒'));
  look = { ...look, ...l };
  applyLook();
  if (pet2Changed) resize();
}

const SAKURA = new Color(0xffc6d9);
function applyLook() {
  if (hat) hat.visible = look.acc === '👒';
  if (scarf) scarf.visible = look.acc === '🧣';
  for (const m of furMats) { m.color.copy(m.userData.orig); if (look.skin) m.color.lerp(SAKURA.clone().convertSRGBToLinear(), 0.45); }
  if (rabbit) { rabbit.visible = !!look.pet2; rabbitShadow.visible = !!look.pet2; }
}

// ===== 照顧小劇場道具（只建一次，平時 visible=false 重用） =====
function buildProps() {
  const std = (color, o = {}) => new MeshStandardMaterial({ color, roughness: 0.6, ...o });
  // 碗：Lathe 剖面（外壁→碗口→內壁→碗底）
  const prof = [[0, 0], [0.12, 0], [0.155, 0.012], [0.172, 0.078], [0.162, 0.086], [0.148, 0.082], [0.132, 0.024], [0, 0.024]]
    .map(([x, y]) => new Vector2(x, y));
  const bowlGeo = new LatheGeometry(prof, 40);
  const mkBowl = (color, rim) => {
    const g = new Group();
    g.add(new Mesh(bowlGeo, std(color, { roughness: 0.35, side: DoubleSide })));
    const band = new Mesh(new TorusGeometry(0.166, 0.008, 8, 40), std(rim, { roughness: 0.4 }));
    band.rotation.x = Math.PI / 2; band.position.y = 0.083; g.add(band);
    const sh = makeShadow(0.22, 0.15); sh.position.y = 0.001; g.add(sh);
    g.scale.setScalar(1.1); g.visible = false; root.add(g); return g;
  };
  // 飼料碗 + 棕色飼料顆粒堆（由上往下依序消失）
  const food = mkBowl(0xff8fa3, 0xffffff);
  const kGeo = new SphereGeometry(0.026, 10, 8), kMats = [std(0x9a5b2e, { roughness: 0.8 }), std(0xb87333, { roughness: 0.8 }), std(0x7a4422, { roughness: 0.8 })];
  const kibble = [];
  for (let i = 0; i < 18; i++) {
    const layer = i < 9 ? 0 : i < 15 ? 1 : 2, n = [9, 6, 3][layer], j = layer === 0 ? i : layer === 1 ? i - 9 : i - 15;
    const r = [0.085, 0.05, 0.018][layer], a = j / n * TAU + layer * 0.5;
    const k = new Mesh(kGeo, kMats[i % 3]);
    k.position.set(Math.cos(a) * r, 0.045 + layer * 0.03, Math.sin(a) * r);
    k.scale.set(1, 0.75, 1.1); k.rotation.y = a; food.add(k); kibble.push(k);
  }
  kibble.reverse(); // 先吃最上層
  // 水碗 + 水面 + 漣漪
  const wbowl = mkBowl(0x6fb8ff, 0xe9f6ff);
  const water = new Mesh(new CylinderGeometry(0.15, 0.14, 0.006, 40),
    std(0x9fe0ff, { roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.85, emissive: 0x3aa0e8, emissiveIntensity: 0.25 }));
  water.position.y = 0.07; wbowl.add(water);
  const ripples = [0, 1].map(() => {
    const m = new Mesh(new RingGeometry(0.035, 0.045, 32), new MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, depthWrite: false, toneMapped: false }));
    m.rotation.x = -Math.PI / 2; m.position.y = 0.074; wbowl.add(m); return m;
  });
  // 彩色小球（條紋貼圖）+ 球影子
  const c = document.createElement('canvas'); c.width = 128; c.height = 64;
  const g2 = c.getContext('2d');
  ['#ff6b6b', '#ffd23f', '#4db2ff', '#7cd67c'].forEach((col, i) => { g2.fillStyle = col; g2.fillRect(i * 32, 0, 32, 64); });
  const tex = new CanvasTexture(c); tex.colorSpace = SRGBColorSpace;
  const ball = new Mesh(new SphereGeometry(0.075, 24, 16), new MeshStandardMaterial({ map: tex, roughness: 0.45 }));
  ball.visible = false; root.add(ball);
  const ballShadow = makeShadow(0.09, 0.06); ballShadow.visible = false; root.add(ballShadow);
  // 泡泡：共用一個幾何與材質
  const bGeo = new SphereGeometry(1, 16, 12);
  const bMat = new MeshStandardMaterial({ color: 0xe6f6ff, transparent: true, opacity: 0.42, roughness: 0.05, metalness: 0.15, emissive: 0x9ad4ff, emissiveIntensity: 0.25, depthWrite: false });
  const bubbles = [];
  for (let i = 0; i < 18; i++) {
    const m = new Mesh(bGeo, bMat);
    const a = (i * 2.399) % TAU; // 黃金角分佈
    const top = i % 6 === 5;
    m.userData = {
      x: top ? Math.cos(a) * 0.18 : Math.cos(a) * (0.44 + (i % 3) * 0.04),
      y: top ? 0.98 + (i % 2) * 0.05 : 0.08 + ((i * 0.37) % 0.85),
      z: top ? Math.sin(a) * 0.12 + 0.05 : Math.sin(a) * 0.34 + 0.06,
      r: 0.035 + (i % 4) * 0.017, t0: 0.1 + i * 0.055, t1: 2.0 + (i % 7) * 0.07,
    };
    m.visible = false; root.add(m); bubbles.push(m);
  }
  // 睡覺：小毯子（墊在身下）、枕頭、蓋在身上的小被子（掛在 poseG，跟著側傾）
  const cc = document.createElement('canvas'); cc.width = cc.height = 64;
  const g3 = cc.getContext('2d'); g3.fillStyle = '#c9b8ff'; g3.fillRect(0, 0, 64, 64);
  g3.fillStyle = 'rgba(255,255,255,.55)'; g3.fillRect(0, 26, 64, 12); g3.fillRect(26, 0, 12, 64);
  const ptex = new CanvasTexture(cc); ptex.colorSpace = SRGBColorSpace; ptex.wrapS = ptex.wrapT = 1000; ptex.repeat.set(3, 3);
  const mat = new Mesh(new CylinderGeometry(0.56, 0.56, 0.018, 48), new MeshStandardMaterial({ map: ptex, roughness: 0.95 }));
  mat.scale.z = 0.72; mat.position.y = 0.009; mat.visible = false; root.add(mat);
  const pillow = new Mesh(new SphereGeometry(1, 24, 14), std(0xffc2d8, { roughness: 0.9 }));
  pillow.userData.base = [0.19, 0.08, 0.14]; pillow.position.set(-0.46, 0.08, 0.14); pillow.visible = false; root.add(pillow);
  const quilt = new Mesh(new CylinderGeometry(0.36, 0.36, 0.62, 32, 1, true, -Math.PI / 2, Math.PI),
    new MeshStandardMaterial({ map: ptex, roughness: 0.95, side: DoubleSide, color: 0xffd6e6 }));
  quilt.rotation.z = Math.PI / 2; quilt.position.set(0, -0.1, 0.12); quilt.scale.set(1, 1, 1.05); quilt.visible = false; poseG.add(quilt);
  pr = { food, kibble, wbowl, water, ripples, ball, ballShadow, bubbles, mat, pillow, quilt };
}
function hideProps() {
  if (!pr) return;
  for (const o of [pr.food, pr.wbowl, pr.ball, pr.ballShadow, pr.mat, pr.pillow, pr.quilt, ...pr.bubbles]) o.visible = false;
  for (const k of pr.kibble) k.visible = true;
}

// ===== 互動 API =====
function drag(dx, dy) { dragging = true; yaw += dx * 0.011; pitch = MathUtils.clamp(pitch + dy * 0.006, PITCH_MIN, PITCH_MAX); yawV = dx * 0.11; }
function release() { dragging = false; }
function hop(v) { if (jump < 0.02) jumpV = v; else jumpV = Math.max(jumpV, v * 0.7); }
function add(type, dur, extra) { effects.push({ type, t: 0, dur, ...extra }); }
// poke(x, y)：x/y = 點擊位置（canvas CSS px，可省略）→ 眼睛看向點擊方向 + 幸福瞇眼
function poke(x, y) { squash = 0.22; hop(1.6); faceSafe(() => { faceSquint(); faceLookAtScreen(x, y); }); }
function cuddle() { add('sway', 1.5); add('breathe', 1.5); faceSafe(() => faceSquint()); }
function spin() { add('spin', 0.95, { from: 0 }); hop(1.9); }
// 照顧動作：feed/water/play/clean/sleep 啟動小劇場，回傳總時長（ms）；opts.onCue(name, info) 在劇情節點回呼（給對白/粒子/音效）
// 劇場進行中再呼叫會被忽略（回傳 0），不會疊加。habit 只是小跳。
function action(kind, opts = {}) {
  if (kind === 'habit') { hop(1.3); squash = 0.12; return 0; }
  const sc = SCRIPTS[kind];
  if (!sc || th || !P.ok) return 0;
  const rate = opts.reduced ? 2 : 1;
  hideProps();
  th = { kind, sc, start: performance.now(), rate, amp: opts.reduced ? 0.35 : 1, i: 0, onCue: opts.onCue || (() => {}), ripT: [-9, -9], ripN: 0 };
  effects = effects.filter((e) => e.type === 'spin'); // 清掉舊的姿勢效果，避免疊加
  return Math.round(sc.dur / rate * 1000);
}
// 模型上某高度（0 腳底、1 頭頂）的螢幕座標（CSS px）；跟著姿勢（前傾/側傾/位移）
function screenPos(h = 0.8) {
  if (!camera) return null;
  poseG.updateWorldMatrix(true, false);
  tmpV.set(0, h, 0.12); poseG.localToWorld(tmpV);
  return toScreen(tmpV);
}
function toScreen(v) {
  const r = canvasEl.getBoundingClientRect();
  tmpV.copy(v).project(camera);
  return { x: (tmpV.x + 1) / 2 * r.width, y: (1 - tmpV.y) / 2 * r.height };
}

const env = (e) => { const k = e.t / e.dur; return Math.sin(Math.min(1, k) * Math.PI); };
const easeOut = (k) => 1 - Math.pow(1 - Math.min(1, k), 3);
const cl = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const ramp = (t, a, b) => cl((t - a) / (b - a));
const sm = (x) => x * x * (3 - 2 * x);
const win = (t, a, b, c, d) => sm(ramp(t, a, b)) * (1 - sm(ramp(t, c, d)));
const pulse = (t, a, w) => { const k = (t - a) / w; return k > 0 && k < 1 ? Math.sin(k * Math.PI) : 0; };
const elastic = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : 1 - Math.pow(2, -9 * k) * Math.cos(k * 9));
// 依序彈跳：u∈[0,1]，hs = 各段彈跳高度
const bounce = (u, hs) => { const n = hs.length, f = cl(u) * n, i = Math.min(n - 1, Math.floor(f)); return hs[i] * Math.sin((f - i) * Math.PI); };
const shake = (t, a, f = 40) => [Math.sin(t * f) * 0.2 * a, Math.sin(t * f + 1) * 0.16 * a];

// 劇本：dur 秒；cues=[秒, 名稱, 內部動作?]；pose(t, o, th) 寫入姿勢偏移並更新道具
// 座標：模型高 1、腳底 y=0、臉朝 +z（鏡頭方向）；小兔子在 x≈+0.56，所以道具從左側進場
const BOWL = [-0.34, 0.24]; // 碗的位置：圓圓左前方（她轉頭低頭去吃）
const SCRIPTS = {
  feed: {
    dur: 3.9,
    cues: [[0, 'intro'], [0.05, 'slide'], [0.95, 'peck'], [1.35, 'peck'], [1.75, 'peck'], [2.15, 'peck'],
      [2.75, 'full'], [3.0, 'burp', () => { hop(1.2); squash = 0.16; }], [3.3, 'slide'], [3.9, 'end']],
    anchor: () => pr.food.position,
    pose(t, o, T) {
      const b = pr.food; b.visible = true;
      b.position.set(BOWL[0] - 0.9 * (1 - easeOut(ramp(t, 0, 0.7))) - 0.9 * sm(ramp(t, 3.3, 3.85)), 0, BOWL[1]);
      b.rotation.y = (1 - ramp(t, 0, 0.7)) * 1.5;
      const left = Math.round(pr.kibble.length * ramp(t, 0.95, 2.45));
      pr.kibble.forEach((k, i) => { k.visible = i >= left; });
      const lean = win(t, 0.6, 0.9, 2.45, 2.75);
      const p = pulse(t, 0.95, 0.32) + pulse(t, 1.35, 0.32) + pulse(t, 1.75, 0.32) + pulse(t, 2.15, 0.32);
      o.pitch = 0.36 * lean + 0.15 * p; o.sink = 0.07 * lean + 0.045 * p; o.yaw = -0.5 * lean; o.x = -0.07 * lean;
      o.sq = 0.03 * Math.sin(t * 26) * win(t, 1.0, 1.1, 2.4, 2.6) * T.amp; // 咀嚼
      o.roll = 0.13 * Math.sin((t - 2.8) * 9) * win(t, 2.8, 2.95, 3.45, 3.7) * T.amp; // 滿足搖晃
    },
  },
  water: {
    dur: 3.9,
    cues: [[0, 'intro'], [0.05, 'slide'], ...[0, 1, 2, 3, 4, 5].map((i) => [0.85 + i * 0.25, 'lap', (T) => { T.ripT[T.ripN++ % 2] = 0.85 + i * 0.25; }]),
      [2.65, 'shake'], [3.2, 'happy'], [3.3, 'slide'], [3.9, 'end']],
    anchor: () => pr.wbowl.position,
    pose(t, o, T) {
      const b = pr.wbowl; b.visible = true;
      b.position.set(BOWL[0] - 0.9 * (1 - easeOut(ramp(t, 0, 0.6))) - 0.9 * sm(ramp(t, 3.3, 3.85)), 0, BOWL[1]);
      const lvl = 1 - 0.65 * ramp(t, 0.85, 2.3);
      pr.water.position.y = 0.026 + 0.048 * lvl; pr.water.scale.set(0.86 + 0.14 * lvl, 1, 0.86 + 0.14 * lvl);
      pr.ripples.forEach((r, i) => {
        const k = (t - T.ripT[i]) / 0.55;
        r.visible = k >= 0 && k < 1; r.position.y = pr.water.position.y + 0.004;
        r.scale.setScalar(1 + k * 2.4); r.material.opacity = 0.8 * (1 - k);
      });
      const lean = win(t, 0.55, 0.8, 2.35, 2.6);
      let p = 0; for (let i = 0; i < 6; i++) p += pulse(t, 0.85 + i * 0.25, 0.2);
      o.pitch = 0.34 * lean + 0.09 * p; o.sink = 0.06 * lean + 0.025 * p; o.x = -0.07 * lean;
      const [r, y] = shake(t, win(t, 2.65, 2.72, 3.1, 3.25) * T.amp);
      o.roll = r; o.yaw = y - 0.5 * lean;
    },
  },
  play: {
    dur: 4.2,
    cues: [[0, 'intro'], [0.33, 'bounce'], [0.66, 'bounce'], [1.0, 'bounce'],
      [0.45, null, () => hop(1.35)], [0.8, null, () => hop(1.2)], [1.2, 'nudge'], [1.4, null, () => hop(1.3)],
      [1.6, 'bounce'], [1.7, null, () => hop(1.2)], [2.0, 'bounce'],
      [2.1, 'spin', () => hop(2.1)], [3.0, 'pounce', () => hop(2.5)], [3.25, 'catch'], [3.65, 'happy'], [4.2, 'end']],
    anchor: () => pr.ball.position,
    pose(t, o, T) {
      const ball = pr.ball; ball.visible = true; pr.ballShadow.visible = true;
      let bx, bz = 0.3, by;
      if (t < 1.0) { bx = -1.0 + 0.62 * ramp(t, 0, 1.0); by = bounce(t / 1.0, [0.42, 0.24, 0.12]); }
      else if (t < 1.2) { bx = -0.38; by = 0; }
      else if (t < 2.0) { bx = -0.38 + 0.68 * sm(ramp(t, 1.2, 2.0)); by = bounce((t - 1.2) / 0.8, [0.2, 0.08]); }
      else if (t < 3.2) { bx = 0.3; by = 0; }
      else { const k = easeOut(ramp(t, 3.2, 3.7)); bx = 0.3 + 0.08 * k; bz = 0.3 + 0.1 * k; by = 0; }
      const fade = 1 - sm(ramp(t, 3.7, 4.1));
      ball.position.set(bx, 0.075 * fade + by, bz); ball.scale.setScalar(Math.max(0.001, fade));
      ball.rotation.z = -bx / 0.075; ball.rotation.x = (bz - 0.3) / 0.075;
      pr.ballShadow.position.set(bx, 0.003, bz);
      const hs = Math.max(0.4, 1 - by * 1.8) * fade; pr.ballShadow.scale.set(0.18 * hs, 0.12 * hs, 1);
      // 圓圓：左追 → 右追 → 轉一圈 → 飛撲
      o.x = -0.2 * sm(ramp(t, 0.45, 1.05)) + 0.32 * sm(ramp(t, 1.35, 2.0)) + 0.08 * sm(ramp(t, 3.0, 3.3)) - 0.2 * sm(ramp(t, 3.55, 4.15));
      o.yaw = -0.55 * win(t, 0.25, 0.5, 1.15, 1.35) + 0.55 * win(t, 1.3, 1.5, 1.95, 2.1) + sm(ramp(t, 2.1, 2.8)) * TAU + 0.35 * win(t, 2.9, 3.0, 3.5, 3.8);
      o.pitch = 0.28 * win(t, 3.05, 3.2, 3.4, 3.65) - 0.1 * win(t, 2.85, 2.95, 2.98, 3.05);
      o.sq = -0.03 * pulse(t, 0.45, 0.3) - 0.03 * pulse(t, 1.4, 0.3);
    },
  },
  clean: {
    dur: 4.2,
    cues: [[0, 'intro'], [0.2, 'bubble'], [0.55, 'bubble'], [0.9, 'bubble'], [1.25, 'bubble'], [1.8, 'shower'], [2.05, 'pop'], [2.25, 'pop'],
      [2.7, 'shake'], [3.3, 'fluff', () => { hop(1.3); squash = 0.2; }], [3.4, 'sparkle'], [4.2, 'end']],
    anchor: () => tmpV.set(0, 0.6, 0.3),
    pose(t, o, T) {
      for (const [i, m] of pr.bubbles.entries()) {
        const u = m.userData, s = elastic(ramp(t, u.t0, u.t0 + 0.4)) * (1 - ramp(t, u.t1, u.t1 + 0.12));
        m.visible = s > 0.01;
        m.scale.setScalar(Math.max(0.001, u.r * s));
        m.position.set(u.x + offX, u.y + Math.sin(t * 3 + i) * 0.015, u.z);
      }
      const enjoy = win(t, 0.4, 0.7, 1.8, 2.0);
      o.roll = 0.09 * Math.sin(t * 4.5) * enjoy * T.amp;
      o.sq = -0.035 * Math.sin(t * 6) * enjoy;
      const wet = win(t, 1.9, 2.15, 2.75, 3.2);
      o.sx = -0.05 * wet + 0.07 * win(t, 3.3, 3.45, 3.7, 4.1); o.sink = 0.04 * wet;
      const [r, y] = shake(t, win(t, 2.7, 2.78, 3.12, 3.28) * T.amp, 44);
      o.roll += r * 1.2; o.yaw = y * 1.2;
    },
  },
  sleep: {
    dur: 4.4,
    cues: [[0, 'intro'], [0.05, 'night'], [1.1, 'zzz'], [1.75, 'zzz'], [2.4, 'zzz'], [2.95, 'day'], [3.45, 'wake'], [4.4, 'end']],
    anchor: () => tmpV.set(0, 0.9, 0),
    eyes: (t) => 1 - 0.9 * win(t, 0.35, 0.75, 3.3, 3.65), // 臉部：入睡閉眼（Y≈0.1），醒來段睜開
    pose(t, o, T) {
      const pop = elastic(ramp(t, 0.05, 0.55)) * (1 - sm(ramp(t, 3.7, 4.2)));
      const show = pop > 0.01;
      pr.mat.visible = show; pr.mat.scale.set(pop, 1, 0.72 * pop);
      pr.pillow.visible = show; const pb = pr.pillow.userData.base; pr.pillow.scale.set(pb[0] * pop + 0.001, pb[1] * pop + 0.001, pb[2] * pop + 0.001);
      const q = elastic(ramp(t, 0.5, 1.0)) * (1 - sm(ramp(t, 3.1, 3.5)));
      pr.quilt.visible = q > 0.01; pr.quilt.scale.set(Math.max(0.001, q), 1, 1.05 * Math.max(0.001, q));
      const L = win(t, 0.4, 1.1, 2.95, 3.35);
      o.roll = 0.3 * L * (0.5 + 0.5 * T.amp); o.pitch = 0.12 * L; o.sink = 0.09 * L; o.idle = 1 - L;
      o.sq = -0.03 * Math.sin(t * 2.6) * L; // 慢呼吸
      const S = win(t, 3.2, 3.45, 3.7, 4.0); // 伸懶腰
      o.sq -= 0.1 * S; o.pitch += 0.22 * S;
    },
  },
};

function runTheatre(now, dt, o) {
  const T = th, t = T.hold != null ? T.hold : (now - T.start) / 1000 * T.rate, sc = T.sc;
  T.t = t;
  while (T.i < sc.cues.length && sc.cues[T.i][0] <= t) {
    const [, name, fn] = sc.cues[T.i++];
    try { if (fn) fn(T); } catch (e) { /* ignore */ }
    if (name && SQUINT_CUES[T.kind] === name) faceSafe(() => faceSquint()); // 收尾愛心：幸福瞇眼
    if (name && name !== 'end') fire(name);
  }
  if (t >= sc.dur) { th = null; hideProps(); fire('end'); return; }
  sc.pose(Math.min(t, sc.dur), o, T);
  function fire(name, TT = T) {
    let info = {};
    try { info = { head: screenPos(0.72), prop: toScreen(tmpV.copy(sc.anchor())), reduced: TT.rate > 1 }; } catch (e) { /* ignore */ }
    try { TT.onCue(name, info); } catch (e) { console.warn('[圓圓] cue', name, e); }
  }
}

function tick(now) {
  const dt = Math.min(0.05, (now - lastT) / 1000); lastT = now; const t = now / 1000;
  // 物理
  jumpV -= GRAV * dt; jump += jumpV * dt;
  if (jump < 0) { if (jumpV < -1) squash = Math.max(squash, Math.min(0.16, -jumpV * 0.05)); jump = 0; jumpV = 0; }
  squash *= Math.exp(-dt * 9);
  if (!dragging && Math.abs(yawV) > 0.02) { yaw += yawV * dt; yawV *= Math.exp(-dt * 3.7); } else if (!dragging) yawV = 0;
  if (!dragging) pitch += (PITCH_BASE - pitch) * (1 - Math.exp(-dt * 1.2));

  // 待機
  let breathe = Math.sin(t * 2.2) * 0.014, bob = (Math.sin(t * 2.2) + 1) * 0.008;
  let yawAdd = Math.sin(t * 0.6) * 0.08, roll = 0, pitchAdd = 0, sink = 0;
  if (look.sleepy) { breathe = Math.sin(t * 1.1) * 0.022; pitchAdd += 0.08; }
  effects = effects.filter((e) => (e.t += dt) < e.dur);
  for (const e of effects) {
    const k = e.t / e.dur, a = env(e);
    if (e.type === 'sway') roll += Math.sin(e.t * 9) * 0.1 * a;
    if (e.type === 'breathe') breathe += Math.sin(e.t * 7) * 0.03 * a;
    if (e.type === 'spin') yawAdd += easeOut(k) * TAU;
    if (e.type === 'lean') pitchAdd += 0.28 * a;
    if (e.type === 'shake') { roll += Math.sin(e.t * 30) * 0.13 * a; yawAdd += Math.sin(e.t * 30 + 1) * 0.12 * a; }
    if (e.type === 'sleep') { breathe += Math.sin(e.t * 1.6) * 0.03 * a; roll += 0.1 * a; pitchAdd += 0.12 * a; sink += 0.05 * a; bob *= 1 - a; yawAdd *= 1 - a; }
  }
  // 小劇場：姿勢偏移疊加；劇場中把圓圓慢慢轉回正面（道具在她面前），使用者拖曳時照常可轉、放開後再轉回
  let sx = 0, tx = 0, tz = 0;
  if (th && model) {
    const o = { pitch: 0, sink: 0, roll: 0, yaw: 0, x: 0, z: 0, sq: 0, sx: 0, idle: 1 };
    try { runTheatre(now, dt, o); } catch (e) { console.warn('[圓圓] theatre', e); th = null; hideProps(); }
    if (th) {
      if (!dragging) { const tgt = Math.round(yaw / TAU) * TAU; yaw += (tgt - yaw) * (1 - Math.exp(-dt * 5)); yawV = 0; }
      yawAdd *= 0.2; breathe *= o.idle; bob *= o.idle;
      pitchAdd += o.pitch; sink += o.sink; roll += o.roll; yawAdd += o.yaw; breathe -= o.sq; sx = o.sx; tx = o.x; tz = o.z;
    }
  }
  offX += (tx - offX) * (th ? 1 : 1 - Math.exp(-dt * 6)); offZ += (tz - offZ) * (th ? 1 : 1 - Math.exp(-dt * 6));
  if (poseG) {
    jumpG.position.set(offX, jump + bob, offZ);
    const sy = 1 - squash + breathe - sink, sxz = 1 + squash * 0.55 - breathe * 0.4 + sx;
    squashG.scale.set(sxz, sy, sxz);
    poseG.rotation.set(pitch + pitchAdd, yaw + yawAdd, roll, 'YXZ');
    const hs = Math.max(0.35, 1 - jump * 1.6);
    shadow.position.set(offX, 0.002, offZ);
    shadow.scale.set(shadow.userData.base[0] * hs, shadow.userData.base[1] * hs, 1);
    shadow.material.opacity = Math.max(0.25, 1 - jump * 2.2);
    if (rabbit && rabbit.visible) { rabbit.position.y = Math.abs(Math.sin(t * 2.6)) * 0.03; rabbit.rotation.z = Math.sin(t * 1.3) * 0.05; }
    shadow.visible = !!model;
  }
  // 臉部小動作：只改眼/嘴 mesh 的局部變形，與整體 pose 分開；出錯就停用臉部，不影響 tick 與劇場
  if (FACE.ok) { try { faceTick(dt); } catch (e) { faceDisable(e); } }
  if (faceCam) { try { aimFaceCam(); } catch (e) { faceCam = false; } }
  if (tagCam) { try { aimTagCam(); } catch (e) { tagCam = false; } }
  renderer.render(scene, camera);
}

// ======================= 臉部小動作（v6.2-face） =======================
// 眨眼 / 幸福瞇眼 / 睡覺閉眼 / 嘴巴小動作（嘟囔、舔鼻子、小哈欠、滿足抿嘴）/ 眼神飄移。
// 以 GLB mesh 名稱辨識（Toe_* 也用 Mouth_Line 材質，所以不能靠材質），每個 mesh 以原始 position/scale 為基準做相對變形。
const SQUINT_CUES = { feed: 'burp', water: 'happy', play: 'happy', clean: 'sparkle' };
const MOUTH_ACTS = ['mumble', 'lick', 'yawn', 'smile'];
let FACE = newFace(); // v6.4-pets：每隻寵物各一份（activateRig 時換上）
let faceCam = false, reducedMQ = null;
const shiftV = new Vector3();
try { reducedMQ = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null; } catch (e) { reducedMQ = null; }
const isReduced = () => { try { return !!(reducedMQ && reducedMQ.matches); } catch (e) { return false; } };
const rnd = (a, b) => a + Math.random() * (b - a);
function faceSafe(fn) { if (!FACE.ok) return; try { fn(); } catch (e) { faceDisable(e); } }

function setupFace(gscene) {
  const get = (n) => gscene.getObjectByName(n) || null;
  const snap = (o) => (o ? { o, p: o.position.clone(), s: o.scale.clone() } : null);
  for (const sd of ['L', 'R']) {
    const eye = get('Eye_' + sd), pupil = get('Pupil_' + sd);
    if (!eye || !pupil) { FACE.eyes = []; break; }
    const up = new Vector3(0, 1, 0).applyQuaternion(eye.quaternion).normalize();
    const right = new Vector3(1, 0, 0).applyQuaternion(eye.quaternion).normalize();
    const parts = [snap(pupil), snap(get('EyeHL_' + sd)), snap(get('EyeHL2_' + sd))].filter(Boolean);
    parts.forEach((p, i) => { p.hl = i > 0; p.rel = p.p.clone().sub(eye.position); p.along = p.rel.dot(up); });
    FACE.eyes.push({ eye: snap(eye), parts, up, right, R: eye.scale.x }); // 幾何是 ±1 的量化單位球 → 半徑 = scale
  }
  const ml = get('Mouth_-1'), mr = get('Mouth_1'), ph = get('Mouth_Philtrum');
  if (ml && mr) {
    const c = ml.position.clone().add(mr.position).multiplyScalar(0.5);
    const lobeH = ml.scale.y * 0.39; // ω 瓣半高（量化 y 範圍 ±12745/32767）
    FACE.mouth = { lobes: [snap(ml), snap(mr)], ph: snap(ph), c, R: Math.abs(mr.position.x - ml.position.x) / 2, lobeH };
    // 新道具：粉紅小舌頭（圓角扁橢圓）＋ 哈欠時的口腔（深玫瑰色小橢圓）；掛在 gscene 用 GLB 原始座標
    const tongue = new Mesh(new SphereGeometry(1, 20, 14), new MeshStandardMaterial({ color: 0xff7d98, roughness: 0.45 }));
    tongue.visible = false; tongue.renderOrder = 3; gscene.add(tongue);
    const hole = new Mesh(new SphereGeometry(1, 24, 14), new MeshStandardMaterial({ color: 0x5c1f2c, roughness: 0.85 }));
    hole.visible = false; gscene.add(hole);
    FACE.tongue = tongue; FACE.hole = hole;
  }
  FACE.ok = FACE.eyes.length === 2 || !!FACE.mouth;
  if (!FACE.ok) return; // 辨識不到：靜默跳過
  const red = isReduced();
  FACE.nextBlink = rnd(1.5, 3) * (red ? 2.2 : 1);
  FACE.nextMouth = rnd(5, 9); FACE.nextGaze = rnd(3, 6);
  // debug hook（驗證用）
  hook.faceState = () => ({
    ok: FACE.ok, eyes: FACE.eyes.length === 2, mouthMesh: !!FACE.mouth, eyeOpen: +FACE.open.toFixed(3),
    blinking: FACE.blinks.length > 0, squint: !!FACE.squint, mouth: FACE.act ? FACE.act.name : null,
    mouthU: FACE.act ? +cl(FACE.act.t / FACE.act.dur).toFixed(3) : null,
    gaze: { x: +FACE.gx.toFixed(3), y: +FACE.gy.toFixed(3) }, frozen: FACE.frozen, reduced: isReduced(),
    theatre: th ? th.kind : null, error: FACE.err,
  });
  hook.triggerFace = (name) => { let ok = false; faceSafe(() => { ok = faceTrigger(String(name || ''), true); }); return ok; };
  hook.freezeFace = (name) => { let ok = false; faceSafe(() => { ok = faceFreeze(name); }); return ok; };
  hook.zoomFace = (on) => { faceCam = !!on; if (!faceCam) resize(); return faceCam; };
}

function faceDisable(e) {
  FACE.err = String((e && e.message) || e); FACE.ok = false;
  console.warn('[圓圓] face disabled', e);
  try { applyEyes(1, 0, 0); applyMouth(MOUTH_REST); } catch (e2) { /* ignore */ }
}

// ----- 觸發 -----
function faceBlink(double) {
  const mk = (delay) => ({ t: -delay, c: rnd(0.12, 0.18), h: 0.05, o: rnd(0.18, 0.24) });
  if (FACE.blinks.length) return;
  FACE.blinks.push(mk(0));
  if (double) { const a = FACE.blinks[0]; FACE.blinks.push(mk(a.c + a.h + a.o + 0.08)); }
}
function faceSquint(hold = 0.6) { FACE.squint = { t: 0, hold }; }
function faceGaze(x, y, hold) { FACE.gaze = { x, y, t: 0, hold }; }
function faceLookAtScreen(x, y) {
  let gx, gy = 0;
  const yawT = poseG ? poseG.rotation.y : yaw, facing = Math.cos(yawT);
  if (Math.abs(facing) < 0.35) return; // 側身時看不出眼神，略過
  const h = (x != null && y != null) ? screenPos(0.72) : null;
  if (h) {
    const dx = x - h.x, dy = y - h.y, d = Math.hypot(dx, dy);
    if (d < 14) return; // 戳在臉正中：直視 + 瞇眼就好
    gx = dx / d * 0.22 * Math.sign(facing); gy = -dy / d * 0.18;
  } else { gx = (Math.random() < 0.5 ? -1 : 1) * 0.2; }
  faceGaze(gx, gy, 1.0);
}
function faceStartMouth(name, forced) {
  if (!FACE.mouth || MOUTH_ACTS.indexOf(name) < 0) return false;
  const n = Math.random() < 0.5 ? 2 : 3;
  const dur = { mumble: n * 0.32, lick: 0.55, yawn: 1.25, smile: 1.25 }[name];
  FACE.act = { name, t: 0, dur, n, forced: !!forced }; FACE.lastAct = name;
  return true;
}
function faceTrigger(name, forced) {
  const G = { left: [-0.22, 0], right: [0.22, 0], up: [0, 0.2], down: [0, -0.2], center: [0, 0] };
  if (name === 'blink') { faceBlink(false); return FACE.eyes.length === 2; }
  if (name === 'double-blink') { faceBlink(true); return FACE.eyes.length === 2; }
  if (name === 'squint') { faceSquint(); return FACE.eyes.length === 2; }
  if (name.startsWith('gaze-') && G[name.slice(5)]) { const g = G[name.slice(5)]; faceGaze(g[0], g[1], 1.2); return FACE.eyes.length === 2; }
  return faceStartMouth(name, forced);
}
// 凍結在某一幀（截圖用）：'closed'|'blink'、'squint'、'yawn'|'lick'|'mumble'|'smile'（停在高峰）、'gaze-left' 等；null/'' 解除
const FREEZE_U = { mumble: 0.5 / 2, lick: 0.5, yawn: 0.5, smile: 0.5 };
function faceFreeze(name) {
  FACE.blinks = []; FACE.squint = null; FACE.act = null; FACE.gaze = null;
  if (!name) { FACE.frozen = null; return true; }
  name = String(name);
  if (name === 'closed' || name === 'blink' || name === 'squint') { FACE.frozen = name; return FACE.eyes.length === 2; }
  if (name.startsWith('gaze-')) { if (!faceTrigger(name, true)) return false; FACE.gaze.t = 0.5; FACE.frozen = name; return true; }
  if (FREEZE_U[name] != null && faceStartMouth(name, true)) {
    const a = FACE.act; if (name === 'mumble') { a.n = 2; a.dur = 0.64; }
    a.t = FREEZE_U[name] * a.dur; FACE.frozen = name; return true;
  }
  return false;
}

// ----- 每幀 -----
function faceTick(dt) {
  const red = isReduced(), F = FACE, frozen = F.frozen;
  if (!frozen) {
    // 待機排程
    if ((F.nextBlink -= dt) <= 0) { faceBlink(Math.random() < (red ? 0.05 : 0.2)); F.nextBlink = rnd(2.5, 5) * (red ? 2.2 : 1); }
    if ((F.nextMouth -= dt) <= 0) {
      F.nextMouth = rnd(6, 12);
      if (!th && !red && !F.act && !dragging) {
        const w = { mumble: 3, lick: 2.5, yawn: look.sleepy ? 6 : 1.4, smile: 3 };
        if (F.lastAct) w[F.lastAct] *= 0.25; // 輪換：剛做過的降低機率
        let sum = 0; for (const k in w) sum += w[k];
        let r = Math.random() * sum, pick = 'smile';
        for (const k in w) { if ((r -= w[k]) <= 0) { pick = k; break; } }
        faceStartMouth(pick, false);
      }
    }
    if ((F.nextGaze -= dt) <= 0) {
      F.nextGaze = rnd(4, 9);
      if (!th && !red && !F.gaze && !dragging) {
        const a = Math.random() * TAU, m = rnd(0.15, 0.25);
        faceGaze(Math.cos(a) * m, Math.sin(a) * m * 0.7, rnd(0.8, 1.5));
      }
    }
  }
  // 劇場中暫停嘴巴隨機動作（強制觸發的除外）與隨機眼神；眨眼照常
  const gateT = th && !(F.act && F.act.forced) ? 0 : 1;
  F.gate += (gateT - F.gate) * (1 - Math.exp(-dt * 12));
  if (!frozen && F.act && th && !F.act.forced && F.gate < 0.03) F.act = null;

  // 眼睛開合 = min(眨眼, 瞇眼, 嘴巴動作帶動, 劇場)
  let open = 1;
  if (frozen === 'closed' || frozen === 'blink') open = 0.1;
  else if (frozen === 'squint') open = 0.35;
  if (!frozen) {
    if (F.blinks.length) {
      const b = F.blinks[0]; b.t += dt;
      for (let i = 1; i < F.blinks.length; i++) F.blinks[i].t += dt;
      if (b.t >= 0) {
        let c = 0;
        if (b.t < b.c) c = sm(b.t / b.c); else if (b.t < b.c + b.h) c = 1; else c = 1 - sm(cl((b.t - b.c - b.h) / b.o));
        open = Math.min(open, 1 - 0.9 * c);
        if (b.t >= b.c + b.h + b.o) F.blinks.shift();
      }
    }
    if (F.squint) {
      const q = F.squint; q.t += dt;
      const k = win(q.t, 0, 0.16, 0.16 + q.hold, 0.16 + q.hold + 0.28);
      open = Math.min(open, 1 - 0.65 * k);
      if (q.t > 0.16 + q.hold + 0.28) F.squint = null;
    }
  }
  if (th && th.sc.eyes && th.t != null) open = Math.min(open, th.sc.eyes(th.t));
  // 嘴巴
  let mo = MOUTH_REST;
  if (F.act) {
    const a = F.act; if (!frozen) a.t += dt;
    const u = cl(a.t / a.dur);
    mo = mouthPose(a, u, F.gate);
    if (mo.eye < 1) open = Math.min(open, mo.eye);
    if (!frozen && a.t >= a.dur) F.act = null;
  }
  // 眼神
  let tx = 0, ty = 0;
  if (F.gaze) {
    const g = F.gaze; if (!frozen) g.t += dt;
    if (g.t < g.hold) { tx = g.x; ty = g.y; } else if (!frozen) F.gaze = null;
    if (th && !frozen) { tx *= F.gate; ty *= F.gate; }
  }
  const kg = frozen ? 1 : 1 - Math.exp(-dt * 16);
  F.gx += (tx - F.gx) * kg; F.gy += (ty - F.gy) * kg;
  F.open = open;
  applyEyes(open, F.gx, F.gy);
  applyMouth(mo);
}

const MOUTH_REST = { sx: 1, sy: 1, dy: 0, hole: 0, tongue: null, eye: 1 };
function mouthPose(a, u, gate) {
  const o = { sx: 1, sy: 1, dy: 0, hole: 0, tongue: null, eye: 1 };
  if (a.name === 'mumble') { // 嘟囔：兩瓣微微開合 n 下
    const k = (0.5 - 0.5 * Math.cos(TAU * a.n * u)) * gate;
    o.sy = 1 + 0.35 * k; o.dy = -0.0012 * k;
  } else if (a.name === 'smile') { // 滿足抿嘴：橫向拉寬、微微上揚，停約 0.8 秒
    const k = win(u, 0, 0.18, 0.82, 1) * gate;
    o.sx = 1 + 0.4 * k; o.sy = 1 - 0.08 * k; o.dy = 0.0012 * k; o.eye = 1 - 0.3 * k;
  } else if (a.name === 'yawn') { // 小哈欠：嘴放大成小橢圓往下 + 瞇眼
    const k = win(u, 0, 0.3, 0.72, 1) * gate;
    o.sx = 1 + 0.45 * k; o.sy = 1 + 0.8 * k; o.dy = -0.007 * k; o.hole = k; o.eye = 1 - 0.62 * k;
    o.tongue = { k: k * 0.75, yawn: true };
  } else if (a.name === 'lick') { // 舔鼻子：快速伸出 → 往鼻子方向 → 縮回
    const out = win(u, 0, 0.22, 0.7, 1) * gate, up = win(u, 0.18, 0.42, 0.55, 0.85);
    o.tongue = { k: out, up }; o.sy = 1 + 0.25 * out; o.dy = -0.0015 * out;
  }
  return o;
}

function applyEyes(open, gx, gy) {
  for (const E of FACE.eyes) {
    const shift = shiftV.copy(E.right).multiplyScalar(gx * E.R).addScaledVector(E.up, gy * E.R);
    const e = E.eye;
    // 眼白（深色眼球）跟著移 60%，瞳孔/高光移 100%（眼神更明顯、不露出縫）
    e.o.position.copy(e.p).addScaledVector(shift, 0.6);
    e.o.scale.set(e.s.x, e.s.y * open, e.s.z);
    for (const p of E.parts) {
      // 往眼中心收：沿眼睛「上」軸的偏移量依開合縮放，不會整顆往下掉
      p.o.position.copy(e.p).add(p.rel).addScaledVector(E.up, -(1 - open) * p.along).add(shift);
      if (p.hl) {
        // 高光同步縮小：瞇眼（0.35）仍留一點亮點顯得開心，閉眼（≈0.1）時隱藏
        const hs = sm(ramp(open, 0.15, 0.5)) * (0.55 + 0.45 * sm(ramp(open, 0.35, 1)));
        p.o.visible = hs > 0.02;
        p.o.scale.set(p.s.x * Math.max(0.001, hs), p.s.y * Math.max(0.001, hs * (0.5 + 0.5 * open)), p.s.z * Math.max(0.001, hs));
      } else p.o.scale.set(p.s.x, p.s.y * open, p.s.z);
    }
  }
}

function applyMouth(m) {
  const M = FACE.mouth; if (!M) return;
  for (const L of M.lobes) {
    L.o.position.set(M.c.x + (L.p.x - M.c.x) * m.sx, L.p.y + m.dy - (m.sy - 1) * M.lobeH * 0.5, L.p.z);
    L.o.scale.set(L.s.x * m.sx, L.s.y * m.sy, L.s.z);
  }
  // 人中：嘴往下移時拉長，維持連著
  if (M.ph) {
    const ph = M.ph, half = ph.s.y, drop = Math.max(0, -m.dy);
    ph.o.scale.y = ph.s.y * (1 + drop / (2 * half));
    ph.o.position.y = ph.p.y - drop / 2;
  }
  const H = FACE.hole, T = FACE.tongue, r = M.R;
  if (H) {
    H.visible = m.hole > 0.02;
    if (H.visible) {
      const k = m.hole;
      H.position.set(M.c.x, M.c.y - 0.006 + m.dy * 0.9, M.c.z + 0.0015);
      H.scale.set(r * 1.05 * k + 0.0005, r * 1.15 * k + 0.0005, 0.0045 * k + 0.0005);
    }
  }
  if (T) {
    const tg = m.tongue;
    T.visible = !!tg && tg.k > 0.02;
    if (T.visible) {
      const k = tg.k;
      if (tg.yawn) { // 口腔底部露出一點舌頭
        T.position.set(M.c.x, M.c.y - 0.006 + m.dy * 0.9 - r * 0.6 * k, M.c.z + 0.004);
        T.scale.set(r * 0.75 * k + 0.0005, r * 0.45 * k + 0.0005, 0.003 * k + 0.0005);
        T.rotation.set(0, 0, 0);
      } else { // 舔鼻子：從嘴中間伸出（往下一點）→ 往上翹到鼻子下緣 → 縮回
        const up = tg.up || 0;
        T.position.set(M.c.x + 0.004 * up, M.c.y - 0.006 * k + 0.019 * up, M.c.z + 0.004 + 0.005 * up);
        T.scale.set(r * 0.62 * k + 0.0005, r * 0.95 * k + 0.0005, 0.0035 * k + 0.0005);
        T.rotation.set(-0.5 * up, 0, -0.25 * up);
      }
    }
  }
}

// 驗證截圖用：鏡頭貼近臉
function aimFaceCam() {
  if (FACE.eyes.length !== 2) return;
  const a = new Vector3(), b = new Vector3();
  FACE.eyes[0].eye.o.getWorldPosition(a); FACE.eyes[1].eye.o.getWorldPosition(b);
  a.add(b).multiplyScalar(0.5); a.y -= 0.04;
  camera.position.set(a.x, a.y + 0.03, a.z + 0.75);
  camera.lookAt(a); camera.updateProjectionMatrix();
}
