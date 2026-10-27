# Trinetra — Scroll-Story Video Script

Use this to generate the 3D video for the scroll-driven storytelling website (5 pages).
When the visitor scrolls, the video scrubs forward: the app **breaks down** into its parts on pages 1–3
and **builds back up** into the finished product on pages 4–5. Scrolling up plays it in reverse.

---

## 0. How to use this with an AI video tool (read first)

AI video tools (Veo 3, Sora 2, Kling, Runway Gen-4, Luma Ray) make clips of about 5–10 seconds, so
**one long prompt will not give you a 40-second continuous shot.** Make it in 5 linked shots:

1. Generate the **6 keyframe images** (K0–K5, section 3) in an image model (Midjourney, Imagen, GPT-Image, Flux).
   Use the same style block and seed for all six so they match.
2. Generate each **shot** (section 4) in **image-to-video / first-and-last-frame mode**:
   Shot 1 = K0 → K1, Shot 2 = K1 → K2, Shot 3 = K2 → K3, Shot 4 = K3 → K4, Shot 5 = K4 → K5.
   Because each shot ends on the exact image the next one starts from, the shots join with no visible cut.
3. Paste the **GLOBAL STYLE** block (section 1) and the **NEGATIVE PROMPT** (section 2) into every request.
4. Settings for every shot: **16:9, 1920×1080, 8 seconds, 24 or 30 fps, no audio, no camera cuts.**
   If you also want a phone version, re-run the same prompts at **9:16** with the subject centred.

---

## 1. GLOBAL STYLE (paste at the top of every image and video prompt)

```
Photorealistic 3D product cinematography, Octane / Unreal Engine 5 quality, physically based rendering.
Subject: "Trinetra", an AI microscope-video analysis system, shown as a precise scientific instrument
made of clear optical glass, brushed dark titanium and thin glowing teal light lines.
Background: a seamless, perfectly flat, pure near-black void, hex #05080C, identical in every frame,
no gradient banding, no stars, no particles in the background, no floor reflections unless stated.
Lighting: one soft key light from top-left, a thin teal rim light (#14B8A6) from behind, a faint amber
accent (#F59E0B) used only for highlights. Deep, soft contact shadows to sell depth.
Microscopy content: real phase-contrast microscope look — grey-silver fluid, sperm cells with oval
heads and thin beating tails, slightly out-of-focus debris.
Camera: one single continuous move, slow and smooth, ease-in and ease-out, locked horizon,
no shake, no zoom pumping, no cuts, no transitions.
Clean, premium, minimal, medical-tech mood. Sharp focus throughout, mild depth of field only.
Leave the LEFT 40% of the frame mostly empty dark space (text will be placed there in the website).
```

## 2. NEGATIVE PROMPT (paste into every request)

```
text, letters, numbers, words, captions, logos, watermarks, UI labels, subtitles, brand names,
camera cuts, scene transitions, fades to black, flashes, strobing, lens flare bursts, film grain,
noise, flicker, colour shift between frames, background colour change, gradient background,
fast motion, motion blur smears, shaky camera, dutch angle, cartoon, low poly, plastic look,
extra objects entering the frame, human hands, faces, people, blood, gore, anatomical organs.
```

> **Why no text:** AI video garbles letters. Every heading, number and button is added later in HTML
> on top of the video, so it stays sharp, editable and searchable.

---

## 3. KEYFRAME IMAGES (generate these first)

Each line below goes after the GLOBAL STYLE block.

**K0 — Closed eye (page 1 start)**
```
A single large floating optical lens made of clear glass in a brushed titanium ring, seen almost
edge-on, closed like an eyelid, a thin teal light line along its rim. Placed on the right side of the
frame. Dark empty void everywhere else.
```

**K1 — Open eye (page 1 end / page 2 start)**
```
The same titanium-ringed lens now facing the camera directly, open like an iris, filling the right
half of the frame. Inside the glass is a live phase-contrast microscope view: grey fluid with about
thirty sperm cells. Several cells near the front visibly protrude out past the glass surface toward
the viewer, casting soft shadows on the lens rim — a 3D pop-out effect.
```

**K2 — Exploded frames (page 2 end / page 3 start)**
```
The microscope image has separated into five thin rectangular glass panes floating in a staggered
stack, tilted 25 degrees in 3D perspective, receding diagonally from front-right to back-left with
even gaps. Front pane: raw grey microscope frame. Middle panes: progressively higher-contrast versions.
Back pane: a black-and-white mask with only bright white oval heads. Thin teal edge light on every
pane. The empty titanium lens ring floats behind them, out of focus.
```

**K3 — Anamorphic detection floor (page 3 end / page 4 start)**
```
High camera looking down at 50 degrees onto one large flat glass pane lying horizontally like a floor,
showing the microscope image. Glowing teal rectangular boxes surround every sperm head, and coloured
light trails (teal, amber, violet) rise vertically out of the pane as tall thin ribbons, tracing each
cell's swimming path. Seen from this exact angle, the ribbons appear to break out past the top edge of a
thin titanium picture frame around the pane — an anamorphic street-art illusion.
```

**K4 — Data sculpture (page 4 end / page 5 start)**
```
The light trails have reformed into an elegant 3D data sculpture standing on the glass pane: three
tall glowing glass columns of different heights (teal tallest, amber middle, slate-grey shortest),
and around them a slow orbit of about eight larger translucent 3D sperm-head models, each a slightly
different oval shape. Soft reflections on the pane. Clean, gallery-like composition on the right side.
```

**K5 — Assembled product (page 5 end)**
```
All the parts have reassembled into one sleek floating glass tablet with a titanium frame, angled
15 degrees toward the viewer, on the right side of the frame. Its screen shows a clean clinical
dashboard made only of shapes: a video thumbnail with small teal boxes, three bar columns, a line
chart, and rows of blank grey text lines — no readable text. The titanium lens from K0 is now set into
the top corner of the tablet like a camera eye, glowing teal. Soft shadow below. Calm, finished, premium.
```

---

## 4. VIDEO SHOTS (one 8-second clip each)

Each prompt goes after the GLOBAL STYLE block, with the NEGATIVE PROMPT attached.

### Shot 1 — Page 1 "The Third Eye" · effect: 3D depth / pop-out
First frame **K0**, last frame **K1**.
```
The closed glass lens slowly rotates 80 degrees to face the camera while the camera dollies gently
forward. As it turns, the teal rim light travels around the ring and the glass "opens" like an iris,
revealing a live phase-contrast microscope view inside. Sperm cells swim naturally with beating tails.
In the last two seconds, three or four cells near the front swim forward out of the glass surface
toward the viewer, breaking the plane of the lens and casting real shadows on the titanium rim.
The movement is smooth, slow and continuous. End exactly on the composition of the last-frame image.
```

### Shot 2 — Page 2 "Breaking it down" · effect: 3D perspective UI
First frame **K1**, last frame **K2**.
```
The camera pushes slowly through the lens surface. The microscope image detaches from the lens and
peels apart into five thin glass panes that fan out in 3D space, tilting 25 degrees and sliding
diagonally into a staggered stack with equal gaps, like an exploded engineering diagram. As each pane
separates it becomes cleaner: the back panes increase in contrast until the last pane is a pure
black-and-white mask showing only bright oval sperm heads. The empty lens ring drifts back and out
of focus. Smooth, mechanical, precise movement; nothing spins chaotically.
```

### Shot 3 — Page 3 "Detect and track" · effect: anamorphic illusion
First frame **K2**, last frame **K3**.
```
The stack of panes collapses forward and merges into one large glass pane that lowers and lies flat
like a floor, framed by a thin titanium border. The camera cranes up to a 50-degree top-down angle.
Glowing teal rectangles snap around each sperm head one by one. Then coloured light ribbons grow
upward out of the pane, each one tracing a cell's swimming path over time, rising like tall thin
sculptures. From the final camera angle the ribbons appear to rise beyond the top edge of the titanium
frame, as if escaping the image — a forced-perspective anamorphic illusion. Slow, deliberate crane move.
```

### Shot 4 — Page 4 "Measure what matters" · effect: immersive 3D
First frame **K3**, last frame **K4**.
```
The camera lowers and begins a slow 60-degree orbit around the pane. The light ribbons unwind and flow
together like liquid light, pouring into three glass columns that fill up to different heights:
teal tallest, amber middle, slate-grey shortest. At the same time, eight sperm heads lift off the pane,
enlarge into detailed translucent 3D models, and settle into a slow circular orbit around the columns,
each model a slightly different oval shape. The environment feels immersive and spacious; soft
reflections on the glass floor. Smooth orbit, no sudden moves.
```

### Shot 5 — Page 5 "Built back up" · effect: assembly / all effects combined
First frame **K4**, last frame **K5**.
```
Everything reassembles. The glass columns shrink and fly into place as a bar chart, the orbiting
sperm-head models shrink into small icons, the glass pane folds into a rectangular screen, and a
brushed titanium frame closes around all of it, forming one sleek floating glass tablet. The titanium
lens from the beginning flies in and clicks into the top corner of the tablet like a camera eye, its
teal rim light pulsing once. The camera settles on a calm, slightly angled hero view of the finished
tablet. Satisfying, precise, mechanical assembly; every part travels on a smooth arc.
End exactly on the composition of the last-frame image.
```

---

## 5. After the video is generated

Install ffmpeg once: `winget install Gyan.FFmpeg` (then open a new terminal).

**Join the 5 shots into one file** — create `shots.txt` next to the clips:
```
file 'shot1.mp4'
file 'shot2.mp4'
file 'shot3.mp4'
file 'shot4.mp4'
file 'shot5.mp4'
```
```powershell
ffmpeg -f concat -safe 0 -i shots.txt -c:v libx264 -crf 18 -pix_fmt yuv420p -an trinetra_story.mp4
```

**Extract frames for scroll-scrubbing** (24 fps × 40 s ≈ 960 frames; WebP keeps it light):
```powershell
mkdir frames_desktop, frames_mobile
ffmpeg -i trinetra_story.mp4 -vf "fps=24,scale=1600:-2" -c:v libwebp -quality 72 frames_desktop/f_%04d.webp
ffmpeg -i trinetra_story.mp4 -vf "fps=12,scale=900:-2"  -c:v libwebp -quality 65 frames_mobile/f_%04d.webp
```
Check the first frame and the last frame of each shot side by side: if a seam jumps, regenerate that shot
or crossfade 4–6 frames at the join.

---

## 6. Website map (what the code will put on top of the frames)

The video plays inside a fixed full-screen `<canvas>`; scroll position chooses the frame. HTML text and
cards float on the **left 40%** that the video keeps empty. Copy uses only the project's measured,
honest claims.

| Page | Frames | Video shows | HTML overlay | Web effect added in code |
|---|---|---|---|---|
| 1 · The Third Eye | Shot 1 | Lens opens, cells pop out | **Trinetra** — automated semen analysis from microscope video. "Research prototype, not clinically validated." Scroll cue. | Headline letters on separate depth layers with parallax (pop-out); cursor tilts the hero slightly. |
| 2 · Breaking it down | Shot 2 | Frames fan out into layers | Video in → frames sampled → preprocessing (white top-hat, threshold). 3 small cards, one per layer. | Cards in CSS `perspective` space that tilt with scroll and mouse (3D perspective UI). |
| 3 · Detect & track | Shot 3 | Boxes + rising trails | Detection + greedy nearest-centroid tracking. Live stat: held-out **F1 0.712**, precision 0.679, recall 0.749 on VISEM-Tracking video 11. | A stat card whose number and shadow extend past its own border at the right scroll angle (anamorphic). |
| 4 · Measure | Shot 4 | Columns + 3D heads | Motility (progressive / non-progressive / immotile, VCL, VSL in px/s) and morphology (area, aspect ratio, circularity, solidity). | Counters animate, layered parallax, background depth fog (immersive). |
| 5 · Built back up | Shot 5 | Tablet assembles | 11-stage pipeline → 14-section report (PDF / JSON / CSV) with LLM interpretation. Buttons: **Try the app** (Streamlit) · **API docs** (FastAPI). | Tablet frame stays pinned; CTA buttons lift on hover with real shadows. |

Libraries for the build: **GSAP 3 + ScrollTrigger** (scroll → frame index and pinning) and **Lenis** (smooth
scrolling). Respect `prefers-reduced-motion` by showing one still per page instead of scrubbing.
