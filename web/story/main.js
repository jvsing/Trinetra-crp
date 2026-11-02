/* Trinetra landing page.
 *
 * A one-second opening screen, then the film full screen with the pipeline (on the real sample) cut into
 * it, then the closing screen.
 * Below it, the eleven pipeline stages can be opened one by one (figures from scripts/build_landing_assets.py).
 */
(() => {
  "use strict";
  document.documentElement.classList.remove("no-js");

  // ---------------------------------------------------------------- links
  // Override the app address with ?app=... when it runs somewhere other than this laptop.
  // Set EMAIL to an address to show "Contact us"; empty hides it.
  const params = new URLSearchParams(location.search);
  const GITHUB = "https://github.com/j-for-jai/trinetra";
  const EMAIL = "";
  const LINKS = {
    app: params.get("app") || "http://localhost:8501",
    github: GITHUB,
    issues: GITHUB + "/issues",
    email: EMAIL ? "mailto:" + EMAIL : "",
  };
  document.querySelectorAll("[data-link]").forEach((a) => {
    const url = LINKS[a.dataset.link];
    if (url) a.href = url; else a.setAttribute("data-hidden", "");
  });

  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const body = document.body;
  if (reduceMotion) document.querySelectorAll(".deco svg").forEach((svg) => svg.pauseAnimations()); // still tails
  addEventListener("scroll", () => body.classList.toggle("scrolled", scrollY > innerHeight * 0.85), { passive: true });

  // ---------------------------------------------------------------- the intro
  // The film fills the screen with the problem written over it. It ends on the doctor's most frustrated frame,
  // where a white panel wipes across with the pipeline shown on the bundled sample, one card per step, using
  // the app's own detector and tracker output (../assets/demo_tracks.json from scripts/build_landing_assets.py),
  // so every box and trail on screen is real. The panel wipes off over the closing thumbs-up (outro.mp4, already
  // playing underneath), and the intro starts again. Skip intro goes to the closing screen, which offers the app.
  const film = document.getElementById("film");
  const outro = document.getElementById("outro");
  const progress = document.getElementById("progress");
  const sound = document.getElementById("sound");
  const filmWrap = document.getElementById("filmWrap");
  const pop = document.getElementById("pop");
  const capC = document.getElementById("capC");
  const endBeat = document.querySelector('[data-beat="end"]');
  const clip = document.getElementById("clip");
  const canvas = document.getElementById("overlay");
  const ctx = canvas.getContext("2d");
  const stepsEl = [...document.querySelectorAll("#steps li")];
  const demo = document.querySelector(".demo");
  const stepNo = document.getElementById("stepNo"), stepTitle = document.getElementById("stepTitle");
  const stepBody = document.getElementById("stepBody"), stepFigure = document.getElementById("stepFigure");
  const report = document.getElementById("report");

  // Problem lines, in seconds into the film (capB lands on the CASA screen).
  const CAPTIONS = [["capA", 0.8], ["capB", 8.0]];
  const STEPS = [
    { title: "Input", body: "A phase-contrast microscopy video goes in. It is checked, sampled at 10 frames a second and prepared for the network.",
      figure: "300 frames<small>from 30 seconds of video</small>", mode: "plain" },
    { title: "Detect & count", body: "A trained YOLO11s network finds every sperm head in every frame.",
      figure: "live", mode: "boxes" },
    { title: "Track", body: "Each head is followed from frame to frame, so it keeps one identity for its whole path.",
      figure: "115 tracks<small>across the full sample</small>", mode: "tracks" },
    { title: "Motility & morphology", body: "Speed and straightness sort every track into a motility class, and each head's shape is measured.",
      figure: "splits", mode: "classes" },
    { title: "Report", body: "Every number and figure lands in one 14-section report.",
      figure: "PDF, JSON, CSV<small>ready to download</small>", mode: "report" },
  ];
  // The panel shows each step for STEP_MS after POP_START, holds, then wipes off; the intro starts again
  // END_HOLD after the outro. (Two clips rather than one seeking film: the local static server has no range
  // requests, so a jump inside a video is not reliable.)
  const POP_START = 500, STEP_MS = 3400, POP_HOLD = 500, WIPE_MS = 340, END_HOLD = 900;
  const POP_MS = POP_START + STEPS.length * STEP_MS + POP_HOLD;

  let timers = [], filmRaf = 0, popped = false, data = null, mode = "plain", raf = 0;
  const caps = CAPTIONS.map(([id, at]) => [document.getElementById(id), at]);
  const later = (ms, fn) => timers.push(setTimeout(fn, ms));
  const clearTimers = () => { timers.forEach(clearTimeout); timers = []; };

  function playFilm() {
    clearTimers();
    body.classList.add("intro-video");
    body.classList.remove("intro-done");
    endBeat.classList.remove("is-on");
    resetPop();
    caps.forEach(([el]) => el.classList.remove("is-on", "is-dim"));
    rewind(film);
    rewind(outro);
    film.play().then(() => { filmRaf = requestAnimationFrame(filmTick); })
      .catch(finish);  // autoplay refused: go straight to the closing screen
  }

  // Back to the start. load() rather than seeking: the local static server has no range requests.
  function rewind(v) {
    v.pause();
    if (v.currentTime > 0 || v.ended) v.load();
  }

  function filmTick() {
    const t = film.currentTime;
    if (film.duration) progress.style.width = `${(t / film.duration) * 100}%`;
    caps.forEach(([el, at], i) => {
      el.classList.toggle("is-on", t >= at);
      el.classList.toggle("is-dim", i < caps.length - 1 && t >= caps[i + 1][1]);
    });
    if (!film.paused && !film.ended) filmRaf = requestAnimationFrame(filmTick);
  }

  // On the frustrated doctor's last frame: strike the problem through, wipe the panel across, walk the pipeline
  // on the sample, then wipe off over the thumbs-up.
  function speedPop() {
    popped = true;
    caps.forEach(([el]) => { el.classList.add("is-on"); el.classList.remove("is-dim"); });
    filmWrap.classList.add("is-cut");
    pop.classList.add("is-on");
    body.classList.add("on-light");  // dark nav and controls while the white panel is up
    clip.currentTime = 0;
    clip.play().catch(() => {});
    loop();
    STEPS.forEach((_, i) => later(POP_START + i * STEP_MS, () => setStep(i)));
    // The thumbs-up starts just before the panel wipes off, so the reveal is already in motion.
    later(POP_MS - WIPE_MS - 120, () => {
      filmWrap.classList.add("is-outro");
      outro.play().catch(() => {});
    });
    later(POP_MS - WIPE_MS, () => {
      pop.classList.add("is-out");
      body.classList.remove("on-light");
      filmWrap.classList.add("is-resumed");
      requestAnimationFrame(() => capC.classList.add("is-on"));
    });
    later(POP_MS, () => { pop.classList.remove("is-on", "is-out"); stopDemo(); });
  }

  function resetPop() {
    popped = false;
    pop.classList.remove("is-on", "is-out");
    body.classList.remove("on-light");
    filmWrap.classList.remove("is-cut", "is-resumed", "is-outro");
    capC.classList.remove("is-on");
    stopDemo();
    setStep(0, true);
  }

  function stopDemo() {
    clip.pause();
    cancelAnimationFrame(raf);
    ctx.clearRect(0, 0, 640, 480);
    report.classList.remove("is-on");
  }

  function finish() {
    clearTimers();
    cancelAnimationFrame(filmRaf);
    film.pause();
    outro.pause();
    resetPop();
    progress.style.width = "0%";
    body.classList.remove("intro-video");
    body.classList.add("intro-done");
    endBeat.classList.add("is-on");
  }

  function setStep(i, instant = false) {
    const s = STEPS[i];
    const apply = () => {
      stepNo.textContent = `${i + 1} of ${STEPS.length}`;
      stepTitle.textContent = s.title;
      stepBody.textContent = s.body;
      stepFigure.innerHTML = s.figure === "splits"
        ? `<span class="splits">
             <div><b>24.4%</b><span><i style="background:${C.prog}"></i>progressive</span></div>
             <div><b>11.3%</b><span><i style="background:${C.np}"></i>non-progressive</span></div>
             <div><b>64.4%</b><span><i style="background:${C.im}"></i>immotile</span></div>
           </span>`
        : s.figure === "live" ? `<span id="liveCount">0</span><small>heads in this frame</small>` : s.figure;
      mode = s.mode;  // switch the picture together with the words
      modeStart = performance.now();
      report.classList.toggle("is-on", mode === "report");
    };
    // Each step pops in as a card: the old one slides out, then the new one springs up, picture first.
    const enter = () => { apply(); demo.classList.remove("is-leave", "is-enter"); void demo.offsetWidth; demo.classList.add("is-enter"); };
    if (instant) { apply(); demo.classList.remove("is-leave", "is-enter"); }
    else if (demo.classList.contains("is-enter")) { demo.classList.add("is-leave"); setTimeout(enter, 260); }
    else enter();
    stepsEl.forEach((li, j) => { li.classList.toggle("done", j < i); li.classList.toggle("now", j === i); });
  }

  // ---------------------------------------------------------------- drawing real detections and tracks
  // Boxes and paths come from demo_tracks.json at 10 frames a second. The clip plays faster than that, so every
  // display frame is drawn with positions interpolated between samples, at the screen's pixel density.
  const C = { prog: "#5fd3a5", np: "#f3b562", im: "#ff7b6b" };
  const TRAIL = 30;      // sampled frames of path kept behind each head (3 s)
  const SCAN_MS = 1200;  // the sweep that reveals detections when "Detect & count" starts
  let tracks = [], loose = [], modeStart = 0;
  const view = { s: 1, x: 0, y: 0 };

  function prepare(d) {
    data = d;
    const byId = {};
    loose = d.frames.map(() => []);
    d.frames.forEach((f, i) => f.boxes.forEach(([x, y, w, h, , tid]) => {
      if (tid == null) { loose[i].push({ x: x + w / 2, y: y + h / 2, w, h }); return; }
      (byId[tid] = byId[tid] || []).push({ i, x: x + w / 2, y: y + h / 2, w, h });
    }));
    tracks = Object.entries(byId).map(([id, raw]) => ({
      cls: d.classes[id],
      raw,
      // the app's 3-point smoothing, endpoints fixed
      smooth: raw.map((q, n) => (n === 0 || n === raw.length - 1) ? q
        : { ...q, x: (raw[n - 1].x + q.x + raw[n + 1].x) / 3, y: (raw[n - 1].y + q.y + raw[n + 1].y) / 3 }),
    }));
  }

  // Position of a track at fractional sample f, or null where it has no detection (gaps up to 3 samples are bridged).
  function at(pts, f) {
    if (f < pts[0].i || f > pts[pts.length - 1].i + 0.999) return null;
    let k = 0;
    while (k + 1 < pts.length && pts[k + 1].i <= f) k++;
    const p = pts[k], q = pts[k + 1];
    if (!q || f - p.i < 1e-6) return f - p.i < 1 ? p : null;
    if (q.i - p.i > 3) return f - p.i < 1 ? p : null;
    const t = (f - p.i) / (q.i - p.i);
    return { x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t, w: p.w + (q.w - p.w) * t, h: p.h + (q.h - p.h) * t };
  }

  function fit() {  // canvas pixels = its box × pixel density; sample coordinates mapped like the video's object-fit: cover
    const dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.max(1, Math.round(canvas.clientWidth * dpr));
    canvas.height = Math.max(1, Math.round(canvas.clientHeight * dpr));
    view.s = Math.max(canvas.width / 640, canvas.height / 480);
    view.x = (canvas.width - 640 * view.s) / 2;
    view.y = (canvas.height - 480 * view.s) / 2;
  }
  new ResizeObserver(fit).observe(canvas);

  function loop() {
    cancelAnimationFrame(raf);
    const draw = () => {
      if (data) render(Math.min(data.frames.length - 1, clip.currentTime * data.sampling_fps));
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
  }

  // Corner brackets around a head; `lit` (0-1) adds a green flash as the sweep finds it.
  function bracket(p, lit = 0) {
    const w = p.w + 4, h = p.h + 4, x = p.x - w / 2, y = p.y - h / 2, c = Math.min(w, h) * 0.32 + 1.5;
    if (lit > 0) { ctx.fillStyle = `rgba(95,211,165,${0.35 * lit})`; ctx.fillRect(x, y, w, h); }
    ctx.strokeStyle = lit > 0 ? `rgba(${Math.round(255 - 160 * lit)},${Math.round(255 - 44 * lit)},${Math.round(255 - 90 * lit)},.95)` : "rgba(255,255,255,.92)";
    ctx.lineWidth = 1.15;
    ctx.beginPath();
    ctx.moveTo(x, y + c); ctx.lineTo(x, y); ctx.lineTo(x + c, y);
    ctx.moveTo(x + w - c, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + c);
    ctx.moveTo(x + w, y + h - c); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - c, y + h);
    ctx.moveTo(x + c, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - c);
    ctx.stroke();
  }

  // A fading path behind the head: a soft glow, then the line itself, transparent at the tail.
  function trail(t, f, head, color) {
    const pts = t.smooth.filter((p) => p.i > f - TRAIL && p.i <= f);
    if (!pts.length) return;
    pts.push(head);
    const tail = pts[0];
    ctx.lineJoin = ctx.lineCap = "round";
    ctx.beginPath();
    pts.forEach((p, n) => (n ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
    const g = ctx.createLinearGradient(tail.x, tail.y, head.x, head.y);
    g.addColorStop(0, color + "00");
    g.addColorStop(1, color + "40");
    ctx.strokeStyle = g; ctx.lineWidth = 5; ctx.stroke();
    const g2 = ctx.createLinearGradient(tail.x, tail.y, head.x, head.y);
    g2.addColorStop(0, color + "00");
    g2.addColorStop(0.35, color + "99");
    g2.addColorStop(1, color);
    ctx.strokeStyle = g2; ctx.lineWidth = 1.8; ctx.stroke();
  }

  function dot(p, color, pulse) {
    ctx.fillStyle = color + "33";
    ctx.beginPath(); ctx.arc(p.x, p.y, 5 + 2 * pulse, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(p.x, p.y, 2.6, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,.9)"; ctx.lineWidth = 0.9; ctx.stroke();
  }

  function ring(p, color) {
    ctx.strokeStyle = color; ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.arc(p.x, p.y, Math.max(p.w, p.h) / 2 + 2, 0, Math.PI * 2); ctx.stroke();
  }

  function render(f) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(view.s, 0, 0, view.s, view.x, view.y);
    if (mode === "plain") return;
    if (mode === "report") { ctx.fillStyle = "rgba(11,12,11,.55)"; ctx.fillRect(0, 0, 640, 480); return; }
    const idx = Math.floor(f), now = performance.now();
    if (mode === "boxes") {
      // a sweep down the frame finds the heads; the count climbs with it
      const k = Math.min(1, (now - modeStart) / SCAN_MS), scanY = k * 480;
      let n = 0;
      const show = (p) => {
        if (p.y > scanY) return;
        n++;
        bracket(p, k < 1 ? Math.max(0, 1 - (scanY - p.y) / 60) : 0);
      };
      for (const t of tracks) { const p = at(t.raw, f); if (p) show(p); }
      loose[idx].forEach(show);
      if (k < 1) {
        const g = ctx.createLinearGradient(0, scanY - 40, 0, scanY);
        g.addColorStop(0, "rgba(95,211,165,0)");
        g.addColorStop(1, "rgba(95,211,165,.35)");
        ctx.fillStyle = g; ctx.fillRect(0, scanY - 40, 640, 40);
        ctx.fillStyle = "rgba(95,211,165,.95)"; ctx.fillRect(0, scanY - 1, 640, 1.5);
      }
      const el = document.getElementById("liveCount");
      if (el && el.textContent !== String(n)) el.textContent = n;
      return;
    }
    // tracks: every moving head draws its path; classes: paths coloured by motility class, immotile heads ringed
    const pulse = (Math.sin(now / 260) + 1) / 2;
    for (const t of tracks) {
      const head = at(t.smooth, f);
      if (!head) continue;
      const moving = t.cls === "progressive" || t.cls === "non_progressive";
      if (!moving) {
        if (mode === "classes" && t.cls === "immotile") ring(head, C.im);
        else { const b = at(t.raw, f); if (b) { ctx.globalAlpha = 0.35; bracket(b); ctx.globalAlpha = 1; } }
        continue;
      }
      const color = mode === "tracks" || t.cls === "progressive" ? C.prog : C.np;
      trail(t, f, head, color);
      dot(head, color, pulse);
    }
  }

  // ---------------------------------------------------------------- controls
  film.addEventListener("ended", () => { cancelAnimationFrame(filmRaf); if (!popped) speedPop(); });
  outro.addEventListener("ended", () => later(END_HOLD, playFilm));  // the intro loops until Skip intro
  document.getElementById("skip").addEventListener("click", finish);
  document.getElementById("replay").addEventListener("click", () => { scrollTo({ top: 0 }); playFilm(); });
  sound.addEventListener("click", () => {
    film.muted = outro.muted = !film.muted;
    sound.textContent = film.muted ? "Sound on" : "Sound off";
    sound.setAttribute("aria-pressed", String(!film.muted));
  });

  fetch("../assets/demo_tracks.json").then((r) => r.json()).then(prepare).catch(() => {});
  // Opening screen for a second, then the film (or straight to the closing screen without motion).
  const BOOT_MS = 1000;
  setTimeout(() => {
    document.getElementById("boot").classList.add("is-gone");
    if (reduceMotion) finish(); else playFilm();
  }, BOOT_MS);

  // ---------------------------------------------------------------- pipeline
  const STAGES = [
    { n: "Video check", text: "Opens the file and decodes one frame to prove it is a readable video, then reads its size, frame rate, length and codec.",
      in: "An AVI, MP4 or MOV file", out: "Video details, or a clear reason the file was rejected" },
    { n: "Frame sampling", text: "Takes up to 300 consecutive frames at 10 per second. Skipped frames are never decoded, and kept frames are stored in grey to save memory.",
      in: "The checked video", out: "Frames 0.1 s apart, each with its timestamp" },
    { n: "Preparation", text: "Gets each frame ready for the network: grey to three channels, fitted to its 480 × 640 input, pixel values scaled to 0–1. If the trained model is missing, a classical detector takes over.",
      in: "Grey frames", out: "Network-ready frames" },
    { n: "Detection & count", text: "The YOLO11s network, fine-tuned on expert-annotated VISEM-Tracking video, draws a box around every sperm head. Weak boxes (confidence below 0.425) and duplicates are removed.",
      in: "One frame at a time", out: "Boxes, confidences and a count per frame", img: "pipe_01.png", alt: "Detector boxes in yellow over expert boxes in blue" },
    { n: "Tracking", text: "Links each head to the nearest detection in the next frame, within 25 pixels, so it keeps one ID. A head can go missing for two frames without losing its track.",
      in: "Boxes from every frame", out: "Tracks with persistent IDs", img: "pipe_02.png", alt: "Sperm trajectories coloured by motility class" },
    { n: "Motility", text: "Measures each track's curved-path speed (VCL), straight-line speed (VSL) and straightness, then sorts it into progressive, non-progressive or immotile with stated thresholds.",
      in: "Tracks", out: "Motility class per track and percentages for the sample", img: "kinematics.png", alt: "VCL against VSL for every track" },
    { n: "Morphology", text: "Measures the head outline of each track's clearest detection: area, aspect ratio, circularity, convexity, solidity. These describe shape; they are not a clinical morphology grade.",
      in: "Each track's best detection", out: "Seven shape categories", img: "pipe_05.png", alt: "Distribution of head-shape categories" },
    { n: "Statistics", text: "Turns per-track values into numbers for the whole sample, and scores the run against expert annotations when they exist. Concentration and viability are reported as not estimated.",
      in: "Every track and class", out: "Sample summary and accuracy scores" },
    { n: "Figures", text: "Draws the figures a person needs to check the result: detection and trajectory overlays, motility and shape charts, counts over time.",
      in: "All results", out: "Up to eight figures" },
    { n: "Written summary", text: "Optionally asks a language model (Groq) to describe the numbers in plain English. It sees only summary numbers. Without a working key, a clearly labelled template is used instead.",
      in: "Summary numbers", out: "A short interpretation" },
    { n: "Report", text: "Puts everything into a 14-section report where every value says where it came from: measured, rule-based, or not estimated.",
      in: "All results and figures", out: "PDF, JSON and CSV files", img: "report_page.jpg", alt: "First page of a generated report" },
  ];
  const list = document.getElementById("pipeList");
  const panel = document.getElementById("pipePanel");
  list.innerHTML = STAGES.map((s, i) =>
    `<button class="stage-btn" role="tab" id="st-${i}" aria-controls="pipePanel" aria-selected="false" tabindex="-1" data-i="${i}"><span>${i + 1}</span><span>${s.n}</span></button>`).join("");
  let cur = 0;
  const select = (i, focus) => {
    cur = (i + STAGES.length) % STAGES.length;
    [...list.children].forEach((b, j) => { b.setAttribute("aria-selected", String(j === cur)); b.tabIndex = j === cur ? 0 : -1; });
    const btn = list.children[cur];
    if (focus) btn.focus();
    if (list.scrollWidth > list.clientWidth) list.scrollTo({ left: btn.offsetLeft - 20, behavior: "smooth" });
    const s = STAGES[cur];
    panel.setAttribute("aria-labelledby", btn.id);
    panel.innerHTML = `<div class="panel__inner">
      <p class="panel__no">Stage ${cur + 1} of ${STAGES.length}</p>
      <h3 class="panel__title">${s.n}</h3>
      <p class="panel__text">${s.text}</p>
      <dl class="panel__io"><div><dt>Takes</dt><dd>${s.in}</dd></div><div><dt>Gives</dt><dd>${s.out}</dd></div></dl>
      ${s.img ? `<figure class="panel__img"><img src="../assets/${s.img}" alt="${s.alt}" loading="lazy"></figure>` : ""}
      <div class="panel__nav">
        <button type="button" data-step="-1" ${cur === 0 ? "disabled" : ""}>Previous: ${cur > 0 ? STAGES[cur - 1].n : ""}</button>
        <button type="button" data-step="1" ${cur === STAGES.length - 1 ? "disabled" : ""}>Next: ${cur < STAGES.length - 1 ? STAGES[cur + 1].n : ""}</button>
      </div></div>`;
  };
  list.addEventListener("click", (e) => { const b = e.target.closest(".stage-btn"); if (b) select(+b.dataset.i); });
  list.addEventListener("keydown", (e) => {
    const k = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (k) { e.preventDefault(); select(cur + k, true); }
  });
  panel.addEventListener("click", (e) => { const b = e.target.closest("[data-step]"); if (b) select(cur + +b.dataset.step); });
  select(0);
})();
