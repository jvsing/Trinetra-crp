# Trinetra — Pipeline Loader Video Script

The video the app plays **while an analysis runs**, so the screen is never idle. It covers all 11
pipeline stages with **4 keyframe images and 3 videos**. The look is light and minimal, and it matches
the Streamlit theme (`#f7f8fa` background, teal `#0d9488`).

| Video | Frames | Stages it shows (in order, from `STAGES` in `backend/app/services/pipeline.py`) |
|---|---|---|
| **1 · Sample in** | K1 → K2 | ingestion · frame extraction · preprocessing |
| **2 · Find & follow** | K2 → K3 | detection · tracking · motility · morphology |
| **3 · Make sense** | K3 → K4 | statistical aggregation · visualization · report generation · LLM interpretation |

## How to make it

1. Make the 4 keyframes in one image model (Midjourney v7, Imagen 4, GPT-Image, Flux). Use the **same
   seed** for all of them, and use K1 as the style reference for the other three.
2. Make each video in **first-and-last-frame mode**. Tools that support it: Veo 3 "Frames to Video",
   Kling "start & end frame", Runway Gen-4 keyframes, Luma Ray 2 keyframes.
3. Settings: **16:9, 1920×1080, 10 s, 24 fps, no audio.** Put the STYLE block at the top of every prompt
   and attach the NEGATIVE prompt.

Video 2 ends on K3 and video 3 starts on K3, so the three videos join with no visible cut.

---

## STYLE (top of every prompt)

```
Minimal, premium scientific product render, photorealistic 3D, Unreal Engine 5 quality.
Seamless soft off-white studio void #F7F8FA, identical in every frame. Hero objects: a white ceramic
microscope objective lens with one thin teal ring (#0D9488), and clear bevelled glass microscope slides
with a faint teal edge glow. Microscopy looks like real phase-contrast footage: pale grey fluid, sperm
with smooth oval heads and thin beating tails. Overlays are thin, clean, flat lines in teal with
sparing amber #F59E0B and slate #64748B. Soft top-left key light, soft shadows, subtle glass caustics.
One slow continuous camera move, no cuts. Calm, fresh, Apple-keynote minimal, lots of empty space.
Keep the lower 20% of the frame empty (the app draws the stage name and progress there).
```

## NEGATIVE (attach to every request)

```
text, letters, numbers, labels, logos, watermarks, cuts, transitions, fade to black, flicker, flashes,
lens flare, grain, dark background, neon, glitch, clutter, fast motion, shaky camera, cartoon,
plastic look, hands, people, faces, blood, organs.
```

AI video garbles text, so the app draws all text, numbers and progress on top of the video.

---

## 4 KEYFRAMES

**K1 — Slide under the lens**
```
Three-quarter view from slightly above. The white microscope lens hangs from the top of the frame,
pointing down, teal ring glowing softly. Below it lies one clear glass slide with a drop of pale
fluid under a square cover slip. Upper-centre composition, wide empty off-white space.
```

**K2 — Clean frame**
```
One large rectangular glass frame floats front-on in the centre, showing a cleaned microscope view:
flat white background, about twenty sperm heads as crisp dark-teal ovals with faint tails. Two ghost
copies of the frame sit slightly behind it, offset, like a stack of video frames.
```

**K3 — One cell measured**
```
A single large translucent 3D sperm head with a short midpiece and the start of its tail floats in
the centre. Hairline teal guides surround it: a fitted ellipse, a long axis and a short axis at right
angles, and a thin outline of its edge. Behind it, softly out of focus, three thin parallel glass
lanes holding teal, amber and slate path lines.
```

**K4 — Report done**
```
A crisp white A4 report sheet floats front-on and centred, with a soft shadow. It has a teal header
bar, a small microscope thumbnail with teal boxes, three small bar charts, and rows of blank grey
lines instead of text. A thin teal ring hovers above it like a seal. The microscope lens above looks
straight at the viewer, ring glowing steadily.
```

---

## 3 VIDEOS (10 s each)

End every prompt with: `One smooth continuous move, no cuts. End exactly on the last-frame image.`

**Video 1 — Sample in** (first frame K1 → last frame K2)
```
0–3 s: a thin teal scan line sweeps across the slide and the lens ring pulses once (checking the
sample). 3–6 s: the camera dives down through the lens into the fluid; sperm swim in a round live
view, and a short strip of glass frames peels off it, one after another. 6–10 s: one frame slides
forward and grows large while a teal line sweeps across it, cleaning it as it goes: the grey background
turns flat white and the heads turn crisp dark-teal. The other frames settle behind it as ghost copies.
```

**Video 2 — Find & follow** (first frame K2 → last frame K3)
```
0–3 s: thin teal boxes snap around each sperm head one by one, with a tiny soft pop of light, and
follow the heads as they swim. 3–5.5 s: the camera rises to look down at 35 degrees and each head
draws a thin path line behind it: long and straight, curving, or a tiny scribble. 5.5–7.5 s: the
lines peel off and sort into three floating glass lanes — straight teal on top, curving amber in the
middle, slate scribbles at the bottom. 7.5–10 s: one head lifts out of the teal lane toward the camera,
grows large and translucent, turns slowly, and teal measurement guides draw around it.
```

**Video 3 — Make sense** (first frame K3 → last frame K4)
```
0–2.5 s: the large head shrinks away and the lanes melt into liquid light that pours into three glass
cylinders — teal tallest, amber middle, slate shortest. 2.5–5 s: the cylinders tip gently and flatten
into bar charts on white cards; more cards with a scatter plot and a line chart fly in. 5–7.5 s: the
cards shrink onto a white A4 sheet that rises into place while grey lines write themselves across it.
7.5–10 s: a soft band of teal light reads down the page, a thin teal ring draws itself above the sheet,
and the lens turns to look at the viewer. Stillness.
```

---

## Export (ffmpeg)

Install it once with `winget install Gyan.FFmpeg`. Put the clips in
`frontend/advanced_frontend/loader/` and run:

```powershell
cd frontend/advanced_frontend/loader
foreach ($n in 1..3) {
  ffmpeg -y -i raw_video$n.mp4 -t 10 -vf scale=1280:-2 -an -c:v libvpx-vp9 -b:v 0 -crf 34 video$n.webm
}
# seam check: last frame of video 1 vs first frame of video 2 (same for 2 -> 3)
ffmpeg -sseof -0.05 -i video1.webm -vframes 1 v1_last.png
ffmpeg -i video2.webm -vframes 1 v2_first.png
```

If a pair doesn't match, make that video again. The target size is about 1–2 MB per video.

---

## How the app plays it

The timestamps in the prompts mark one segment per stage. The player listens to `on_progress(stages)`
in `streamlit_app.py`.

| Stage | Video · segment |
|---|---|
| ingestion / frame extraction / preprocessing | 1 · 0–3 / 3–6 / 6–10 s |
| detection / tracking / motility / morphology | 2 · 0–3 / 3–5.5 / 5.5–7.5 / 7.5–10 s |
| aggregation / visualization / report / interpretation | 3 · 0–2.5 / 2.5–5 / 5–7.5 / 7.5–10 s |

- The video plays up to the **end of the current stage's segment**. If the stage is still running, it
  **holds that frame** with a slow 2% zoom so the screen never looks frozen. When the stage finishes,
  playback continues.
- A stage that finishes early still plays its segment, so the viewer sees every step.
- A **skipped** stage (for example, LLM turned off) plays its segment at 2× speed. A **failed** stage
  freezes the frame, greys it out and shows the error.
- The app draws the stage name (`04 · Sperm detection`), the progress bar and the timer in HTML on top
  of the video. If `prefers-reduced-motion` is on, it shows the keyframe stills instead.
