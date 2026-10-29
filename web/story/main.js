/* Trinetra — scroll story.
 *
 * Scroll position picks a frame of the pre-rendered 3D film (frames/<variant>/f_0000.webp ...)
 * and paints it on a fixed canvas, to the right of the text column so the two never overlap.
 * Each of the five chapters owns one shot of the film; the chapter's progress (0..1) is exposed
 * to CSS as --p, and each text stage gets scroll-scrubbed --e (enter) / --x (exit) values.
 */
(() => {
  "use strict";

  // Where the real app lives. Override with ?app=...&api=... when deployed elsewhere.
  const params = new URLSearchParams(location.search);
  const CONFIG = {
    appUrl: params.get("app") || "http://localhost:8501",
    apiUrl: params.get("api") || "http://127.0.0.1:8000",
  };

  // Used when manifest.json can't be fetched (e.g. the page was opened straight from disk).
  // Keep in sync with scripts/build_story_frames.py output.
  const FALLBACK_MANIFEST = {
    background: "#f7f8fa",
    hero: { src: "media/hero.mp4", poster: "media/hero_poster.webp", duration: 11.756, beats: [0, 3.506, 7.287], window: 0.74 },
    variants: {
      desktop: { path: "frames/desktop/f_{i}.webp", count: 825, shots: [[0, 150], [151, 260], [261, 446], [447, 632], [633, 824]] },
      mobile: { path: "frames/mobile/f_{i}.webp", count: 413, shots: [[0, 75], [75, 130], [130, 223], [223, 316], [316, 412]] },
    },
  };

  // Every shot keeps its subject in the right ~74% of the frame; the left strip is empty studio.
  const SRC_LEFT = 0.26;
  const STAGE_FADE = 0.06; // fraction of a chapter spent fading a text stage in or out

  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = matchMedia("(pointer: fine)").matches;
  const stackedLayout = matchMedia("(max-width: 820px)");
  const saveData = !!(navigator.connection && navigator.connection.saveData);

  const canvas = document.getElementById("stage");
  const ctx = canvas.getContext("2d", { alpha: false });
  const loaderEl = document.getElementById("loader");
  const loaderPct = document.getElementById("loaderPct");
  const progressBar = document.getElementById("progressBar");
  const chapters = [...document.querySelectorAll(".chapter")];
  const heroEl = document.querySelector(".hero");
  const heroVideo = document.getElementById("heroVideo");
  const beatItems = [...document.querySelectorAll(".beats li")];
  const aboutEl = document.getElementById("about");
  const navLinks = [...document.querySelectorAll("[data-nav]")];
  const firstCopy = document.querySelector(".copy");

  const stages = [...document.querySelectorAll(".stage")].map((el) => {
    [...el.children].forEach((child, n) => child.style.setProperty("--n", n));
    return {
      el,
      chapter: chapters.indexOf(el.closest(".chapter")),
      from: parseFloat(el.dataset.in || "0"),
      to: parseFloat(el.dataset.out || "1"),
      shown: null,
    };
  });
  const reveals = [...document.querySelectorAll(".reveal")].map((el) => ({
    el,
    chapter: chapters.indexOf(el.closest(".chapter")),
    from: parseFloat(el.dataset.in || "0"),
    to: parseFloat(el.dataset.out || "1"),
    on: false,
  }));

  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const smooth = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

  let film = null;       // { url(i), count, shots }
  let bg = FALLBACK_MANIFEST.background;
  let images = [];
  let loaded = [];
  let loadedCount = 0;
  let target = 0;        // frame the scroll position asks for
  let current = 0;       // smoothed frame actually shown
  let drawnIndex = -1;
  let needsDraw = true;
  let bounds = [];
  let viewW = 0, viewH = 0, dpr = 1, textRight = 0;
  let activeNav = -1;
  let lenis = null;
  let hero = null;       // { beats: [start s, ...], duration } from the manifest
  let heroFade = 0;      // 0 = opening video showing, 1 = scroll film showing
  let activeBeat = -1;
  let loaderDone = false;

  function finishLoader() {
    if (loaderDone) return;
    loaderDone = true;
    loaderEl.classList.add("done");
  }

  /* ---------------- Film loading ---------------- */

  async function loadManifest() {
    try {
      const res = await fetch("frames/manifest.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      return await res.json();
    } catch {
      return FALLBACK_MANIFEST;
    }
  }

  function loadOrder(count) {
    // First frame, then a coarse pass across the whole film so any scroll position has
    // something close to show, then everything else in order.
    const order = [0];
    const seen = new Set(order);
    for (let i = 8; i < count; i += 8) { order.push(i); seen.add(i); }
    if (!seen.has(count - 1)) { order.push(count - 1); seen.add(count - 1); }
    for (let i = 0; i < count; i++) if (!seen.has(i)) order.push(i);
    return order;
  }

  function preload() {
    const order = loadOrder(film.count);
    const coarse = Math.ceil(film.count / 8) + 1;
    let next = 0;
    setTimeout(() => { if (loaded[0]) finishLoader(); }, 6000);
    setTimeout(finishLoader, 12000);

    const pump = () => {
      if (next >= order.length) return;
      const i = order[next++];
      const img = new Image();
      img.decoding = "async";
      img.src = film.url(i);
      const done = () => {
        images[i] = img;
        loaded[i] = true;
        loadedCount++;
        if (!loaderDone) {
          loaderPct.textContent = Math.min(100, Math.round((loadedCount / coarse) * 100)) + "%";
          if (loaded[0] && loadedCount >= coarse) finishLoader();
        }
        if (Math.abs(i - Math.round(current)) < 12) needsDraw = true;
        pump();
      };
      img.decode().then(done, () => { if (img.complete && img.naturalWidth) done(); else pump(); });
    };
    for (let k = 0; k < 6; k++) pump();
  }

  function nearestLoaded(i) {
    if (loaded[i]) return i;
    for (let d = 1; d < film.count; d++) {
      if (loaded[i - d]) return i - d;
      if (loaded[i + d]) return i + d;
    }
    return -1;
  }

  /* ---------------- Drawing ---------------- */

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    viewW = window.innerWidth;
    viewH = window.innerHeight;
    canvas.width = Math.round(viewW * dpr);
    canvas.height = Math.round(viewH * dpr);
    bounds = chapters.map((el) => ({ top: el.offsetTop, height: el.offsetHeight }));
    textRight = firstCopy ? firstCopy.getBoundingClientRect().right : viewW * 0.4;
    layoutHeroVideo();
    needsDraw = true;
    onScroll();
  }

  // The opening video sits exactly where the live-action window sits inside the scroll film's frames
  // (a WINDOW-scaled, vertically centred box spanning the cropped frame), so the dissolve lines up.
  function layoutHeroVideo() {
    const p = placement(1600, 900);
    const scale = hero?.window ?? 0.74;
    const root = document.documentElement.style;
    root.setProperty("--hero-x", `${p.x}px`);
    root.setProperty("--hero-y", `${p.y + (p.h * (1 - scale)) / 2}px`);
    root.setProperty("--hero-w", `${p.w}px`);
    root.setProperty("--hero-h", `${p.h * scale}px`);
  }

  function placement(iw, ih) {
    const sx = iw * SRC_LEFT, sw = iw - sx;
    if (stackedLayout.matches || viewW / viewH < 0.9) {
      // Stacked layout: the film sits at the top, full width, and the cards scroll beneath it.
      const w = viewW, h = (w * ih) / sw;
      return { sx, sw, x: 0, y: 56, w, h, edges: "bottom" };
    }
    // Split layout: the film fills the area right of the text column, anchored right, centred below the bar.
    const left = Math.min(textRight + 48, viewW * 0.52);
    const right = viewW;
    let s = (right - left) / sw;
    if (ih * s > viewH * 1.02) s = (viewH * 1.02) / ih;
    const w = sw * s, h = ih * s;
    const top = 60;
    const y = h < viewH - top ? top + (viewH - top - h) / 2 : (viewH - h) / 2;
    return { sx, sw, x: right - w, y, w, h, edges: "left" };
  }

  function draw(index) {
    const img = images[index];
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, viewW, viewH);
    if (!img) return;
    const p = placement(img.naturalWidth, img.naturalHeight);
    ctx.drawImage(img, p.sx, 0, p.sw, img.naturalHeight, p.x, p.y, p.w, p.h);
    // Feather the cut edge into the page so the film has no hard border.
    if (p.edges === "left") feather(p.x, 0, p.x + 120, 0, p.x - 1, 0, 121, viewH);
    else feather(0, p.y + p.h - 90, 0, p.y + p.h, 0, p.y + p.h - 90, viewW, 91, true);
    drawnIndex = index;
  }

  function feather(x0, y0, x1, y1, rx, ry, rw, rh, reverse = false) {
    const g = ctx.createLinearGradient(x0, y0, x1, y1);
    g.addColorStop(0, hexToRgba(bg, reverse ? 0 : 1));
    g.addColorStop(1, hexToRgba(bg, reverse ? 1 : 0));
    ctx.fillStyle = g;
    ctx.fillRect(rx, ry, rw, rh);
  }

  function hexToRgba(hex, a) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  }

  /* ---------------- Scroll → chapter progress → frame + text ---------------- */

  function onScroll() {
    if (!bounds.length) return;
    const y = lenis ? lenis.scroll : window.scrollY;
    let chapter = 0;
    for (let i = 0; i < bounds.length; i++) if (y >= bounds[i].top - 1) chapter = i;

    // --p for CSS: progress through each chapter's pinned span.
    bounds.forEach((b, i) => {
      const span = Math.max(1, b.height - viewH);
      const p = clamp((y - b.top) / span, 0, 1);
      if (chapters[i]._p !== p) {
        chapters[i].style.setProperty("--p", p.toFixed(4));
        chapters[i]._p = p;
      }
    });

    // Film progress runs across the whole chapter so shots hand over without a pause;
    // the last chapter finishes exactly at the end of its pinned span.
    if (film) {
      const b = bounds[chapter];
      const last = chapter === bounds.length - 1;
      const t = clamp((y - b.top) / Math.max(1, last ? b.height - viewH : b.height), 0, 1);
      const [a, z] = film.shots[chapter];
      target = reduceMotion ? Math.max(a, z - 2) : a + t * (z - a);
      if (y < bounds[0].top) target = 0;
    }

    updateStages();
    updateHero(y);

    for (const r of reveals) {
      const p = chapters[r.chapter]?._p ?? 0;
      const on = p >= r.from && p <= r.to;
      if (on !== r.on) { r.on = on; r.el.classList.toggle("on", on); }
    }

    // Nav: 0 is the opening, 1..n the film chapters, then About.
    let navIndex = chapter + 1;
    if (y < bounds[0].top - viewH * 0.5) navIndex = 0;
    if (aboutEl && y >= aboutEl.offsetTop - viewH * 0.5) navIndex = chapters.length + 1;
    if (navIndex !== activeNav) {
      activeNav = navIndex;
      navLinks.forEach((a, i) => { if (i === navIndex) a.setAttribute("aria-current", "step"); else a.removeAttribute("aria-current"); });
    }

    const max = document.documentElement.scrollHeight - viewH;
    progressBar.style.width = (max > 0 ? (y / max) * 100 : 0).toFixed(2) + "%";
  }

  // Opening: while the hero is on screen the video plays on its own; scrolling through the hero
  // fades its captions out and dissolves the video into the scroll film's first frame.
  function updateHero(y) {
    if (!heroEl) return;
    const span = Math.max(viewH * 0.6, heroEl.offsetHeight - viewH);
    const p = clamp((y - heroEl.offsetTop) / span, 0, 1);
    heroEl.style.setProperty("--p", p.toFixed(4));
    heroEl.style.setProperty("--hx", smooth((p - 0.12) / 0.5).toFixed(3));
    heroFade = smooth((p - 0.3) / 0.55);
    heroVideo.style.opacity = (1 - heroFade).toFixed(3);
    canvas.style.opacity = heroFade.toFixed(3);
    syncHeroPlayback();
  }

  function syncHeroPlayback() {
    if (!hero || reduceMotion) return;
    const visible = heroFade < 0.999 && !document.hidden;
    if (visible && heroVideo.paused) heroVideo.play().catch(() => {});
    else if (!visible && !heroVideo.paused) heroVideo.pause();
  }

  // Captions follow the video: the active one opens and its bar fills; earlier ones stay full.
  function updateBeats() {
    if (!hero || !beatItems.length) return;
    const t = heroVideo.currentTime || 0;
    let i = 0;
    while (i + 1 < hero.beats.length && t >= hero.beats[i + 1]) i++;
    const end = hero.beats[i + 1] ?? (heroVideo.duration || hero.duration);
    const fill = clamp((t - hero.beats[i]) / Math.max(0.1, end - hero.beats[i]), 0, 1);
    beatItems.forEach((li, j) => {
      li.style.setProperty("--bp", j < i ? 1 : j === i ? fill.toFixed(3) : 0);
      if (j === i && i !== activeBeat) li.classList.add("active");
      else if (j !== i) li.classList.remove("active");
    });
    activeBeat = i;
  }

  function updateStages() {
    if (stackedLayout.matches) {
      // Stacked layout: every stage is a normal card in the flow.
      for (const s of stages) {
        if (s.shown !== "stacked") { s.shown = "stacked"; s.el.style.visibility = ""; countUp(s.el); }
      }
      return;
    }
    for (const s of stages) {
      const p = chapters[s.chapter]._p ?? 0;
      const enter = s.from <= 0 ? 1 : smooth((p - s.from) / STAGE_FADE);
      const exit = s.to >= 1 ? 0 : smooth((p - (s.to - STAGE_FADE)) / STAGE_FADE);
      s.el.style.setProperty("--e", enter.toFixed(3));
      s.el.style.setProperty("--x", exit.toFixed(3));
      const visible = enter * (1 - exit) > 0.002;
      if (visible !== s.shown) {
        s.shown = visible;
        s.el.style.visibility = visible ? "visible" : "hidden";
        if (visible) countUp(s.el);
      }
    }
  }

  /* ---------------- Pointer depth (parallax / tilt) ---------------- */

  let pointerX = 0, pointerY = 0, mx = 0, my = 0;
  if (finePointer && !reduceMotion) {
    window.addEventListener("pointermove", (e) => {
      pointerX = (e.clientX / viewW) * 2 - 1;
      pointerY = (e.clientY / viewH) * 2 - 1;
    }, { passive: true });
    document.addEventListener("pointerleave", () => { pointerX = 0; pointerY = 0; });
  }

  /* ---------------- Frame loop ---------------- */

  let lastT = performance.now();
  function tick(now) {
    const dt = Math.min(64, now - lastT);
    lastT = now;
    if (lenis) lenis.raf(now);
    if (heroFade < 1) updateBeats();

    if (film) {
      if (reduceMotion) current = target;
      else {
        current += (target - current) * (1 - Math.pow(0.78, dt / 16.67));
        if (Math.abs(target - current) < 0.02) current = target;
      }
      const idx = nearestLoaded(clamp(Math.round(current), 0, film.count - 1));
      if (idx >= 0 && (idx !== drawnIndex || needsDraw)) {
        draw(idx);
        needsDraw = false;
      } else if (needsDraw && idx < 0) {
        draw(-1);
      }
    }

    if (finePointer && !reduceMotion) {
      const k = 1 - Math.pow(0.9, dt / 16.67);
      const nx = mx + (pointerX - mx) * k;
      const ny = my + (pointerY - my) * k;
      if (Math.abs(nx - mx) > 0.0005 || Math.abs(ny - my) > 0.0005) {
        mx = nx; my = ny;
        document.documentElement.style.setProperty("--mx", mx.toFixed(4));
        document.documentElement.style.setProperty("--my", my.toFixed(4));
      }
    }
    requestAnimationFrame(tick);
  }

  /* ---------------- Small touches ---------------- */

  function countUp(scope) {
    for (const el of scope.querySelectorAll("[data-count]")) {
      const end = Number(el.dataset.count);
      const fmt = (v) => Math.round(v).toLocaleString("en-US");
      if (reduceMotion || el._counted) { el.textContent = fmt(end); continue; }
      el._counted = true;
      const start = performance.now();
      const dur = 1300;
      const step = (t) => {
        const k = clamp((t - start) / dur, 0, 1);
        el.textContent = fmt(end * (1 - Math.pow(1 - k, 3)));
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }

  function scatterAssembly() {
    // Deterministic pseudo-random start positions for the stage chips that fly together in chapter 5.
    document.querySelectorAll(".assembly li").forEach((li, k) => {
      const r = (n) => { const s = Math.sin((k + 1) * 12.9898 + n * 78.233) * 43758.5453; return s - Math.floor(s); };
      li.style.setProperty("--sx", `${Math.round((r(1) - 0.5) * 520)}px`);
      li.style.setProperty("--sy", `${Math.round((r(2) - 0.5) * 320)}px`);
      li.style.setProperty("--sz", `${Math.round(-200 - r(3) * 500)}px`);
      li.style.setProperty("--sr", `${Math.round((r(4) - 0.5) * 70)}deg`);
    });
  }

  function scrollToY(y) {
    if (lenis) lenis.scrollTo(y, { duration: 1.6 });
    else window.scrollTo({ top: y, behavior: reduceMotion ? "auto" : "smooth" });
  }

  function wireLinks() {
    document.querySelectorAll('[data-link="app"]').forEach((a) => (a.href = CONFIG.appUrl));
    document.querySelectorAll('[data-link="api"]').forEach((a) => (a.href = CONFIG.apiUrl + "/docs"));

    // In-page links land where the chapter's first story beat is fully visible.
    document.querySelectorAll('a[href^="#"]').forEach((a) => {
      a.addEventListener("click", (e) => {
        const id = a.getAttribute("href").slice(1);
        const el = document.getElementById(id);
        if (!el) return;
        e.preventDefault();
        const i = chapters.indexOf(el);
        let y = el === heroEl ? 0 : el.offsetTop;
        if (i >= 0 && !stackedLayout.matches) y += (bounds[i].height - viewH) * 0.16;
        scrollToY(y);
        history.replaceState(null, "", "#" + id);
      });
    });

    // Clicking a caption jumps the opening video to that moment.
    beatItems.forEach((li, j) => {
      li.querySelector("button").addEventListener("click", () => {
        if (!hero) return;
        heroVideo.currentTime = hero.beats[j] + 0.05;
        if (!reduceMotion) heroVideo.play().catch(() => {});
        updateBeats();
      });
    });
  }

  function setupHero(manifest) {
    hero = manifest.hero || null;
    if (!hero || !heroEl) { finishLoader(); return; }
    const v = manifest.version ? `?v=${manifest.version}` : "";
    heroVideo.poster = hero.poster + v;
    heroVideo.src = hero.src + v;
    heroVideo.preload = "auto";
    heroVideo.muted = true; // required for autoplay
    heroVideo.addEventListener("canplay", finishLoader, { once: true });
    heroVideo.addEventListener("error", finishLoader, { once: true });
    setTimeout(finishLoader, 4000);
    if (reduceMotion) document.querySelector(".beats")?.classList.add("static");
    document.addEventListener("visibilitychange", syncHeroPlayback);
    layoutHeroVideo();
    syncHeroPlayback();
    updateBeats();
  }

  async function ping(url) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 2500);
    try {
      // no-cors: an opaque response still proves the server answered; a network error means it's down.
      await fetch(url, { mode: "no-cors", cache: "no-store", signal: ctrl.signal });
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }

  async function checkServices() {
    const [app, api] = await Promise.all([
      ping(CONFIG.appUrl + "/_stcore/health"),
      ping(CONFIG.apiUrl + "/health"),
    ]);
    document.querySelector('[data-service="app"]').dataset.state = app ? "up" : "down";
    document.querySelector('[data-service="api"]').dataset.state = api ? "up" : "down";
    const hint = document.getElementById("ctaHint");
    if (app && api) hint.textContent = "The app and API are both running.";
    else if (app) hint.textContent = "The app is running. The API is offline; start it to use the API docs.";
    else hint.textContent = "The app isn't running yet. From the project folder run: powershell -ExecutionPolicy Bypass -File .\\run_all.ps1";
  }

  /* ---------------- Boot ---------------- */

  async function boot() {
    if (!reduceMotion && typeof window.Lenis === "function") {
      lenis = new window.Lenis({ lerp: 0.085, smoothWheel: true, wheelMultiplier: 0.9 });
      lenis.on("scroll", onScroll);
    } else {
      window.addEventListener("scroll", onScroll, { passive: true });
    }
    scatterAssembly();
    wireLinks();
    window.addEventListener("resize", resize);
    stackedLayout.addEventListener("change", resize);
    resize();
    requestAnimationFrame(tick);

    const manifest = await loadManifest();
    bg = manifest.background || bg;
    setupHero(manifest);
    const name = stackedLayout.matches || saveData ? "mobile" : "desktop";
    const v = manifest.variants[name] || manifest.variants.desktop;
    film = {
      count: v.count,
      shots: v.shots,
      url: (i) => v.path.replace("{i}", String(i).padStart(4, "0")) + (manifest.version ? `?v=${manifest.version}` : ""),
    };
    images = new Array(film.count);
    loaded = new Array(film.count).fill(false);
    onScroll();
    current = target;
    preload();

    checkServices();
    setInterval(() => { if (!document.hidden) checkServices(); }, 10000);
  }

  boot();
})();
