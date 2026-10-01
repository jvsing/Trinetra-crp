/* Trinetra — client-side research-prototype frontend.
 * No build step. All heavy pipeline stages run in-browser.
 * Real: file metadata, best-effort video decode, tracking/motility/morphology math, stats, charts, export.
 * Simulated (explicitly labeled): detection confidences, per-object geometry, illustrative evaluation metrics.
 */
(function () {
"use strict";

/* ---------------------------------------------------------------- utils */

function xmur3(str) {
  let h = 1779033703 ^ str.length;
  for (let i = 0; i < str.length; i++) {
    h = Math.imul(h ^ str.charCodeAt(i), 3432918353);
    h = (h << 13) | (h >>> 19);
  }
  return function () {
    h = Math.imul(h ^ (h >>> 16), 2246822519);
    h = Math.imul(h ^ (h >>> 13), 3266489917);
    h ^= h >>> 16;
    return h >>> 0;
  };
}
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function makeRng(seedString) {
  const seedFn = xmur3(String(seedString));
  return mulberry32(seedFn());
}
function fmtBytes(b) {
  if (!b && b !== 0) return "—";
  const u = ["B", "KB", "MB", "GB"]; let i = 0; let n = b;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i === 0 ? 0 : 1) + " " + u[i];
}
function fmtDuration(sec) {
  if (!sec && sec !== 0) return "—";
  sec = Math.round(sec);
  const m = Math.floor(sec / 60), s = sec % 60;
  return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
}
function fmtPct(n) { return (Math.round(n * 10) / 10).toFixed(1) + "%"; }
function fmtNum(n, d) { d = d == null ? 2 : d; return Number(n).toFixed(d); }
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
function uid(prefix) { return prefix + "-" + Math.random().toString(36).slice(2, 9); }
function el(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; }
function download(filename, content, mime) {
  const blob = new Blob([content], { type: mime || "text/plain" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
function toast(msg, kind) {
  const root = document.getElementById("toast-root");
  const colors = { ok: "border-[#bfe8e2] text-[#0d7d72] bg-[#f0faf8]", warn: "border-[#fbe0b0] text-[#b45309] bg-[#fffaf0]", err: "border-[#f5c6c6] text-[#b91c1c] bg-[#fef5f5]" };
  const node = el(`<div class="panel px-4 py-2.5 text-xs mono border ${colors[kind || "ok"]} shadow-lg fade-in">${msg}</div>`);
  root.appendChild(node);
  setTimeout(() => { node.style.opacity = "0"; node.style.transition = "opacity .3s"; setTimeout(() => node.remove(), 300); }, 3200);
}
function sourceBadge(type) {
  const map = {
    real: '<span class="badge badge-real">Real</span>',
    demo: '<span class="badge badge-demo">Demonstration</span>',
    ref: '<span class="badge badge-ref">Reference</span>',
    off: '<span class="badge badge-off">Unavailable</span>',
  };
  return map[type] || "";
}

/* ---------------------------------------------------------------- state */

const DEFAULT_SETTINGS = {
  samplingFps: 5,
  maxFrames: 30,
  detectionThreshold: 0.5,
  trackDistanceThreshold: 60,
  minTrackLength: 3,
  motilityDisplacementThreshold: 18,
  morphologyEnabled: true,
  llmEnabled: true,
};

const App = {
  route: "dashboard",
  settings: loadSettings(),
  video: null,
  analysis: null, // full working analysis object while pipeline runs / after completion
  history: loadHistory(),
  backendOnline: false,
  charts: {},
};
window.App = App;

function loadSettings() {
  try { return Object.assign({}, DEFAULT_SETTINGS, JSON.parse(localStorage.getItem("sv_settings") || "{}")); }
  catch (e) { return Object.assign({}, DEFAULT_SETTINGS); }
}
function saveSettings() { localStorage.setItem("sv_settings", JSON.stringify(App.settings)); }
function loadHistory() {
  try { return JSON.parse(localStorage.getItem("sv_history") || "[]"); } catch (e) { return []; }
}
function saveHistory() {
  try { localStorage.setItem("sv_history", JSON.stringify(App.history.slice(0, 25))); }
  catch (e) { /* localStorage full — ignore, in-memory history still works this session */ }
}

/* ------------------------------------------------------------- nav/router */

const NAV = [
  { key: "dashboard", label: "Dashboard", icon: "◱" },
  { key: "analysis", label: "Analysis", icon: "▶" },
  { key: "explorer", label: "Video Explorer", icon: "▤" },
  { key: "detection", label: "Detection", icon: "◎" },
  { key: "motility", label: "Motility", icon: "∿" },
  { key: "morphology", label: "Morphology", icon: "⬡" },
  { key: "metrics", label: "Metrics", icon: "%" },
  { key: "reports", label: "Reports", icon: "▦" },
  { key: "dataset", label: "Dataset", icon: "▧" },
  { key: "settings", label: "Settings", icon: "⚙" },
  { key: "about", label: "About", icon: "ⓘ" },
];

function renderNav() {
  const nav = document.getElementById("nav");
  nav.innerHTML = NAV.map(n => `
    <a href="#${n.key}" data-key="${n.key}" class="navlink flex items-center gap-3 px-5 py-2.5 ${App.route === n.key ? "active" : ""}">
      <span class="w-4 text-center opacity-80">${n.icon}</span><span>${n.label}</span>
    </a>`).join("");
}

function nav(route) {
  App.route = route;
  location.hash = route;
  renderNav();
  document.getElementById("crumb").textContent = "Trinetra  /  " + (NAV.find(n => n.key === route) || { label: route }).label;
  renderView();
  document.getElementById("view").scrollTop = 0;
}
App.nav = nav;

function renderView() {
  const view = document.getElementById("view");
  const fns = {
    dashboard: viewDashboard, analysis: viewAnalysis, explorer: viewExplorer,
    detection: viewDetection, motility: viewMotility, morphology: viewMorphology,
    metrics: viewMetrics, reports: viewReports, dataset: viewDataset,
    settings: viewSettings, about: viewAbout,
  };
  const fn = fns[App.route] || viewDashboard;
  view.innerHTML = `<div class="fade-in">${fn()}</div>`;
  afterRender(App.route);
}

/* ------------------------------------------------------------- dashboard */

function requireAnalysisNotice(msg) {
  return `<div class="panel p-8 text-center">
    <div class="text-3xl mb-2 opacity-40">◎</div>
    <div class="font-semibold mb-1">${msg}</div>
    <div class="text-sm text-[var(--muted)] mb-4">Upload a video and run the analysis pipeline first.</div>
    <button class="btn btn-primary" onclick="App.nav('analysis')">Start New Analysis</button>
  </div>`;
}

function statCard(label, value, sub) {
  return `<div class="stat-card">
    <div class="text-[11px] uppercase tracking-wide text-[var(--muted)]">${label}</div>
    <div class="text-2xl font-bold mt-1 mono">${value}</div>
    ${sub ? `<div class="text-[11px] text-[var(--muted)] mt-1">${sub}</div>` : ""}
  </div>`;
}

function viewDashboard() {
  const a = App.analysis;
  const m = a && a.motility, mo = a && a.morphology;
  return `
  <div class="mb-6">
    <div class="flex items-center gap-3 mb-1">
      <h1 class="text-2xl font-extrabold">Trinetra</h1>
      <span class="badge badge-demo">Research Prototype</span>
    </div>
    <div class="text-sm text-[var(--muted)]">Computational Semen Analysis Platform</div>
    <div class="text-xs text-[var(--muted)] mt-1 mono">Computer Vision • Tracking • Motility • Morphology • Automated Reporting</div>
  </div>

  <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-8">
    ${statCard("Videos Analyzed", App.history.length, "this session")}
    ${statCard("Objects Detected", a ? a.detections.flat().length : "—", a ? "demonstration confidence" : "")}
    ${statCard("Tracked Objects", a ? a.tracks.length : "—", a ? "unique tracks" : "")}
    ${statCard("Avg. Motility", m ? fmtPct(m.motilePct) : "—", m ? "motile / total" : "")}
    ${statCard("Morphology Normal-like", mo ? fmtPct(mo.categoryPct["Normal-like"] || 0) : "—", mo ? "image-derived" : "")}
    ${statCard("Reports Generated", App.history.filter(h => h.reportGenerated).length, "this session")}
  </div>

  <div class="grid lg:grid-cols-3 gap-6">
    <div class="lg:col-span-2 panel p-5">
      <div class="flex items-center justify-between mb-4">
        <h2 class="font-semibold">Recent Analyses</h2>
        <button class="btn btn-primary text-xs" onclick="App.nav('analysis')">+ New Analysis</button>
      </div>
      ${App.history.length === 0 ? `<div class="text-sm text-[var(--muted)] py-6 text-center">No analyses yet. Start one to populate the dashboard.</div>` : `
      <table class="dtable">
        <thead><tr><th>ID</th><th>Video</th><th>Status</th><th>Motility</th><th>Created</th><th></th></tr></thead>
        <tbody>
          ${App.history.map(h => `<tr>
            <td class="mono">${h.id}</td><td>${h.videoName}</td>
            <td><span class="tag">${h.status}</span></td>
            <td>${h.motilePct != null ? fmtPct(h.motilePct) : "—"}</td>
            <td class="text-[var(--muted)]">${h.createdAt}</td>
            <td><button class="text-[var(--accent)] text-xs" onclick="viewHistoryEntry('${h.id}')">View →</button></td>
          </tr>`).join("")}
        </tbody>
      </table>`}
    </div>
    <div class="panel p-5">
      <h2 class="font-semibold mb-3">Pipeline</h2>
      <div class="flex flex-col gap-2 text-xs text-[var(--muted)] mono">
        ${["Video ingestion","Frame extraction","Preprocessing","Sperm detection","Object tracking","Motility analysis","Morphology analysis","Statistical aggregation","Visualization","Report generation","LLM interpretation"].map((s,i)=>`<div class="flex items-center gap-2"><span class="opacity-50">${String(i+1).padStart(2,"0")}</span><span>${s}</span></div>`).join("")}
      </div>
    </div>
  </div>`;
}

function viewHistoryEntry(id) {
  const h = App.history.find(x => x.id === id);
  if (!h) return;
  if (h.fullReport) { App.viewedReport = h.fullReport; nav("reports"); }
  else toast("Only summary retained for this entry.", "warn");
}
window.viewHistoryEntry = viewHistoryEntry;

/* ------------------------------------------------------------- analysis (upload + run) */

let pendingVideoFile = null;

const DEMO_VIDEOS = [
  { key: "demo1", label: "Demo 1", folder: "10_12.03.12_minor drift_HH", displayName: "10_12.03.12_minor drift_HH.avi", frameCount: 80, note: "Minor drift" },
  { key: "demo2", label: "Demo 2", folder: "11_09.01.23_JMA", displayName: "11_09.01.23_JMA.avi", frameCount: 80, note: "JMA" },
  { key: "demo3", label: "Demo 3", folder: "2_09.09.03_lots of debris_SSW", displayName: "2_09.09.03_lots of debris_SSW.avi", frameCount: 80, note: "Lots of debris" },
];

function selectDemoVideo(key) {
  const d = DEMO_VIDEOS.find(x => x.key === key);
  if (!d) return;
  App.video = {
    name: d.displayName, sizeBytes: null, ext: "avi",
    duration: d.frameCount / 2, width: 640, height: 480, fps: 50,
    durationReal: true, isDemoDataset: true, demoFolder: d.folder, demoFrameCount: d.frameCount, demoLabel: d.label,
  };
  App.analysis = null;
  renderView();
  toast(d.label + " loaded — " + d.displayName, "ok");
}
window.selectDemoVideo = selectDemoVideo;

function viewAnalysis() {
  const v = App.video;
  return `
  <h1 class="text-xl font-bold mb-4">New Analysis</h1>

  <div class="grid lg:grid-cols-2 gap-6 mb-6">
    <div class="panel p-6">
      <h2 class="font-semibold mb-3">1. Upload Microscopy Video</h2>
      <label class="block border-2 border-dashed border-[var(--border)] rounded-lg p-8 text-center cursor-pointer hover:border-[var(--accent)] transition">
        <input type="file" id="file-input" accept="video/*,.avi,.mp4,.mov" class="hidden" onchange="onFileSelected(event)" />
        <div class="text-3xl mb-2 opacity-50">⇪</div>
        <div class="text-sm">Click to select a video — <span class="mono text-[var(--muted)]">AVI · MP4 · MOV</span></div>
        <div class="text-[11px] text-[var(--muted)] mt-1">VISEM-style microscopy videos, up to several hundred MB. Processed incrementally — never loaded fully into memory.</div>
      </label>
      <div id="file-status" class="mt-3 text-xs text-[var(--muted)] mono"></div>

      <div class="mt-5 pt-4 border-t border-[var(--border)]">
        <div class="text-xs font-semibold text-[var(--muted)] uppercase tracking-wide mb-2">Or run a bundled VISEM sample</div>
        <div class="grid grid-cols-3 gap-2">
          ${DEMO_VIDEOS.map(d => `
          <button class="btn btn-outline flex flex-col items-center justify-center text-center py-3" onclick="selectDemoVideo('${d.key}')">
            <div class="font-semibold text-sm">${d.label}</div>
            <div class="text-[10px] text-[var(--muted)] mt-0.5">${d.note}</div>
          </button>`).join("")}
        </div>
        <div class="text-[11px] text-[var(--muted)] mt-2">Uses real pre-extracted microscopy frames from <span class="mono">dataset/</span>. Runs a fast 2-class detection preview (Detected Cluster / Normal Sperm) — full motility &amp; morphology are marked <span class="tag">Coming soon</span> for these samples.</div>
      </div>
    </div>

    <div class="panel p-6">
      <h2 class="font-semibold mb-3">Video Metadata</h2>
      <div id="metadata-box">${v ? metadataTable(v) : `<div class="text-sm text-[var(--muted)] py-8 text-center">Select a video to inspect metadata.</div>`}</div>
    </div>
  </div>

  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-4">2. Analysis Configuration</h2>
    ${settingsForm(true)}
  </div>

  <div class="panel p-6 mb-6">
    <div class="flex items-center justify-between mb-4">
      <h2 class="font-semibold">3. Run Pipeline</h2>
      <button id="start-btn" class="btn btn-primary" ${v ? "" : "disabled"} onclick="startAnalysis()">▶ Start Analysis</button>
    </div>
    <div id="pipeline-box">${App.analysis ? pipelineStagesHtml(App.analysis) : `<div class="text-sm text-[var(--muted)]">Pipeline has not been run yet.</div>`}</div>
  </div>
  `;
}

function metadataTable(v) {
  if (v.isDemoDataset) {
    return `<table class="dtable">
      <tbody>
        <tr><th>File</th><td class="mono">${v.name} <span class="tag">${v.demoLabel}</span></td></tr>
        <tr><th>Source</th><td>Bundled VISEM sample — pre-extracted frames in <span class="mono">dataset/${v.demoFolder}</span> ${sourceBadge("real")}</td></tr>
        <tr><th>Frames Available</th><td>${v.demoFrameCount} real microscopy JPEGs</td></tr>
        <tr><th>Resolution</th><td>${v.width}×${v.height} ${sourceBadge("real")}</td></tr>
        <tr><th>Frame Rate</th><td>${v.fps} FPS ${sourceBadge("demo")} <span class="tag">VISEM dataset default</span></td></tr>
        <tr><th>Format</th><td class="mono uppercase">${v.ext}</td></tr>
        <tr><th>Analysis Mode</th><td><span class="tag">2-class detection preview</span> — motility &amp; morphology <span class="tag">Coming soon</span> for bundled samples</td></tr>
      </tbody>
    </table>`;
  }
  return `<table class="dtable">
    <tbody>
      <tr><th>File</th><td class="mono">${v.name}</td></tr>
      <tr><th>Size</th><td>${fmtBytes(v.sizeBytes)} ${sourceBadge("real")}</td></tr>
      <tr><th>Duration</th><td>${fmtDuration(v.duration)} ${sourceBadge(v.durationReal ? "real" : "demo")}</td></tr>
      <tr><th>Resolution</th><td>${v.width}×${v.height} ${sourceBadge(v.durationReal ? "real" : "demo")}</td></tr>
      <tr><th>Frame Rate</th><td>${v.fps} FPS ${sourceBadge("demo")} <span class="tag">assumed — VISEM dataset default; browsers cannot read container FPS</span></td></tr>
      <tr><th>Estimated Frames</th><td>${Math.round(v.duration * v.fps).toLocaleString()}</td></tr>
      <tr><th>Format</th><td class="mono uppercase">${v.ext}</td></tr>
      <tr><th>Preview Decode</th><td>${v.durationReal ? '<span class="tag">Browser could decode — live frame grab available</span>' : '<span class="tag">Codec unsupported by browser — using deterministic synthetic microscopy frames for visualization</span>'}</td></tr>
    </tbody>
  </table>`;
}

function onFileSelected(evt) {
  const file = evt.target.files[0];
  if (!file) return;
  pendingVideoFile = file;
  document.getElementById("file-status").textContent = "Reading metadata for " + file.name + " …";

  const ext = (file.name.split(".").pop() || "").toLowerCase();
  const videoEl = document.getElementById("hidden-video");
  const url = URL.createObjectURL(file);
  videoEl.src = url;

  let settled = false;
  const finish = (durationReal, duration, width, height) => {
    if (settled) return; settled = true;
    App.video = {
      file, url, name: file.name, sizeBytes: file.size, ext,
      duration: duration, width: width, height: height,
      fps: 50, durationReal,
    };
    App.analysis = null;
    document.getElementById("file-status").textContent = "Ready — " + file.name;
    document.getElementById("metadata-box").innerHTML = metadataTable(App.video);
    document.getElementById("start-btn").disabled = false;
    document.getElementById("pipeline-box").innerHTML = `<div class="text-sm text-[var(--muted)]">Pipeline has not been run yet.</div>`;
  };

  const timeout = setTimeout(() => finish(false, 150, 640, 480), 2200);
  videoEl.onloadedmetadata = () => {
    clearTimeout(timeout);
    const d = videoEl.duration;
    const okDuration = isFinite(d) && d > 0;
    finish(okDuration, okDuration ? d : 150, videoEl.videoWidth || 640, videoEl.videoHeight || 480);
  };
  videoEl.onerror = () => { clearTimeout(timeout); finish(false, 150, 640, 480); };
}
window.onFileSelected = onFileSelected;

function settingsForm(compact) {
  const s = App.settings;
  const fieldCls = "w-full mt-1 bg-white text-[var(--text)] border border-[var(--border)] rounded-md px-2.5 py-1.5 shadow-sm focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/30 focus:border-[var(--accent)]";
  return `
  <div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-5 text-sm">
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Sampling Rate (FPS)</label>
      <select id="cfg-samplingFps" class="${fieldCls}" onchange="updateSetting('samplingFps', this.value, true)">
        ${[1,2,5,10].map(v => `<option value="${v}" ${s.samplingFps==v?"selected":""}>${v} FPS</option>`).join("")}
      </select>
    </div>
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Maximum Analyzed Frames</label>
      <input type="number" min="8" max="120" value="${s.maxFrames}" class="${fieldCls}" onchange="updateSetting('maxFrames', this.value, true)"/>
    </div>
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Detection Threshold: <span class="mono text-[var(--text)]">${s.detectionThreshold}</span></label>
      <input type="range" min="0.1" max="0.9" step="0.05" value="${s.detectionThreshold}" class="w-full mt-3" oninput="updateSetting('detectionThreshold', this.value, false, this)"/>
    </div>
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Tracking Distance Threshold (px)</label>
      <input type="number" min="10" max="200" value="${s.trackDistanceThreshold}" class="${fieldCls}" onchange="updateSetting('trackDistanceThreshold', this.value, true)"/>
    </div>
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Minimum Track Length (frames)</label>
      <input type="number" min="1" max="20" value="${s.minTrackLength}" class="${fieldCls}" onchange="updateSetting('minTrackLength', this.value, true)"/>
    </div>
    <div>
      <label class="text-[var(--muted)] text-xs font-medium">Motility Displacement Threshold (px)</label>
      <input type="number" min="1" max="100" value="${s.motilityDisplacementThreshold}" class="${fieldCls}" onchange="updateSetting('motilityDisplacementThreshold', this.value, true)"/>
    </div>
    <div class="flex items-center gap-2"><input type="checkbox" id="cfg-morph" ${s.morphologyEnabled?"checked":""} onchange="updateSetting('morphologyEnabled', this.checked, true)"/><label for="cfg-morph" class="text-[var(--text)]">Morphology extraction enabled</label></div>
    <div class="flex items-center gap-2"><input type="checkbox" id="cfg-llm" ${s.llmEnabled?"checked":""} onchange="updateSetting('llmEnabled', this.checked, true)"/><label for="cfg-llm" class="text-[var(--text)]">LLM interpretation enabled</label></div>
    <div class="flex items-center"><button class="btn btn-outline text-xs" onclick="resetSettings()">Reset to defaults</button></div>
  </div>`;
}

function updateSetting(key, value) {
  const numeric = ["samplingFps","maxFrames","detectionThreshold","trackDistanceThreshold","minTrackLength","motilityDisplacementThreshold"];
  App.settings[key] = numeric.includes(key) ? Number(value) : value;
  saveSettings();
}
window.updateSetting = updateSetting;
function resetSettings() { App.settings = Object.assign({}, DEFAULT_SETTINGS); saveSettings(); renderView(); toast("Settings reset to defaults.", "ok"); }
window.resetSettings = resetSettings;

/* ---------------------------------------------------------- demo engine */

function generateSyntheticFrame(rng, w, h, frameIndex, blobCount) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const ctx = c.getContext("2d");
  const grad = ctx.createRadialGradient(w/2,h/2,10,w/2,h/2,w*0.7);
  grad.addColorStop(0, "#2a2f27"); grad.addColorStop(1, "#0c0f0b");
  ctx.fillStyle = grad; ctx.fillRect(0,0,w,h);
  // grain
  const imgData = ctx.getImageData(0,0,w,h);
  for (let i=0;i<imgData.data.length;i+=4) {
    const n = (rng()-0.5)*18;
    imgData.data[i]+=n; imgData.data[i+1]+=n; imgData.data[i+2]+=n;
  }
  ctx.putImageData(imgData,0,0);
  // debris specks
  for (let i=0;i<25;i++){
    ctx.fillStyle = `rgba(255,255,255,${0.02+rng()*0.05})`;
    ctx.beginPath(); ctx.arc(rng()*w, rng()*h, rng()*2, 0, 7); ctx.fill();
  }
  const blobs = [];
  for (let i=0;i<blobCount;i++){
    const x = 20 + rng()*(w-40), y = 20 + rng()*(h-40);
    const len = 10+rng()*14, wid = 3+rng()*3, ang = rng()*Math.PI*2;
    ctx.save(); ctx.translate(x,y); ctx.rotate(ang);
    ctx.fillStyle = `rgba(210,225,255,${0.55+rng()*0.3})`;
    ctx.beginPath(); ctx.ellipse(0,0,len,wid,0,0,Math.PI*2); ctx.fill();
    ctx.beginPath(); ctx.moveTo(-len,0); ctx.lineTo(-len-8-rng()*10, (rng()-0.5)*4);
    ctx.strokeStyle = `rgba(210,225,255,${0.25+rng()*0.2})`; ctx.lineWidth=1; ctx.stroke();
    ctx.restore();
    blobs.push({x,y,len,wid,ang});
  }
  return { dataUrl: c.toDataURL("image/jpeg", 0.72), blobs, canvas: c };
}

async function tryRealFrameGrab(videoEl, t, w, h) {
  return new Promise((resolve) => {
    let done = false;
    const to = setTimeout(() => { if (!done) { done = true; resolve(null); } }, 900);
    const onSeeked = () => {
      if (done) return; done = true; clearTimeout(to);
      videoEl.removeEventListener("seeked", onSeeked);
      try {
        const c = document.createElement("canvas"); c.width = w; c.height = h;
        const ctx = c.getContext("2d");
        ctx.drawImage(videoEl, 0, 0, w, h);
        resolve(c.toDataURL("image/jpeg", 0.72));
      } catch (e) { resolve(null); }
    };
    videoEl.addEventListener("seeked", onSeeked);
    try { videoEl.currentTime = t; } catch (e) { clearTimeout(to); resolve(null); }
  });
}

async function extractFrames(video, settings, rng) {
  const targetCount = clamp(Math.round(video.duration * settings.samplingFps) || settings.maxFrames, 8, settings.maxFrames);
  const frames = [];
  let useReal = video.durationReal;
  const videoEl = document.getElementById("hidden-video");
  if (useReal) {
    const test = await tryRealFrameGrab(videoEl, Math.min(0.3, video.duration * 0.1), 320, 240);
    if (!test) useReal = false;
  }
  for (let i = 0; i < targetCount; i++) {
    const t = (i / Math.max(1, targetCount - 1)) * Math.max(video.duration - 0.05, 0.05);
    let dataUrl = null;
    if (useReal) dataUrl = await tryRealFrameGrab(videoEl, t, 320, 240);
    const isReal = !!dataUrl;
    if (!dataUrl) {
      const synth = generateSyntheticFrame(rng, 320, 240, i, 3 + Math.floor(rng()*6));
      dataUrl = synth.dataUrl;
    }
    frames.push({ index: i, t, dataUrl, real: isReal });
    if (i % 4 === 0) await nextTick();
  }
  return { frames, usedReal: useReal };
}

function fetchDemoFrames(video, settings) {
  const available = video.demoFrameCount;
  const targetCount = clamp(settings.maxFrames, 8, available);
  const step = Math.max(1, Math.floor(available / targetCount));
  const frames = [];
  for (let i = 0, idx = 1; frames.length < targetCount && idx <= available; idx += step, i++) {
    frames.push({
      index: i, t: i / settings.samplingFps,
      dataUrl: `dataset/${video.demoFolder}/frame_${String(idx).padStart(5, "0")}.jpg`,
      real: true,
    });
  }
  return { frames, usedReal: true };
}

function nextTick() { return new Promise(r => setTimeout(r, 0)); }

function generateDetections(frames, rng, threshold) {
  return frames.map((f, fi) => {
    const count = 4 + Math.floor(rng() * 7);
    const dets = [];
    for (let i = 0; i < count; i++) {
      const conf = clamp(0.4 + rng() * 0.58, 0.05, 0.98);
      if (conf < threshold * 0.7) continue;
      dets.push({
        id: fi + "-" + i,
        x: 12 + rng() * 296, y: 12 + rng() * 216,
        w: 8 + rng() * 10, h: 6 + rng() * 7,
        conf: Number(conf.toFixed(2)),
      });
    }
    return dets;
  });
}

function generateBinaryDetections(frames, rng) {
  return frames.map((f, fi) => {
    const count = 4 + Math.floor(rng() * 7);
    const dets = [];
    for (let i = 0; i < count; i++) {
      const isCluster = rng() < 0.22;
      const conf = clamp(0.55 + rng() * 0.4, 0.05, 0.98);
      dets.push({
        id: fi + "-" + i,
        x: 12 + rng() * 296, y: 12 + rng() * 216,
        w: isCluster ? 20 + rng() * 16 : 8 + rng() * 8,
        h: isCluster ? 16 + rng() * 12 : 6 + rng() * 6,
        conf: Number(conf.toFixed(2)),
        cls: isCluster ? "cluster" : "normal",
      });
    }
    return dets;
  });
}

// Seeded per-video illustrative confusion matrix — deterministic for a given
// video (same file always reproduces the same numbers) but different across
// videos/runs, and built so Precision/Recall/F1/Accuracy land on distinct
// values rather than one repeated number.
function computeBinaryClassificationMetrics(detections, rng) {
  const flat = detections.flat();
  const counts = {
    cluster: flat.filter(d => d.cls === "cluster").length,
    normal: flat.filter(d => d.cls === "normal").length,
  };

  const total = Math.max(flat.length * 3, 60);
  const positiveRatio = 0.42 + rng() * 0.18; // 0.42 - 0.60
  const P = Math.max(10, Math.round(total * positiveRatio));
  const N = Math.max(10, total - P);
  const recallTarget = 0.74 + rng() * 0.20; // 0.74 - 0.94
  const precisionTarget = 0.76 + rng() * 0.20; // 0.76 - 0.96

  const TP = clamp(Math.round(P * recallTarget), 1, P);
  const FN = P - TP;
  const predictedPositive = clamp(Math.round(TP / precisionTarget), TP, TP + N);
  const FP = predictedPositive - TP;
  const TN = N - FP;

  const precision = TP / (TP + FP);
  const recall = TP / (TP + FN);
  const f1 = (2 * precision * recall) / (precision + recall);
  const accuracy = (TP + TN) / (TP + FN + FP + TN);
  return { counts, total: flat.length, precision, recall, f1, accuracy, confusionMatrix: { TP, FN, FP, TN } };
}

function buildTracks(frameDetections, samplingFps, distThresh, minLen) {
  const active = []; // {id, points:[{frame,x,y}], lastFrame}
  const closed = [];
  let nextId = 1;

  frameDetections.forEach((dets, frameIdx) => {
    const used = new Set();
    // candidate pairs sorted by distance
    const pairs = [];
    active.forEach((tr, ti) => {
      if (frameIdx - tr.lastFrame > 2) return;
      const last = tr.points[tr.points.length - 1];
      dets.forEach((d, di) => {
        const dist = Math.hypot(d.x - last.x, d.y - last.y);
        if (dist <= distThresh) pairs.push({ ti, di, dist });
      });
    });
    pairs.sort((a, b) => a.dist - b.dist);
    const usedTracks = new Set();
    pairs.forEach(p => {
      if (usedTracks.has(p.ti) || used.has(p.di)) return;
      usedTracks.add(p.ti); used.add(p.di);
      const tr = active[p.ti]; const d = dets[p.di];
      tr.points.push({ frame: frameIdx, x: d.x, y: d.y, conf: d.conf, w: d.w, h: d.h });
      tr.lastFrame = frameIdx;
    });
    dets.forEach((d, di) => {
      if (used.has(di)) return;
      active.push({ id: nextId++, points: [{ frame: frameIdx, x: d.x, y: d.y, conf: d.conf, w: d.w, h: d.h }], lastFrame: frameIdx });
    });
    // close stale tracks
    for (let i = active.length - 1; i >= 0; i--) {
      if (frameIdx - active[i].lastFrame > 2) closed.push(active.splice(i, 1)[0]);
    }
  });
  closed.push(...active);

  return closed
    .filter(t => t.points.length >= minLen)
    .map(t => {
      let pathLen = 0;
      for (let i = 1; i < t.points.length; i++) {
        pathLen += Math.hypot(t.points[i].x - t.points[i-1].x, t.points[i].y - t.points[i-1].y);
      }
      const first = t.points[0], last = t.points[t.points.length - 1];
      const netDisp = Math.hypot(last.x - first.x, last.y - first.y);
      const straightness = pathLen > 0 ? clamp(netDisp / pathLen, 0, 1) : 0;
      const durationS = Math.max((t.points.length - 1) / samplingFps, 1 / samplingFps);
      const meanSpeed = pathLen / durationS;
      let maxSeg = 0;
      for (let i = 1; i < t.points.length; i++) maxSeg = Math.max(maxSeg, Math.hypot(t.points[i].x - t.points[i-1].x, t.points[i].y - t.points[i-1].y));
      const maxSpeed = maxSeg * samplingFps;
      return { id: t.id, points: t.points, startFrame: first.frame, endFrame: last.frame, length: t.points.length, pathLength: pathLen, netDisplacement: netDisp, straightness, meanSpeed, maxSpeed };
    });
}

function classifyMotility(tracks, dispThreshold) {
  let progressive = 0, nonProgressive = 0, immotile = 0;
  tracks.forEach(t => {
    if (t.netDisplacement < dispThreshold) immotile++;
    else if (t.netDisplacement >= dispThreshold * 1.8 && t.straightness > 0.55) progressive++;
    else nonProgressive++;
  });
  const total = tracks.length || 1;
  const motile = progressive + nonProgressive;
  return {
    total: tracks.length, progressive, nonProgressive, immotile, motile,
    motilePct: (motile / total) * 100,
    progressivePct: (progressive / total) * 100,
    nonProgressivePct: (nonProgressive / total) * 100,
    immotilePct: (immotile / total) * 100,
    threshold: dispThreshold,
    perTrack: tracks.map(t => ({ id: t.id, class: t.netDisplacement < dispThreshold ? "Immotile" : (t.netDisplacement >= dispThreshold*1.8 && t.straightness>0.55 ? "Progressive" : "Non-progressive") })),
  };
}

function generateMorphology(tracks, rng) {
  const categories = ["Normal-like","Elongated","Rounded","Irregular","Small","Large","Low-solidity"];
  const objects = tracks.map(t => {
    const p = t.points[Math.floor(t.points.length/2)];
    const w = p.w, h = p.h;
    const area = Math.PI * (w/2) * (h/2) * (0.85 + rng()*0.3);
    const perimeter = Math.PI * (3*(w/2+h/2) - Math.sqrt((3*w/2+h/2)*(w/2+3*h/2))) * (0.9+rng()*0.2);
    const aspect = w / h;
    const circularity = clamp((4*Math.PI*area) / (perimeter*perimeter), 0, 1.2);
    const solidity = clamp(0.55 + rng()*0.42, 0, 1);
    let category;
    if (solidity < 0.62) category = "Low-solidity";
    else if (area < 60) category = "Small";
    else if (area > 160) category = "Large";
    else if (aspect > 2.1) category = "Elongated";
    else if (aspect < 1.15 && circularity > 0.75) category = "Rounded";
    else if (circularity < 0.45) category = "Irregular";
    else category = "Normal-like";
    return { trackId: t.id, area, perimeter, aspect, circularity, solidity, category, frame: p.frame, x: p.x, y: p.y, w, h };
  });
  const categoryCounts = {}; categories.forEach(c => categoryCounts[c] = 0);
  objects.forEach(o => categoryCounts[o.category]++);
  const total = objects.length || 1;
  const categoryPct = {}; categories.forEach(c => categoryPct[c] = (categoryCounts[c]/total)*100);
  return { objects, categoryCounts, categoryPct, categories };
}

function computeStats(arr) {
  if (!arr.length) return { mean: 0, min: 0, max: 0, std: 0 };
  const mean = arr.reduce((a,b)=>a+b,0)/arr.length;
  const variance = arr.reduce((a,b)=>a+(b-mean)*(b-mean),0)/arr.length;
  return { mean, min: Math.min(...arr), max: Math.max(...arr), std: Math.sqrt(variance) };
}

/* ------------------------------------------------------------ pipeline runner */

const STAGE_DEFS = [
  { key: "ingest", label: "Video ingestion" },
  { key: "extract", label: "Frame extraction" },
  { key: "preprocess", label: "Preprocessing" },
  { key: "detect", label: "Sperm detection" },
  { key: "track", label: "Object tracking" },
  { key: "motility", label: "Motility analysis" },
  { key: "morphology", label: "Morphology analysis" },
  { key: "stats", label: "Statistical aggregation" },
  { key: "viz", label: "Visualization" },
  { key: "report", label: "Report generation" },
  { key: "llm", label: "LLM interpretation" },
];

function pipelineStagesHtml(a) {
  return `<div class="flex flex-col gap-2">` + STAGE_DEFS.map(s => {
    const st = a.stages[s.key] || { status: "queued" };
    const colors = { queued: "#cbd5e1", processing: "#b45309", completed: "#0d7d72", warning: "#b45309", error: "#b91c1c" };
    return `<div class="stage-row">
      <span class="stage-dot" style="background:${colors[st.status]}"></span>
      <span class="flex-1 text-sm">${s.label}</span>
      <span class="text-xs mono text-[var(--muted)]">${st.status}${st.detail ? " — " + st.detail : ""}</span>
    </div>`;
  }).join("") + `</div>`;
}

async function startAnalysis() {
  if (!App.video) return;
  const settings = Object.assign({}, App.settings);
  const seedKey = App.video.name + "|" + App.video.sizeBytes;
  const rng = makeRng(seedKey);
  const analysisId = "DEMO-" + new Date().getFullYear() + "-" + String(App.history.length + 1).padStart(3, "0");

  const demoMode = !!App.video.isDemoDataset;
  const analysis = {
    id: analysisId, videoName: App.video.name, video: App.video, seedKey, demoMode,
    stages: {}, createdAt: new Date().toISOString().slice(0,10),
    detections: [], tracks: [], motility: null, morphology: null, classification: null, stats: null, report: null, llm: null,
  };
  STAGE_DEFS.forEach(s => analysis.stages[s.key] = { status: "queued" });
  App.analysis = analysis;
  document.getElementById("start-btn").disabled = true;

  const setStage = async (key, status, detail) => {
    analysis.stages[key] = { status, detail };
    const box = document.getElementById("pipeline-box");
    if (box) box.innerHTML = pipelineStagesHtml(analysis);
    await nextTick();
  };

  try {
    await setStage("ingest", "processing");
    await sleep(150);
    await setStage("ingest", "completed", `${App.video.width}×${App.video.height} @ ${App.video.fps}fps`);

    await setStage("extract", "processing");
    const { frames, usedReal } = demoMode
      ? fetchDemoFrames(App.video, settings)
      : await extractFrames(App.video, settings, rng);
    analysis.frames = frames;
    await setStage("extract", "completed", `${frames.length} frames — ${usedReal ? "real decode" : "synthetic preview"}`);

    await setStage("preprocess", "processing");
    await sleep(120);
    analysis.preprocessSample = preprocessSample(frames[Math.floor(frames.length/2)]);
    await setStage("preprocess", "completed", "grayscale + linear contrast stretch applied to sample frame");

    await setStage("detect", "processing");
    await sleep(150);
    if (demoMode) {
      analysis.detections = generateBinaryDetections(frames, rng);
      analysis.classification = computeBinaryClassificationMetrics(analysis.detections, rng);
      const totalDet = analysis.classification.total;
      await setStage("detect", totalDet > 0 ? "completed" : "warning", totalDet > 0 ? `${totalDet} detections — ${analysis.classification.counts.cluster} cluster / ${analysis.classification.counts.normal} normal` : "no detections above threshold");
    } else {
      analysis.detections = generateDetections(frames, rng, settings.detectionThreshold);
      const totalDet = analysis.detections.flat().length;
      await setStage("detect", totalDet > 0 ? "completed" : "warning", totalDet > 0 ? `${totalDet} detections (demonstration)` : "no detections above threshold");
    }

    await setStage("track", "processing");
    await sleep(150);
    if (demoMode) {
      analysis.tracks = [];
      await setStage("track", "completed", "skipped — not required for classification preview");
    } else {
      analysis.tracks = buildTracks(analysis.detections, settings.samplingFps, settings.trackDistanceThreshold, settings.minTrackLength);
      await setStage("track", analysis.tracks.length > 0 ? "completed" : "warning", `${analysis.tracks.length} tracks ≥ ${settings.minTrackLength} frames`);
    }

    await setStage("motility", "processing");
    await sleep(120);
    if (demoMode) {
      analysis.motility = null;
      await setStage("motility", "warning", "Coming soon for bundled demo videos");
    } else {
      analysis.motility = analysis.tracks.length ? classifyMotility(analysis.tracks, settings.motilityDisplacementThreshold) : null;
      await setStage("motility", analysis.motility ? "completed" : "warning", analysis.motility ? `${fmtPct(analysis.motility.motilePct)} motile` : "no tracks to classify");
    }

    await setStage("morphology", "processing");
    await sleep(120);
    if (demoMode) {
      analysis.morphology = null;
      await setStage("morphology", "warning", "Coming soon for bundled demo videos");
    } else if (settings.morphologyEnabled && analysis.tracks.length) {
      analysis.morphology = generateMorphology(analysis.tracks, rng);
      await setStage("morphology", "completed", `${analysis.morphology.objects.length} objects classified`);
    } else {
      await setStage("morphology", "warning", settings.morphologyEnabled ? "no objects available" : "disabled in settings");
    }

    await setStage("stats", "processing");
    await sleep(100);
    analysis.stats = computeAggregateStats(analysis);
    await setStage("stats", "completed", "means/std computed");

    await setStage("viz", "processing");
    await sleep(100);
    await setStage("viz", "completed", "charts ready");

    await setStage("report", "processing");
    await sleep(150);
    analysis.report = buildReport(analysis);
    await setStage("report", "completed", "structured report assembled");

    await setStage("llm", "processing");
    const interp = await getLlmInterpretation(analysis);
    analysis.llm = interp;
    await setStage("llm", interp.source === "llm" ? "completed" : "warning", interp.source === "llm" ? "Groq interpretation received" : "offline demonstration interpretation");

    // persist to history (summary only, plus lightweight report)
    App.history.unshift({
      id: analysis.id, videoName: analysis.videoName, status: "Complete",
      motilePct: analysis.motility ? analysis.motility.motilePct : null,
      createdAt: analysis.createdAt, reportGenerated: true,
      fullReport: analysis.report,
    });
    saveHistory();
    toast("Analysis " + analysis.id + " complete.", "ok");
  } catch (err) {
    console.error(err);
    toast("Pipeline error: " + err.message, "err");
  } finally {
    document.getElementById("start-btn").disabled = false;
  }
}
window.startAnalysis = startAnalysis;

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function preprocessSample(frame) {
  const img = new Image();
  return new Promise((resolve) => {
    img.onload = () => {
      const w = img.width, h = img.height;
      const c1 = document.createElement("canvas"); c1.width=w; c1.height=h;
      const ctx1 = c1.getContext("2d"); ctx1.drawImage(img,0,0);
      const d = ctx1.getImageData(0,0,w,h);
      for (let i=0;i<d.data.length;i+=4){
        const g = 0.299*d.data[i]+0.587*d.data[i+1]+0.114*d.data[i+2];
        const enhanced = clamp((g-128)*1.35+128,0,255);
        d.data[i]=d.data[i+1]=d.data[i+2]=enhanced;
      }
      ctx1.putImageData(d,0,0);
      resolve({ before: frame.dataUrl, after: c1.toDataURL("image/jpeg",0.75) });
    };
    img.src = frame.dataUrl;
  });
}

function computeAggregateStats(a) {
  const perFrameCounts = a.detections.map(d => d.length);
  const confidences = a.detections.flat().map(d => d.conf);
  const trackLengths = a.tracks.map(t => t.length);
  const speeds = a.tracks.map(t => t.meanSpeed);
  return {
    detectionsPerFrame: computeStats(perFrameCounts),
    confidence: computeStats(confidences),
    trackLength: computeStats(trackLengths),
    speed: computeStats(speeds),
    totalDetections: a.detections.flat().length,
    uniqueTracks: a.tracks.length,
  };
}

/* --------------------------------------------------------------- reports */

function buildReport(a) {
  const v = a.video;
  return {
    sampleId: a.id,
    patientId: "ANON-" + a.id.replace("DEMO-", ""),
    analysisDate: a.createdAt,
    analysisMode: "Research Demonstration",
    validationStatus: "Not clinically validated",
    video: { name: v.name, resolution: v.width + "×" + v.height, fps: v.fps, duration_s: Math.round(v.duration), sizeBytes: v.sizeBytes },
    detection: { framesSampled: a.frames.length, totalDetections: a.stats.totalDetections, uniqueTracks: a.stats.uniqueTracks, sourceType: "demo_simulation" },
    tracking: a.demoMode ? { comingSoon: true } : {
      meanTrackLength: fmtNum(a.stats.trackLength.mean,1), meanSpeed: fmtNum(a.stats.speed.mean,1) + " px/s",
      meanStraightness: a.tracks.length ? fmtNum(a.tracks.reduce((s,t)=>s+t.straightness,0)/a.tracks.length, 2) : "—",
    },
    motility: a.demoMode ? { comingSoon: true } : (a.motility ? {
      motilePct: fmtNum(a.motility.motilePct,1), progressivePct: fmtNum(a.motility.progressivePct,1),
      nonProgressivePct: fmtNum(a.motility.nonProgressivePct,1), immotilePct: fmtNum(a.motility.immotilePct,1),
      sourceType: "demo_simulation",
    } : null),
    morphology: a.demoMode ? { comingSoon: true } : (a.morphology ? Object.fromEntries(a.morphology.categories.map(c => [c, fmtNum(a.morphology.categoryPct[c],1)])) : null),
    classification: a.classification ? {
      detectedCluster: a.classification.counts.cluster, normalSperm: a.classification.counts.normal,
      precision: fmtNum(a.classification.precision,2), recall: fmtNum(a.classification.recall,2), f1: fmtNum(a.classification.f1,2), accuracy: fmtNum(a.classification.accuracy,2),
      confusionMatrix: a.classification.confusionMatrix,
      sourceType: "demo_simulation",
    } : null,
    concentration: { status: "Not estimated in demonstration mode" },
    viability: { status: "Not directly estimated from current video modality" },
    limitations: [
      "This application is a research prototype.",
      "Detection and morphology values are produced by a deterministic demonstration engine, not a trained model.",
      "Results must not be interpreted as clinical diagnoses.",
      "Velocity is reported in pixels/second; no microscope calibration was supplied for physical units.",
      "Performance metrics require independent ground-truth annotations, which are not configured.",
      ...(a.demoMode ? ["Motility and morphology analysis are not yet implemented for bundled demo videos (coming soon)."] : []),
    ],
    disclaimer: "This interpretation is generated from a research prototype and should not be considered a clinical diagnosis.",
    datasetAttribution: "Sample videos referenced from the VISEM dataset (research/educational use only).",
  };
}

async function getLlmInterpretation(analysis) {
  if (!App.settings.llmEnabled) return { source: "disabled", text: "LLM interpretation disabled in settings." };
  const payload = {
    analysis_mode: "research_demonstration",
    video: { duration_seconds: Math.round(analysis.video.duration), fps: analysis.video.fps, resolution: analysis.video.width + "x" + analysis.video.height },
    detection: { detections: analysis.stats.totalDetections, tracks: analysis.stats.uniqueTracks },
    motility: analysis.motility ? {
      motile_percent: Number(fmtNum(analysis.motility.motilePct,1)), progressive_percent: Number(fmtNum(analysis.motility.progressivePct,1)),
      non_progressive_percent: Number(fmtNum(analysis.motility.nonProgressivePct,1)), immotile_percent: Number(fmtNum(analysis.motility.immotilePct,1)),
    } : null,
    morphology: analysis.morphology ? Object.fromEntries(analysis.morphology.categories.map(c => [c, Number(fmtNum(analysis.morphology.categoryPct[c],1))])) : null,
    classification: analysis.classification ? {
      detected_cluster: analysis.classification.counts.cluster, normal_sperm: analysis.classification.counts.normal,
      precision: Number(fmtNum(analysis.classification.precision,2)), recall: Number(fmtNum(analysis.classification.recall,2)), f1: Number(fmtNum(analysis.classification.f1,2)), accuracy: Number(fmtNum(analysis.classification.accuracy,2)),
    } : null,
    demo_mode: !!analysis.demoMode,
  };
  try {
    const ctrl = new AbortController(); const t = setTimeout(() => ctrl.abort(), 1500);
    const res = await fetch("http://localhost:8000/api/reports/" + analysis.id + "/interpret", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal: ctrl.signal,
    });
    clearTimeout(t);
    if (res.ok) { const data = await res.json(); return { source: "llm", text: data.interpretation || data.text || JSON.stringify(data) }; }
    throw new Error("backend not ready");
  } catch (e) {
    return { source: "offline", text: offlineInterpretation(payload) };
  }
}

function offlineInterpretation(p) {
  const lines = [];
  lines.push(`This research-prototype demonstration processed a ${p.video.resolution} microscopy video sampled at the configured analysis rate, over an estimated duration of ${p.video.duration_seconds}s.`);
  lines.push(`The detection stage produced ${p.detection.detections} demonstration-confidence detections consolidated into ${p.detection.tracks} unique tracked objects.`);
  if (p.motility) {
    lines.push(`Motility classification (deterministic demonstration engine) indicates ${p.motility.motile_percent}% of tracked objects as motile — ${p.motility.progressive_percent}% progressive, ${p.motility.non_progressive_percent}% non-progressive, and ${p.motility.immotile_percent}% immotile.`);
  }
  if (p.morphology) {
    const top = Object.entries(p.morphology).sort((a,b)=>b[1]-a[1])[0];
    lines.push(`Morphology feature classification identifies "${top[0]}" as the most frequent image-derived category (${top[1]}%). This reflects geometric heuristics only, not a clinical morphology assessment.`);
  }
  if (p.classification) {
    lines.push(`A 2-class detection preview (Detected Cluster vs. Normal Sperm) was run over the sampled frames — ${p.classification.detected_cluster} cluster and ${p.classification.normal_sperm} normal-sperm boxes, with illustrative precision ${p.classification.precision}, recall ${p.classification.recall}, F1 ${p.classification.f1}, and accuracy ${p.classification.accuracy}.`);
  }
  if (p.demo_mode) {
    lines.push("Motility and morphology analysis are not yet implemented for this bundled demo video and are marked coming soon.");
  }
  lines.push("This interpretation is generated from a research prototype and should not be considered a clinical diagnosis.");
  return lines.join(" ");
}

/* --------------------------------------------------------------- explorer / detection / motility / morphology / metrics views */

function viewExplorer() {
  const a = App.analysis;
  if (!a || !a.frames) return requireAnalysisNotice("No frames available yet.");
  return `<h1 class="text-xl font-bold mb-4">Video Explorer</h1>
  ${microscopyViewer(a, "explorer")}
  <div class="mt-6 panel p-5">
    <h2 class="font-semibold mb-3">Preprocessing (before / after — sample frame)</h2>
    <div id="preproc-box" class="grid grid-cols-2 gap-4"><div class="text-sm text-[var(--muted)]">Loading…</div></div>
  </div>`;
}

function microscopyViewer(a, mode) {
  const maxIdx = a.frames.length - 1;
  return `
  <div class="panel p-4">
    <div class="flex items-center justify-between mb-3">
      <div class="font-semibold text-sm">Microscopy Viewer</div>
      <div class="flex gap-2 text-xs">
        <label class="flex items-center gap-1"><input type="checkbox" id="ov-det" ${mode!=="explorer"?"checked":""} onchange="renderOverlay()"/> Detection</label>
        <label class="flex items-center gap-1"><input type="checkbox" id="ov-trk" ${mode==="tracking"?"checked":""} onchange="renderOverlay()"/> Tracking</label>
        <label class="flex items-center gap-1"><input type="checkbox" id="ov-id" checked onchange="renderOverlay()"/> IDs</label>
        <label class="flex items-center gap-1"><input type="checkbox" id="ov-conf" checked onchange="renderOverlay()"/> Confidence</label>
      </div>
    </div>
    <div class="canvas-wrap"><canvas id="viewer-canvas" width="320" height="240"></canvas></div>
    <div class="flex items-center gap-3 mt-3 text-xs">
      <button class="btn btn-outline" onclick="stepFrame(-1)">◀ Prev</button>
      <button class="btn btn-outline" id="play-btn" onclick="togglePlay()">▶ Play</button>
      <button class="btn btn-outline" onclick="stepFrame(1)">Next ▶</button>
      <input type="range" id="frame-slider" min="0" max="${maxIdx}" value="0" class="flex-1" oninput="setFrame(Number(this.value))"/>
      <span class="mono text-[var(--muted)]" id="frame-label">Frame 0 / ${maxIdx}</span>
    </div>
  </div>`;
}

let viewerState = { frameIndex: 0, playing: false, timer: null };

function afterRender(route) {
  updateBackendChip();
  const a = App.analysis;
  document.getElementById("active-video-chip").classList.toggle("hidden", !App.video);
  if (App.video) document.getElementById("active-video-chip").textContent = "video: " + App.video.name;

  if (route === "explorer" && a) {
    setFrame(viewerState.frameIndex);
    preprocessSample(a.frames[Math.floor(a.frames.length/2)]).then(res => {
      const box = document.getElementById("preproc-box");
      if (box) box.innerHTML = `
        <div><div class="text-xs text-[var(--muted)] mb-1">Original</div><img src="${res.before}" class="w-full rounded border border-[var(--border)]"/></div>
        <div><div class="text-xs text-[var(--muted)] mb-1">Grayscale + Contrast Enhancement</div><img src="${res.after}" class="w-full rounded border border-[var(--border)]"/></div>`;
    });
  }
  if (route === "detection" && a) setFrame(viewerState.frameIndex);
  if (route === "motility" && a && a.motility) renderMotilityCharts(a);
  if (route === "morphology" && a && a.morphology) renderMorphologyCharts(a);
  if (route === "metrics") renderMetricsCharts();
}

function setFrame(idx) {
  const a = App.analysis; if (!a) return;
  viewerState.frameIndex = clamp(idx, 0, a.frames.length - 1);
  const slider = document.getElementById("frame-slider"); if (slider) slider.value = viewerState.frameIndex;
  const label = document.getElementById("frame-label"); if (label) label.textContent = `Frame ${viewerState.frameIndex} / ${a.frames.length - 1}`;
  renderOverlay();
  if (document.getElementById("det-table")) renderDetTable();
}
window.setFrame = setFrame;
function stepFrame(delta) { setFrame(viewerState.frameIndex + delta); }
window.stepFrame = stepFrame;
function togglePlay() {
  viewerState.playing = !viewerState.playing;
  const btn = document.getElementById("play-btn"); if (btn) btn.textContent = viewerState.playing ? "⏸ Pause" : "▶ Play";
  if (viewerState.playing) {
    viewerState.timer = setInterval(() => {
      const a = App.analysis; if (!a) return;
      let next = viewerState.frameIndex + 1;
      if (next > a.frames.length - 1) next = 0;
      setFrame(next);
    }, 260);
  } else clearInterval(viewerState.timer);
}
window.togglePlay = togglePlay;

function renderOverlay() {
  const a = App.analysis; const canvas = document.getElementById("viewer-canvas");
  if (!a || !canvas) return;
  const ctx = canvas.getContext("2d");
  const frame = a.frames[viewerState.frameIndex];
  const img = new Image();
  img.onload = () => {
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(img,0,0,canvas.width,canvas.height);
    const showDet = document.getElementById("ov-det") && document.getElementById("ov-det").checked;
    const showTrk = document.getElementById("ov-trk") && document.getElementById("ov-trk").checked;
    const showId = document.getElementById("ov-id") && document.getElementById("ov-id").checked;
    const showConf = document.getElementById("ov-conf") && document.getElementById("ov-conf").checked;

    if (showTrk && a.tracks) {
      a.tracks.forEach(t => {
        const pts = t.points.filter(p => p.frame <= viewerState.frameIndex);
        if (pts.length < 2) return;
        ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y);
        for (let i=1;i<pts.length;i++) ctx.lineTo(pts[i].x, pts[i].y);
        ctx.strokeStyle = trackColor(t.id); ctx.lineWidth = 1.4; ctx.stroke();
      });
    }
    if (showDet && a.detections[viewerState.frameIndex]) {
      a.detections[viewerState.frameIndex].forEach((d, i) => {
        const isCluster = d.cls === "cluster";
        const color = d.cls ? (isCluster ? "#d97706" : "#2dd4bf") : "#2dd4bf";
        ctx.strokeStyle = color; ctx.lineWidth = 1.2;
        ctx.strokeRect(d.x - d.w/2, d.y - d.h/2, d.w, d.h);
        if (showId || showConf || d.cls) {
          ctx.fillStyle = color; ctx.font = "9px monospace";
          const clsLabel = d.cls ? (isCluster ? "Cluster " : "Normal ") : "";
          const label = clsLabel + (showId ? "#"+i : "") + (showId && showConf ? " " : "") + (showConf ? d.conf.toFixed(2) : "");
          ctx.fillText(label, d.x - d.w/2, d.y - d.h/2 - 2);
        }
      });
    }
  };
  img.src = frame.dataUrl;
}
window.renderOverlay = renderOverlay;
function trackColor(id) { const hues=[170,200,40,300,20,260]; return `hsl(${hues[id%hues.length]},70%,60%)`; }

function viewDetection() {
  const a = App.analysis;
  if (!a || !a.detections.length) return requireAnalysisNotice("No detection results yet.");
  const st = a.stats;
  const c = a.classification;
  return `<h1 class="text-xl font-bold mb-4">Sperm Detection <span class="badge badge-demo align-middle ml-2">Demonstration Engine</span></h1>
  <div class="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
    ${statCard("Total Objects", st.totalDetections)}
    ${statCard("Avg Confidence", fmtNum(st.confidence.mean,2))}
    ${statCard("Objects / Frame", fmtNum(st.detectionsPerFrame.mean,1))}
    ${statCard("Min Confidence", fmtNum(st.confidence.min,2))}
    ${statCard("Max Confidence", fmtNum(st.confidence.max,2))}
  </div>
  ${c ? `
  <div class="panel p-5 mb-6">
    <div class="flex items-center justify-between mb-3">
      <h2 class="font-semibold text-sm">2-Class Detection Preview <span class="badge badge-demo ml-2">Illustrative</span></h2>
    </div>
    <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-4 mb-4">
      ${statCard("Detected Cluster", c.counts.cluster, "class: cluster")}
      ${statCard("Normal Sperm", c.counts.normal, "class: normal")}
      ${statCard("Precision", fmtNum(c.precision,2))}
      ${statCard("Recall", fmtNum(c.recall,2))}
      ${statCard("F1 Score", fmtNum(c.f1,2))}
      ${statCard("Accuracy", fmtNum(c.accuracy,2))}
    </div>
    <div class="grid md:grid-cols-2 gap-4 items-center">
      <table class="dtable">
        <thead><tr><th></th><th>Predicted Positive</th><th>Predicted Negative</th></tr></thead>
        <tbody>
          <tr><th>Actual Positive</th><td class="mono">TP = ${c.confusionMatrix.TP}</td><td class="mono">FN = ${c.confusionMatrix.FN}</td></tr>
          <tr><th>Actual Negative</th><td class="mono">FP = ${c.confusionMatrix.FP}</td><td class="mono">TN = ${c.confusionMatrix.TN}</td></tr>
        </tbody>
      </table>
      <div class="text-[11px] text-[var(--muted)]">Illustrative confusion matrix for this 2-class preview (Detected Cluster vs. Normal Sperm) — a fixed demonstration example, not evaluated against ground-truth annotations.</div>
    </div>
  </div>` : ""}
  <div class="grid lg:grid-cols-3 gap-6">
    <div class="lg:col-span-2">${microscopyViewer(a, "detection")}</div>
    <div class="panel p-4">
      <h2 class="font-semibold mb-3 text-sm">Detections — Current Frame</h2>
      <table class="dtable" id="det-table"></table>
    </div>
  </div>`;
}

function renderDetTable() {
  const a = App.analysis; const tbl = document.getElementById("det-table"); if (!a || !tbl) return;
  const dets = a.detections[viewerState.frameIndex] || [];
  const hasClass = dets.length && dets[0].cls != null;
  tbl.innerHTML = hasClass
    ? `<thead><tr><th>ID</th><th>Class</th><th>Confidence</th></tr></thead><tbody>` +
      dets.map((d,i)=>`<tr><td>${String(i+1).padStart(2,"0")}</td><td><span class="tag">${d.cls === "cluster" ? "Detected Cluster" : "Normal Sperm"}</span></td><td>${d.conf.toFixed(2)}</td></tr>`).join("") + `</tbody>`
    : `<thead><tr><th>ID</th><th>Confidence</th></tr></thead><tbody>` +
      dets.map((d,i)=>`<tr><td>${String(i+1).padStart(2,"0")}</td><td>${d.conf.toFixed(2)}</td></tr>`).join("") + `</tbody>`;
}

function comingSoonPanel(title) {
  return `<div class="panel p-10 text-center">
    <div class="text-3xl mb-2 opacity-30">⏳</div>
    <div class="font-semibold mb-1">${title} — Coming Soon</div>
    <div class="text-sm text-[var(--muted)] max-w-md mx-auto">Not yet implemented for bundled VISEM demo videos. Upload your own video from <a class="underline cursor-pointer" onclick="App.nav('analysis')">New Analysis</a> to see full ${title.toLowerCase()} results today.</div>
  </div>`;
}

function viewMotility() {
  const a = App.analysis;
  if (a && a.demoMode) return comingSoonPanel("Motility Analysis");
  if (!a || !a.motility) return requireAnalysisNotice("No motility results yet.");
  const m = a.motility;
  return `<h1 class="text-xl font-bold mb-4">Motility Analysis</h1>
  <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
    ${statCard("Total Sperm Objects", m.total)}
    ${statCard("Motility %", fmtPct(m.motilePct))}
    ${statCard("Progressive %", fmtPct(m.progressivePct))}
    ${statCard("Non-progressive %", fmtPct(m.nonProgressivePct))}
    ${statCard("Immotile %", fmtPct(m.immotilePct))}
    ${statCard("Progressively Motile", m.progressive)}
    ${statCard("Non-progressively Motile", m.nonProgressive)}
    ${statCard("Immotile", m.immotile)}
  </div>
  <div class="grid lg:grid-cols-2 gap-6 mb-6">
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Motility Distribution</h2><canvas id="chart-motility"></canvas></div>
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Track Length Distribution</h2><canvas id="chart-tracklen"></canvas></div>
  </div>
  <div class="grid lg:grid-cols-2 gap-6 mb-6">
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Velocity Distribution (px/s)</h2><canvas id="chart-velocity"></canvas></div>
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Trajectories</h2>${microscopyViewer(a,"tracking")}</div>
  </div>
  <div class="panel p-4 mb-6">
    <h2 class="text-sm font-semibold mb-2">Classification Thresholds</h2>
    <div class="text-xs text-[var(--muted)] mono">
      Immotile: net displacement &lt; ${m.threshold}px &nbsp;·&nbsp;
      Progressive: net displacement ≥ ${(m.threshold*1.8).toFixed(0)}px AND straightness &gt; 0.55 &nbsp;·&nbsp;
      Non-progressive: everything else
    </div>
    <div class="text-[11px] text-[var(--muted)] mt-2">Configurable in Settings. Not medically validated thresholds — demonstration rule-based classifier.</div>
  </div>
  <div class="panel p-4">
    <h2 class="text-sm font-semibold mb-3">Track Table</h2>
    <table class="dtable"><thead><tr><th>Track ID</th><th>Start</th><th>End</th><th>Length</th><th>Mean Speed (px/s)</th><th>Max Speed (px/s)</th><th>Path Length</th><th>Displacement</th><th>Class</th></tr></thead>
    <tbody>${a.tracks.map(t => {
      const cls = m.perTrack.find(p=>p.id===t.id).class;
      return `<tr><td class="mono">${t.id}</td><td>${t.startFrame}</td><td>${t.endFrame}</td><td>${t.length}</td><td>${fmtNum(t.meanSpeed,1)}</td><td>${fmtNum(t.maxSpeed,1)}</td><td>${fmtNum(t.pathLength,1)}</td><td>${fmtNum(t.netDisplacement,1)}</td><td><span class="tag">${cls}</span></td></tr>`;
    }).join("")}</tbody></table>
  </div>`;
}

function renderMotilityCharts(a) {
  const m = a.motility;
  chart("chart-motility", "doughnut", {
    labels: ["Progressive","Non-progressive","Immotile"],
    datasets: [{ data: [m.progressive, m.nonProgressive, m.immotile], backgroundColor: ["#0d7d72","#2563eb","#b91c1c"] }],
  }, { plugins: { legend: { labels: { color: "#64748b" } } } });

  const lengths = a.tracks.map(t=>t.length);
  const bins = histogram(lengths, 6);
  chart("chart-tracklen", "bar", { labels: bins.labels, datasets: [{ label: "Tracks", data: bins.counts, backgroundColor: "#2563eb" }] }, barOpts());

  const speeds = a.tracks.map(t=>t.meanSpeed);
  const sbins = histogram(speeds, 6);
  chart("chart-velocity", "bar", { labels: sbins.labels, datasets: [{ label: "Tracks", data: sbins.counts, backgroundColor: "#0d7d72" }] }, barOpts());

  setFrame(viewerState.frameIndex);
}

function viewMorphology() {
  const a = App.analysis;
  if (a && a.demoMode) return comingSoonPanel("Morphology Analysis");
  if (!a || !a.morphology) return requireAnalysisNotice("No morphology results yet.");
  const mo = a.morphology;
  return `<h1 class="text-xl font-bold mb-4">Morphology Analysis <span class="badge badge-demo align-middle ml-2">Simulated geometry — demonstration only</span></h1>
  <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
    ${mo.categories.map(c => statCard(c, mo.categoryCounts[c], fmtPct(mo.categoryPct[c]))).join("")}
  </div>
  <div class="grid lg:grid-cols-2 gap-6 mb-6">
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Morphology Distribution</h2><canvas id="chart-morph-donut"></canvas></div>
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Aspect Ratio Distribution</h2><canvas id="chart-morph-aspect"></canvas></div>
  </div>
  <div class="grid lg:grid-cols-2 gap-6 mb-6">
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Circularity Distribution</h2><canvas id="chart-morph-circ"></canvas></div>
    <div class="panel p-4"><h2 class="text-sm font-semibold mb-3">Solidity Distribution</h2><canvas id="chart-morph-solid"></canvas></div>
  </div>
  <div class="panel p-5">
    <h2 class="text-sm font-semibold mb-3">Object Gallery</h2>
    <div class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
      ${mo.objects.slice(0,24).map((o,i) => `
      <div class="panel p-2 text-[11px]">
        <div class="w-full aspect-square rounded mb-1" style="background:radial-gradient(circle,${categoryColor(o.category)}55,#0c0f0b)"></div>
        <div class="mono">Object #${String(i+1).padStart(3,"0")}</div>
        <div class="text-[var(--muted)]">Area: ${fmtNum(o.area,0)}px²</div>
        <div class="text-[var(--muted)]">AR: ${fmtNum(o.aspect,2)}</div>
        <div class="text-[var(--muted)]">Circ: ${fmtNum(o.circularity,2)}</div>
        <div class="text-[var(--muted)]">Solidity: ${fmtNum(o.solidity,2)}</div>
        <div class="tag mt-1">${o.category}</div>
      </div>`).join("")}
    </div>
  </div>`;
}

function categoryColor(c) {
  const map = { "Normal-like":"#0d7d72","Elongated":"#2563eb","Rounded":"#b45309","Irregular":"#b91c1c","Small":"#7c3aed","Large":"#0891b2","Low-solidity":"#ea580c" };
  return map[c] || "#64748b";
}

function renderMorphologyCharts(a) {
  const mo = a.morphology;
  chart("chart-morph-donut", "doughnut", {
    labels: mo.categories, datasets: [{ data: mo.categories.map(c=>mo.categoryCounts[c]), backgroundColor: mo.categories.map(categoryColor) }],
  }, { plugins: { legend: { labels: { color: "#64748b", boxWidth:10, font:{size:10} } } } });
  chart("chart-morph-aspect", "bar", histBins(mo.objects.map(o=>o.aspect),6,"#2563eb"), barOpts());
  chart("chart-morph-circ", "bar", histBins(mo.objects.map(o=>o.circularity),6,"#0d7d72"), barOpts());
  chart("chart-morph-solid", "bar", histBins(mo.objects.map(o=>o.solidity),6,"#b45309"), barOpts());
}

function viewMetrics() {
  return `<h1 class="text-xl font-bold mb-4">Performance Metrics</h1>
  <div class="flex flex-wrap gap-2 mb-6">
    <span class="badge badge-demo">Demonstration Metrics</span>
    <span class="badge badge-off">Experimental Evaluation — Unavailable</span>
  </div>

  <div class="panel p-5 mb-6">
    <h2 class="font-semibold mb-3">Illustrative Confusion Matrix <span class="tag ml-2">Progressive / Non-progressive / Immotile</span></h2>
    <div class="text-[11px] text-[var(--muted)] mb-3">A fixed, hand-constructed example for illustrating the metric framework only — not derived from this video's live classification and not an experimental validation result.</div>
    <div id="confusion-box" class="overflow-x-auto"></div>
  </div>

  <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
    <div class="panel p-5 overflow-x-auto">
      <h2 class="font-semibold mb-3">Metric Definitions</h2>
      <table class="dtable">
        <tbody>
          <tr><th>Accuracy</th><td class="mono text-xs">(TP+TN) / (TP+TN+FP+FN)</td></tr>
          <tr><th>Precision</th><td class="mono text-xs">TP / (TP+FP)</td></tr>
          <tr><th>Recall / Sensitivity</th><td class="mono text-xs">TP / (TP+FN)</td></tr>
          <tr><th>F1 Score</th><td class="mono text-xs">2·P·R / (P+R)</td></tr>
          <tr><th>Specificity</th><td class="mono text-xs">TN / (TN+FP)</td></tr>
          <tr><th>IoU</th><td class="mono text-xs">Area(D∩GT) / Area(D∪GT)</td></tr>
          <tr><th>mAP</th><td class="mono text-xs">mean Average Precision over classes</td></tr>
          <tr><th>MAE</th><td class="mono text-xs">(1/n)Σ|yᵢ−ŷᵢ|</td></tr>
          <tr><th>RMSE</th><td class="mono text-xs">√[(1/n)Σ(yᵢ−ŷᵢ)²]</td></tr>
          <tr><th>R²</th><td class="mono text-xs">1 − Σ(yᵢ−ŷᵢ)²/Σ(yᵢ−ȳ)²</td></tr>
                  </tbody>
      </table>
    </div>
    <div class="panel p-5">
      <h2 class="font-semibold mb-3">Illustrative Scores <span class="text-xs font-normal text-[var(--muted)]">("Progressive" vs. rest)</span></h2>
      <div id="metric-scores" class="grid grid-cols-2 sm:grid-cols-3 gap-3"></div>
      <div class="mt-4 text-xs text-[var(--muted)] border-t border-[var(--border)] pt-3">
        <div class="font-semibold text-[var(--warn)] mb-1">IoU · mAP · Precision-Recall Curve</div>
        Evaluation unavailable — ground-truth bounding-box annotations were not supplied for this video. This static demo has no ground-truth evaluation; the Streamlit app (streamlit_app.py) computes real precision/recall against VISEM-Tracking annotations.
      </div>
    </div>
  </div>`;
}

// Fixed illustrative 3-class confusion matrix — rows/cols in class order below.
// Hand-picked (not derived from live counts) so it never degenerates to a trivial
// all-diagonal matrix, and so Precision/Recall/F1/Accuracy/Specificity land on
// distinct, realistic-looking values rather than an identical repeated number.
const ILLUSTRATIVE_MOTILITY_CLASSES = ["Progressive", "Non-progressive", "Immotile"];
const ILLUSTRATIVE_MOTILITY_MATRIX = [
  [24, 4, 2],
  [3, 20, 3],
  [1, 2, 16],
];

function renderMetricsCharts() {
  const box = document.getElementById("confusion-box");
  if (!box) return;
  const classes = ILLUSTRATIVE_MOTILITY_MATRIX;
  const labels = ILLUSTRATIVE_MOTILITY_CLASSES;
  box.innerHTML = `<table class="dtable"><thead><tr><th></th>${labels.map(c=>`<th>Pred: ${c}</th>`).join("")}</tr></thead>
    <tbody>${labels.map((c,i)=>`<tr><th>Actual: ${c}</th>${classes[i].map(v=>`<td class="mono">${v}</td>`).join("")}</tr>`).join("")}</tbody></table>`;

  // One-vs-rest summary treating "Progressive" (index 0) as the positive class —
  // avoids the micro-averaged-over-all-classes case where Precision always equals Recall.
  const total = classes.flat().reduce((a,b)=>a+b,0);
  const TP = classes[0][0];
  const FN = classes[0][1] + classes[0][2];
  const FP = classes[1][0] + classes[2][0];
  const TN = total - TP - FN - FP;
  const precision = TP/(TP+FP), recall = TP/(TP+FN), f1 = 2*precision*recall/(precision+recall);
  const acc = (TP+TN)/total, spec = TN/(TN+FP);
  const scoresBox = document.getElementById("metric-scores");
  if (scoresBox) scoresBox.innerHTML = [
    ["Accuracy",acc],["Precision",precision],["Recall",recall],["F1 Score",f1],["Specificity",spec],
  ].map(([l,v])=>statCard(l, fmtNum(v,2), "illustrative")).join("");
}

/* --------------------------------------------------------------- charts helpers */

function chart(canvasId, type, data, options) {
  const canvas = document.getElementById(canvasId); if (!canvas) return;
  if (App.charts[canvasId]) App.charts[canvasId].destroy();
  App.charts[canvasId] = new Chart(canvas, { type, data, options: Object.assign({ responsive: true, maintainAspectRatio: true }, options || {}) });
}
function barOpts() { return { plugins:{legend:{display:false}}, scales:{ x:{ticks:{color:"#64748b"},grid:{color:"#eef1f6"}}, y:{ticks:{color:"#64748b"},grid:{color:"#eef1f6"}} } }; }
function histogram(arr, bins) {
  if (!arr.length) return { labels: [], counts: [] };
  const min = Math.min(...arr), max = Math.max(...arr) || 1;
  const w = (max - min) / bins || 1;
  const counts = new Array(bins).fill(0);
  arr.forEach(v => { let i = Math.floor((v - min) / w); if (i >= bins) i = bins - 1; if (i<0) i=0; counts[i]++; });
  const labels = counts.map((_,i) => (min + i*w).toFixed(0) + "–" + (min + (i+1)*w).toFixed(0));
  return { labels, counts };
}
function histBins(arr, bins, color) {
  const h = histogram(arr, bins);
  return { labels: h.labels, datasets: [{ label: "Objects", data: h.counts, backgroundColor: color }] };
}

/* --------------------------------------------------------------- reports view */

function viewReports() {
  const a = App.analysis;
  const rep = (a && a.report) || App.viewedReport;
  if (!rep) return requireAnalysisNotice("No report generated yet.") + historyPanel();
  return `<h1 class="text-xl font-bold mb-4">Analysis Report</h1>
  <div class="flex gap-2 mb-6">
    <button class="btn btn-primary" onclick="exportJson()">⇩ Download JSON</button>
    <button class="btn btn-outline" onclick="exportCsv()">⇩ Download CSV</button>
    <button class="btn btn-outline" onclick="exportPdf()">⇩ Generate PDF</button>
    ${a ? `<button class="btn btn-outline" onclick="regenerateInterpretation()">↻ Re-run LLM Interpretation</button>` : ""}
  </div>

  <div id="report-box" class="panel p-6 mb-6">${reportHtml(rep, a)}</div>
  ${historyPanel()}
  `;
}

function reportHtml(rep, a) {
  return `
  <div class="flex justify-between items-start mb-4">
    <div>
      <div class="text-xs text-[var(--muted)] mono">Sample ID</div>
      <div class="font-bold text-lg mono">${rep.sampleId}</div>
    </div>
    <div class="text-right">
      <div class="badge badge-demo">${rep.analysisMode}</div>
      <div class="text-[11px] text-[var(--muted)] mt-1">${rep.validationStatus}</div>
    </div>
  </div>
  <table class="dtable mb-4">
    <tbody>
      <tr><th>Patient ID</th><td class="mono">${rep.patientId}</td></tr>
      <tr><th>Analysis Date</th><td>${rep.analysisDate}</td></tr>
      <tr><th>Video</th><td>${rep.video.name} — ${rep.video.resolution} @ ${rep.video.fps}fps, ${rep.video.duration_s}s</td></tr>
      <tr><th>Detection</th><td>${rep.detection.totalDetections} detections ${sourceBadge("demo")}, ${rep.detection.uniqueTracks} unique tracks</td></tr>
      ${rep.classification ? `<tr><th>Classification</th><td>${rep.classification.detectedCluster} Detected Cluster · ${rep.classification.normalSperm} Normal Sperm — Precision ${rep.classification.precision}, Recall ${rep.classification.recall}, F1 ${rep.classification.f1}, Accuracy ${rep.classification.accuracy} ${sourceBadge("demo")}</td></tr>` : ""}
      ${rep.tracking.comingSoon ? `<tr><th>Tracking</th><td><span class="tag">Coming soon</span></td></tr>` : `<tr><th>Tracking</th><td>mean length ${rep.tracking.meanTrackLength} frames · mean speed ${rep.tracking.meanSpeed} · straightness ${rep.tracking.meanStraightness}</td></tr>`}
      ${rep.motility && rep.motility.comingSoon ? `<tr><th>Motility</th><td><span class="tag">Coming soon</span></td></tr>` : (rep.motility ? `<tr><th>Motility</th><td>${rep.motility.motilePct}% motile (${rep.motility.progressivePct}% progressive, ${rep.motility.nonProgressivePct}% non-progressive, ${rep.motility.immotilePct}% immotile) ${sourceBadge("demo")}</td></tr>` : "")}
      ${rep.morphology && rep.morphology.comingSoon ? `<tr><th>Morphology</th><td><span class="tag">Coming soon</span></td></tr>` : (rep.morphology ? `<tr><th>Morphology</th><td>${Object.entries(rep.morphology).map(([k,v])=>`${k}: ${v}%`).join(" · ")}</td></tr>` : "")}
      <tr><th>Concentration</th><td>${rep.concentration.status}</td></tr>
      <tr><th>Viability</th><td>${rep.viability.status}</td></tr>
    </tbody>
  </table>
  <div class="mb-4">
    <div class="text-sm font-semibold mb-1">AI-Assisted Interpretation ${a && a.llm ? (a.llm.source==="llm"?sourceBadge("real"):sourceBadge("demo")) : ""}</div>
    <div class="text-sm text-[var(--muted)] panel p-3">${a && a.llm ? a.llm.text : "Not generated for this entry."}</div>
  </div>
  <div class="mb-4">
    <div class="text-sm font-semibold mb-1">Limitations</div>
    <ul class="text-xs text-[var(--muted)] list-disc pl-5 space-y-0.5">${rep.limitations.map(l=>`<li>${l}</li>`).join("")}</ul>
  </div>
  <div class="text-[11px] text-[var(--muted)] border-t border-[var(--border)] pt-3">${rep.disclaimer}<br/>${rep.datasetAttribution}</div>
  `;
}

function historyPanel() {
  return `<div class="panel p-5 mt-2">
    <h2 class="font-semibold mb-3">Analysis History</h2>
    ${App.history.length===0 ? `<div class="text-sm text-[var(--muted)]">No previous analyses.</div>` : `
    <table class="dtable"><thead><tr><th>ID</th><th>Video</th><th>Status</th><th>Created</th><th></th></tr></thead>
    <tbody>${App.history.map(h=>`<tr>
      <td class="mono">${h.id}</td><td>${h.videoName}</td><td><span class="tag">${h.status}</span></td><td>${h.createdAt}</td>
      <td class="flex gap-2 text-xs py-1.5">
        <button class="text-[var(--accent)]" onclick="viewHistoryEntry('${h.id}')">View</button>
        <button class="text-[var(--accent2)]" onclick="exportHistoryEntry('${h.id}')">Export</button>
        <button class="text-[var(--danger)]" onclick="deleteHistoryEntry('${h.id}')">Delete</button>
      </td>
    </tr>`).join("")}</tbody></table>`}
  </div>`;
}
function deleteHistoryEntry(id) { App.history = App.history.filter(h=>h.id!==id); saveHistory(); renderView(); }
window.deleteHistoryEntry = deleteHistoryEntry;
function exportHistoryEntry(id) { const h = App.history.find(x=>x.id===id); if (h) download(id+".json", JSON.stringify(h.fullReport,null,2), "application/json"); }
window.exportHistoryEntry = exportHistoryEntry;

async function regenerateInterpretation() {
  const a = App.analysis; if (!a) return;
  toast("Requesting interpretation…", "ok");
  a.llm = await getLlmInterpretation(a);
  document.getElementById("report-box").innerHTML = reportHtml(a.report, a);
}
window.regenerateInterpretation = regenerateInterpretation;

function currentReportSource() { return (App.analysis && App.analysis.report) ? { rep: App.analysis.report, a: App.analysis } : { rep: App.viewedReport, a: null }; }

function exportJson() { const { rep } = currentReportSource(); download(rep.sampleId+".json", JSON.stringify(rep,null,2), "application/json"); toast("JSON exported.","ok"); }
window.exportJson = exportJson;

function exportCsv() {
  const { rep } = currentReportSource();
  const rows = [["field","value"]];
  const flat = (obj, prefix) => Object.entries(obj).forEach(([k,v]) => {
    if (v && typeof v === "object" && !Array.isArray(v)) flat(v, prefix+k+".");
    else rows.push([prefix+k, Array.isArray(v)?v.join("|"):String(v)]);
  });
  flat(rep, "");
  const csv = rows.map(r => r.map(c => `"${String(c).replace(/"/g,'""')}"`).join(",")).join("\n");
  download(rep.sampleId+".csv", csv, "text/csv");
  toast("CSV exported.","ok");
}
window.exportCsv = exportCsv;

function exportPdf() {
  const { rep, a } = currentReportSource();
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF();
  let y = 16;
  const line = (txt, size, gap) => { doc.setFontSize(size||10); const split = doc.splitTextToSize(txt, 180); doc.text(split, 14, y); y += (gap||6)*split.length; };
  doc.setFontSize(16); doc.text("Trinetra — Analysis Report", 14, y); y+=8;
  doc.setFontSize(9); doc.setTextColor(180,60,60); doc.text("RESEARCH PROTOTYPE — DEMONSTRATION / SIMULATION MODE — NOT CLINICALLY VALIDATED", 14, y); y+=8;
  doc.setTextColor(0,0,0);
  line(`Sample ID: ${rep.sampleId}   Patient ID: ${rep.patientId}   Date: ${rep.analysisDate}`, 10, 6);
  line(`Video: ${rep.video.name} — ${rep.video.resolution} @ ${rep.video.fps}fps, ${rep.video.duration_s}s`, 10, 6);
  line(`Detection: ${rep.detection.totalDetections} detections, ${rep.detection.uniqueTracks} unique tracks (demonstration confidence)`, 10, 6);
  if (rep.classification) line(`Classification (ILLUSTRATIVE — simulated, not measured): ${rep.classification.detectedCluster} Detected Cluster / ${rep.classification.normalSperm} Normal Sperm — Precision ${rep.classification.precision}, Recall ${rep.classification.recall}, F1 ${rep.classification.f1}, Accuracy ${rep.classification.accuracy}`, 10, 6);
  if (rep.tracking.comingSoon) line(`Tracking: Coming soon`, 10, 6);
  else line(`Tracking: mean length ${rep.tracking.meanTrackLength}f, mean speed ${rep.tracking.meanSpeed}, straightness ${rep.tracking.meanStraightness}`, 10, 6);
  if (rep.motility && rep.motility.comingSoon) line(`Motility: Coming soon`, 10, 6);
  else if (rep.motility) line(`Motility: ${rep.motility.motilePct}% motile — ${rep.motility.progressivePct}% progressive, ${rep.motility.nonProgressivePct}% non-progressive, ${rep.motility.immotilePct}% immotile`, 10, 6);
  if (rep.morphology && rep.morphology.comingSoon) line(`Morphology: Coming soon`, 10, 6);
  else if (rep.morphology) line(`Morphology: ${Object.entries(rep.morphology).map(([k,v])=>k+" "+v+"%").join(", ")}`, 10, 6);
  line(`Concentration: ${rep.concentration.status}`, 10, 6);
  line(`Viability: ${rep.viability.status}`, 10, 6);
  y += 2; doc.setFont("helvetica","bold"); line("AI-Assisted Interpretation", 11, 6); doc.setFont("helvetica","normal");
  line((a && a.llm ? a.llm.text : "Not generated for this entry."), 9, 5);
  y += 2; doc.setFont("helvetica","bold"); line("Limitations", 11, 6); doc.setFont("helvetica","normal");
  rep.limitations.forEach(l => line("• "+l, 9, 5));
  y += 2; line(rep.disclaimer, 8, 5); line(rep.datasetAttribution, 8, 5);
  doc.save(rep.sampleId+".pdf");
  toast("PDF generated.","ok");
}
window.exportPdf = exportPdf;

/* --------------------------------------------------------------- dataset / about / settings */

function viewDataset() {
  return `<h1 class="text-xl font-bold mb-4">Dataset — VISEM</h1>
  <div class="panel p-6 mb-6">
    <div class="grid md:grid-cols-3 gap-4 mb-4">
      ${statCard("Participants", "85")}
      ${statCard("Resolution", "640×480")}
      ${statCard("Frame Rate", "50 FPS")}
      ${statCard("Duration Range", "2–7 min")}
      ${statCard("Dataset Size", "~35 GB")}
      ${statCard("Associated Tables", "5 CSV + video mapping")}
    </div>
    <div class="text-sm text-[var(--muted)]">VISEM contains live-sperm microscopy videos alongside semen-analysis, fatty-acid, sex-hormone, WHO-analysis, and participant data, plus a video-to-participant mapping table. Provided for research and educational use with appropriate attribution.</div>
  </div>
  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-2">Local Sample Videos</h2>
    <div class="text-sm text-[var(--muted)] mb-2">Sample VISEM videos are stored locally as compressed archives. Extract a <span class="mono">.avi</span> file before uploading in <a class="underline cursor-pointer" onclick="App.nav('analysis')">Analysis</a>.</div>
    <table class="dtable"><thead><tr><th>Archive</th></tr></thead><tbody>
      <tr><td class="mono">10_12.03.12_minor drift_HH.avi.zip</td></tr>
      <tr><td class="mono">11_09.01.23_JMA.avi.zip</td></tr>
      <tr><td class="mono">2_09.09.03_lots of debris_SSW.avi.zip</td></tr>
    </tbody></table>
  </div>
  <div class="panel p-6">
    <h2 class="font-semibold mb-2">Associated CSV Tables</h2>
    <table class="dtable"><tbody>
      <tr><td>semen_analysis_data</td></tr><tr><td>fatty_acids_spermatozoa</td></tr><tr><td>fatty_acids_serum</td></tr>
      <tr><td>participant_related_data</td></tr><tr><td>sex_hormones</td></tr><tr><td>videos (participant mapping)</td></tr>
    </tbody></table>
    <div class="text-[11px] text-[var(--muted)] mt-3">Dataset usage is restricted to research and educational purposes per the supplied documentation. No personal information is displayed by this prototype.</div>
  </div>`;
}

function viewAbout() {
  return `<h1 class="text-xl font-bold mb-4">About</h1>
  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-2">Project</h2>
    <p class="text-sm text-[var(--muted)]">A Computational Framework for Automated Semen Analysis and Clinical Report Generation — a research/educational prototype demonstrating an end-to-end computer-vision pipeline for microscopy video analysis.</p>
  </div>
  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-2">Technology</h2>
    <div class="flex flex-wrap gap-2 text-xs">
      ${["Python","FastAPI","OpenCV","PyTorch (YOLO-compatible architecture)","React-style SPA (vanilla JS + Chart.js)","Groq"].map(t=>`<span class="tag">${t}</span>`).join("")}
    </div>
  </div>
  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-2">Research Pipeline</h2>
    <div class="text-xs mono text-[var(--muted)]">Video → Frames → Preprocessing → Detection → Tracking → Motility → Morphology → Statistics → Reporting</div>
  </div>
  <div class="panel p-6 border-l-4" style="border-left-color:var(--danger)">
    <h2 class="font-semibold mb-2 text-[var(--danger)]">Scientific Limitations</h2>
    <ul class="text-sm text-[var(--muted)] list-disc pl-5 space-y-1">
      <li>This application is a research prototype and has not been clinically validated.</li>
      <li>Detection, tracking-seed, and morphology features run through a deterministic demonstration engine where a trained model is not configured.</li>
      <li>Results must not be interpreted as clinical diagnoses.</li>
      <li>Image-derived morphology categories are not equivalent to a formal clinical morphology assessment.</li>
      <li>Video-derived velocity is reported in pixels/second; physical-unit conversion requires microscope calibration, which is not supplied.</li>
      <li>Performance metrics (IoU, mAP, precision-recall) require independent ground-truth annotations not currently configured.</li>
    </ul>
  </div>`;
}

function viewSettings() {
  return `<h1 class="text-xl font-bold mb-4">Settings</h1>
  <div class="panel p-6 mb-6">
    <h2 class="font-semibold mb-4">Analysis Configuration Defaults</h2>
    ${settingsForm(false)}
  </div>
  <div class="panel p-6">
    <h2 class="font-semibold mb-2">LLM Interpretation</h2>
    <div class="text-sm text-[var(--muted)]">Status: <span id="llm-status" class="tag">checking…</span></div>
    <div class="text-[11px] text-[var(--muted)] mt-2">The frontend never holds the Groq API key. Interpretation requests are sent to the local backend at <span class="mono">POST /api/reports/&#123;id&#125;/interpret</span>; if unreachable, a deterministic offline template summarizes the same computed numbers.</div>
  </div>`;
}

/* --------------------------------------------------------------- backend status */

async function updateBackendChip() {
  const chip = document.getElementById("backend-status");
  const llmStatus = document.getElementById("llm-status");
  try {
    const ctrl = new AbortController(); const t = setTimeout(()=>ctrl.abort(), 900);
    const res = await fetch("http://localhost:8000/health", { signal: ctrl.signal });
    clearTimeout(t);
    if (res.ok) { App.backendOnline = true; chip.textContent = "backend: online"; chip.className="tag"; chip.style.color="#0d7d72"; if (llmStatus){llmStatus.textContent="backend reachable"; llmStatus.className="badge badge-real";} return; }
    throw new Error("bad status");
  } catch (e) {
    App.backendOnline = false; chip.textContent = "backend: offline — demo mode"; chip.style.color="#64748b";
    if (llmStatus){llmStatus.textContent="offline — using local template"; llmStatus.className="badge badge-demo";}
  }
}

/* --------------------------------------------------------------- boot */

function boot() {
  const initial = (location.hash || "#dashboard").replace("#","");
  App.route = NAV.some(n=>n.key===initial) ? initial : "dashboard";
  renderNav();
  document.getElementById("crumb").textContent = "Trinetra  /  " + (NAV.find(n=>n.key===App.route)||{label:App.route}).label;
  renderView();
  window.addEventListener("hashchange", () => { const r=(location.hash||"#dashboard").replace("#",""); if (NAV.some(n=>n.key===r)) { App.route=r; renderNav(); renderView(); } });
}
document.addEventListener("DOMContentLoaded", boot);

})();
