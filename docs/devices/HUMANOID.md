# EZO's humanoid face and trilingual voice

## Hamroh at its desk (2026-12-10, owner request)

The owner sent four pictures of the look they want: a friendly white robot with a black glossy
visor, glowing blue ^^ eyes and a faint smile, blue ear lights, white armour with blue light
strips and the hokimiyat building glowing on its chest, sitting in a black leather chair at a
dark desk, with the Uzbek flag and a dark wall with gold strips behind it. "Exactly this look, background, clothes, eyes and colours." This replaces the ceramic bust
below.

Drawn by `apps/web/components/robot/office-portrait.ts` on a 2D canvas (same `createPortrait`
interface as before, so `EzoHumanoid` and the voice controller did not change).

**The picture** is the owner's front picture, split in two:
- `public/humanoid/office.webp`: the room and the body, without the head. The gold emblem on the
  wall is painted out too (the owner: the same emblem is already on the chest). The wall
  continues upward so the brains have room.
- `public/humanoid/office-head.webp`: the head as its own cut-out, with the eyes and smile
  painted out of the visor.

The picture itself never warps. The head moves on the neck: it sways at rest, turns and lifts
towards the pointer or the brain that answers, tilts as it listens, nods a little with its
words, shakes when it laughs and droops when it cries (a few pixels and at most about 5°). A very
slow camera drift moves the whole room. Where the screen is taller than the picture (a
phone held upright), the wall continues above it and the desk below it.

**Drawn live on top**
- The eyes: glowing arcs placed and sized from the picture (measured on it), with blinks, the
  gaze sliding within the visor (towards the pointer, or the brain that answers), a taller bounce
  when laughing, drooping lines when sad, and glowing tears when crying.
- The mouth: the picture's faint smile at rest; while Hamroh speaks it opens and glows with the
  measured lip shapes from `apps/web/lib/voice/mouth.ts` (the loudness without them).
- The armour's blue lights (`office-glow.webp` for the body, `office-head-glow.webp` for the
  head, only the blue lights of the robot) breathe at rest, brighten with the voice and pulse while Hamroh thinks or works.
- A few slow dust motes in the light.

**The six agents' brains** float over the head as glass brains (the drawing of
`public/humanoid/brain.svg`) in each agent's colour, with sparks inside and a thin stream into
the forehead light. When an agent answers its brain brightens, grows a little, sparks with a
sweeping wave and sends pulses of light down its stream, and Hamroh looks towards it. They form
an arc over the head. On narrow screens they stay below the stage's
header, and every name stays on screen.

**Poster**: `public/humanoid/office-poster.webp` (the same picture with the face drawn in) shows
until the first frame.

**Checked** in Chromium at 390×844, 820×1180, 1280×720, 1440×900 and 1920×1080 (screenshots of
the real voice stage in the end-to-end setup, offline mode). These are renders, not photos of a
device.

**Wide screens (2026-12-10, owner feedback).** On a desktop the stage used to fill the width, which
cropped the scene to a close-up: no desk, no laptop, no emblem on the chest. Landscape layouts now fit
the whole scene down to the desk's front edge, and the room continues to the sides from
`office-left.webp` / `office-right.webp` (640 px each: the slatted wall, cabinet and desk continued,
the cut-off laptop finished, fading into shadow). They load only when a layout leaves room beside the
picture; phones are unchanged. The brains are a little larger on wide screens.

## Hamroh: the ceramic humanoid (2026-12-08, replaced 2026-12-10)

The owner wants a **serious** robot for the hokimiyat, not a toy. They chose the look of a
white ceramic humanoid: a calm human face, a mechanical neck, a broad ceramic chest with dark
mesh panels, and shoulder caps over the arms. This replaces the armoured knight bust drawn
earlier the same day, and a blue-and-red film-robot copy in a draft (PR #165) that was not
merged.

Was drawn by `armored-bust.js` (removed with its face rig and posters on 2026-12-10).

**Head**
- The ARKit face rig (`public/humanoid/face-rig.glb`, the rig approved in #156) as a white
  ceramic mask.
- A panel seam over the cranium, dark rear shell and ear pods, and cyan temple lights.
- Ring-lit eyes that follow the gaze. The face's own blendshapes carry the moods (glad, sad,
  laughing, crying, anger) and the voice.

**Lips**: the measured lip shapes from `apps/web/lib/voice/mouth.ts` drive the jaw, funnel,
pucker, close and stretch shapes. Without a measured voice the jaw follows the loudness. The
close shape is capped at the jaw's opening: alone it pushed the lower lip up over the upper one
on every m, b and p (owner report, same day).

**Body** (redrawn the same day after the owner's second reference: a broad, square chest, not
a rounded shell)
- One ceramic torso lofted through a profile: square through the chest, round at the neck.
  Its features are pressed into the surface and painted by the same masks, so the shell stays
  one smooth mesh.
- A deep dark collar well around the neck. The neck rises from it: a dark column, a glowing
  cyan core behind three alloy bars, a piston and a cable either side, and a bracket at its
  base.
- Two round sensors beside the well, amber slots toward the shoulders, a sternum seam and a
  few fasteners.
- Two recesses low on the chest, filled with a dark hexagonal mesh (drawn in the shader), each
  with a cyan light and an amber lamp.
- Dark flanks under the plate, and arms that stand apart from the chest across that gap: a
  ceramic shoulder module with a bolt, a joint with a cyan ring, then the upper arm.

**Light**: the ceramic is lit softly. Bloom catches only the lights, which are drawn brighter
than 1 while bloom is on; the white shell never blooms. Bloom and resolution are still earned
from the frame rate (`data-glow`, `data-scale`).

**Budgets**

| Build | Points | Budget |
|---|---|---|
| High quality, bust alone | 31,414 | 50,000 |
| High quality, with six agents | 40,822 | 50,000 |
| Phone (low quality) with agents | 16,454 | 20,000 |

On phones the torso is lofted with fewer rings and the rounded boxes are built lighter. The hexagonal
mesh is only computed inside the recesses. A software renderer (no GPU, or a blocklisted one, as on
many older office PCs: SwiftShader, llvmpipe) starts at half resolution instead of spending its
first seconds at full size. The first pacing round comes after 6 measured frames and only ever
lowers the resolution; raising it waits for the later 20-frame rounds.

**Posters** were `hamroh.webp` and `hamroh-solo.webp` (removed).

## Earlier designs


EZO now appears as a glowing particle humanoid: a head and shoulders drawn from contour
lines, with a warm "voice light" in the face and mountains of light behind it. The same
face is used on the web voice stage, on the Windows pill and on the Android voice screen.
It listens, thinks and speaks in **Uzbek, English and Russian**.

| Web voice stage | Android voice screen | Windows pill (idle, listening) |
|---|---|---|
| ![web](img/humanoid-web.jpg) | ![android](img/humanoid-android.jpg) | ![pill](img/humanoid-pill.jpg) |

These are real renders made by the code in this repository, using Chromium's WebGL
(SwiftShader) and a synthetic microphone tone.
- The web image is the production build in the end-to-end test setup.
- The Android image is the built web layer of the APK, opened in a phone-sized browser.
- The Windows image is the desktop pill's own HTML.

**They are not photos of a physical phone or PC.**

## Bust reshape (2026-10-28, owner request)

The owner asked for a less childish, more lifelike bust, sending a phone screenshot of a
reference holographic humanoid. EZO's figure is still our own procedural code; nothing was
copied from the reference. What changed:
- a strong neck that flows into sloping trapezius lines and broad shoulders (the old thin
  neck on flat rings looked like a chess pawn);
- neck, shoulder and chest contours follow the outline instead of concentric arcs;
- face contours bend over brow, nose and lips; the warm light is wider and a little lower;
- contour lines are brighter across the front, not only at the rim; mountains brighter, a
  few more warm sparks, fewer dust points to stay inside the point budgets;
- a cheap bloom: a share of the points is drawn a second time as wide, faint sprites
  (never in economy mode; earned at runtime: it switches on only after 30 frames above
  ~50 fps and off for the session if frames then fall below ~40 fps, so software rendering
  such as CI's SwiftShader never pays for it; `data-glow` on the canvas says which. The
  renders below were taken with the glow pass forced on, as a GPU shows it); stronger veins and face light; a denser crown spray; a cluster
  of sparks on the sternum where the veins meet.

- filaments (2026-11-18): neighbouring points of each contour, vein and near mountain ridge
  are also joined by 1 px line segments (one extra indexed draw, no extra points), so the
  head and body read as continuous scan lines like the owner's reference instead of dotted
  rows; a brighter near range sits beside the shoulders; distant ranges stay as dust.

| Desktop 1280×800 | Phone (iPhone 13 profile) |
|---|---|
| ![desktop](img/humanoid-bust-desktop.png) | ![phone](img/humanoid-bust-phone.png) |

Renders from the Playwright e2e setup (Chromium SwiftShader, no voice provider, so the
status reads "Oflayn rejim"). Not photos of a device.

## How the face works (`packages/avatar`)

The package is framework-free TypeScript using WebGL 1, with no dependencies, so it runs
in Next.js, Electron and the Android WebView.

**Figure** (`figure.ts`)
- Built once: 46,058 points at high quality and 19,654 at low quality on the voice stage
  (holographic style; the Performance table below is from the earlier 49,034 / 18,630 figure), made of:
  - head contour rings shaped by a head profile (crown, temples, cheekbones, jaw, chin) and
    a light face relief that the lines bend over;
  - one family of contour lines for the neck, trapezius, shoulders and chest that follows the
    outline (level under the jaw, sloping over the shoulders, dipping towards the sternum);
  - a bright silhouette edge and a particle halo;
  - warm veins in the neck, soft glow sprites in the face;
  - ridge lines of mountains.
- A filled silhouette writes depth only, so the mountains do not shine through the body.

**Face** (`face.ts`, `figure.ts` addFeatures; Section B, 2026-10-27)
- Explicit features drawn in front of the contour surface: two almond eyes (outline, iris
  ring and fill, pupil) whose irises follow the gaze — the eyes lead the head and go a
  little further; upper lids that blink every 2–6 s (more often when attentive), fully
  close in 0.07 s and reopen in 0.13 s, and droop half shut when offline; brows that rise
  with attention and lower (inner ends most) in thought and work; lips whose lower line
  and the jaw of the contour rings below open with the **measured** voice level (the
  microphone level never opens EZO's mouth; only its own speech does), with the corners
  lifting on success and dropping on error.
- A soft key light from the upper left shades the head and neck by their normals.
- Without a live level (the browser's own voice), the speech rhythm is animation only and
  is drawn fainter; nothing presents it as a measurement.
- `face.ts` is pure (blink curve, eye target, brow/mouth/smile/droop amounts) and tested
  without a GPU; the 2D still fallback draws the features too.

| Nine states, bust framing | Nine states, head framing (pill) |
|---|---|
| ![states](img/humanoid-states-bust.jpg) | ![head](img/humanoid-states-head.jpg) |

Row by row: idle, listening, recognizing / thinking, working, speaking / success, error,
offline. Real renders of `packages/avatar/demo` in Chromium (SwiftShader), with a gaze of
(0.6, 0.2) in the head sheet so the eyes and head turn.

**Motion** (`shaders.ts`)
- All animation runs on the GPU.
- The face lines ripple with the voice level, and the halo drifts. While EZO listens the
  halo is drawn in; while it thinks a scan wave runs down the figure.
- Pulses travel up the veins. An error tints the figure red.

**States** (`states.ts`)
- Nine looks: `idle`, `listening` (halo drawn in, head leans towards you), `recognizing`
  (the recording is over and the server is turning it into words), `thinking` (slow scan),
  `working` (a tool or device is doing real work: fast two-way scan, gold chest light,
  quick pulses up the veins), `speaking` (face ripples with the voice), `success` (a gold
  ring leaves the chest; returns to idle by itself after 1.6 s), `error` (red), `offline`
  (grey, dim, still).
- Every app state maps onto one of these; server-reported tool stages (searching,
  reading, coding, creating) show the working look, not the thinking look.
- The look eases smoothly from one state to the next.

**Gaze** (`avatar.ts`)
- `setGaze({yaw, pitch})` turns the head (±0.35 rad) towards a normalised point: the
  pointer or a touch over the figure. A gaze older than 1.5 s drifts back to the idle sway.

**No camera (2026-10-28, owner decision)**
- Face and hand tracking were removed from the code: the `packages/face-tracking` engine
  (MediaPipe in a worker), the vision assets, the camera controls on every stage, the
  Android `CAMERA` permission for tracking, the `wasm-unsafe-eval`/`worker-src` CSP and the
  camera specs. Reason: it made the figure lag on the owner's hardware. The Android photo
  button (`@capacitor/camera`, "explain this photo") is a different feature and stays.
- The clap stays: `@ezo/perception-client` holds the microphone-only clap detector
  (`ClapMicrophone` → `ClapDetector`, an AudioWorklet; nothing recorded or uploaded) and the
  spoken acknowledgement (`AcknowledgementSpeaker`, real `/api/voice/speak`, cached per voice
  and language). Separate consent, off by default, its own Stop; a hidden view stops it.
- CSP: `script-src … blob:` only for the clap AudioWorklet module the page makes itself;
  the web stage can use the camera for opt-in local face tracking and WebAssembly for detection; the Windows pill grants the microphone only.
- CI runs the clap with a fake microphone file of clap-like bursts
  (`tests/e2e/specs/clap.spec.ts`, project `clap`): a SIMULATION, never a real room.
- Economy: `power: "low"` caps drawing at 30 fps (auto on devices reporting ≤4 GB,
  data-saver or ≤2 cores; a setting on Windows and Android); `setActive(false)` stops the
  loop in hidden hosts.

| Windows stage (expanded pill) | Android voice stage | Android welcome |
|---|---|---|
| ![windows](img/windows-stage.jpg) | ![android](img/android-stage.jpg) | ![welcome](img/android-welcome.jpg) |


Real renders of the built renderers (Electron pill HTML in Chromium with a fake bridge;
the APK's web layer in a Pixel-7-sized Chromium). Not photos of a PC or a phone.

**Voice frame** (`frame.ts`)
- A thin ring, an equaliser and a state word around the figure, framework-free SVG. The
  equaliser follows the level the figure is actually drawing (a real measurement where one
  exists; drawn fainter when it is the animated speech rhythm). Pattern adapted from the
  MIT-licensed APEX-UI orb; see `packages/avatar/NOTICE.md`.

**Accessibility**
- With `describe`, the canvas gets `role="img"` and an `aria-label` in the app's language
  that changes with the state; the desktop pill and the Android app pass their own words.
  The web app names its wrapper instead ("EZO — <state word>") and keeps the canvas
  decorative, so a screen reader meets one image, not two.
- `tests/e2e/specs/accessibility.spec.ts` runs axe-core (WCAG 2.x A/AA) over the home
  screen, the voice stage, the pill renderer and the Android app's welcome/settings screens;
  serious or critical violations fail CI. The voice stage is keyboard-operable (talk control
  and mode tabs reachable by Tab/Enter).

**Voice level** (`level.ts`)
- The microphone level drives the face while EZO listens, and EZO's own voice drives it
  while it speaks.
- EZO's voice is measured through `captureStream()`, so playback is never rerouted.
- Where the voice cannot be measured (the browser's own speech, or Safari media
  elements), a speech-like rhythm is animated instead. This is animation only.

**Robustness**
- `prefers-reduced-motion` shows still frames only.
- Drawing pauses while the page is hidden.
- After a lost WebGL context, drawing restarts when the context is restored.
- A still 2D drawing is used where WebGL is unavailable. The web app instead falls back to
  the previous `EzoPresence` orb.

**Origin.** The design follows the owner's reference video (a particle humanoid with a warm
face over particle mountains). The public APEX-UI repository **does not contain** that
humanoid: its README says the humanoid lives in a separate, private repository. This
package is therefore EZO's own procedural implementation. No APEX-UI code, shaders or
assets were copied, and the "Apex" name and branding are not used.

## Performance (measured)

`tests/e2e/specs/avatar-performance.spec.ts` measures the real voice stage in the production
web build. It writes `tests/e2e/reports/avatar-performance.json` and, in CI, a
`Avatar performance` notice. Local session VM and GitHub runner, 2026-10-24:

| Profile | Quality | Points | Figure build | Canvas (CSS → backing) | Frame interval p50/p95 | Avatar draw + `finish()` p50/p95 |
|---|---|---|---|---|---|---|
| Desktop 1280×800 @1x | high | 49,034 | 73–82 ms | 1016×690 → 1016×690 | 66.6 / 116.7 ms (≈16 fps) | 5.7 / 17.7 ms |
| Pixel 7 412×839 @2.625x | low | 18,630 | 33–41 ms | 412×709 → 824×1418 (capped at 2x) | 33.4 / 66.7 ms (≈25 fps) | 7.3 / 15.6 ms |
| Desktop @1x, GitHub `ubuntu-latest` (PR #50 CI) | high | 49,034 | 50 ms | 1016×690 → 1016×690 | 33.3 / 50 ms (≈33 fps) | 7.7 / 16 ms |
| Pixel 7 @2.625x, GitHub `ubuntu-latest` (PR #50 CI) | low | 18,630 | 20 ms | 412×709 → 824×1418 | 16.8 / 50 ms (≈38 fps) | 7.5 / 16.3 ms |

How to read this:
- The numbers come from Chromium's **SwiftShader software renderer on a shared VM**, with no GPU. They are a worst case for machines without graphics acceleration, not phone or PC GPU results.
- The avatar's own draw is a few milliseconds even there. Most of the frame interval is the software compositor drawing the page.
- On a real GPU, 49k points is a light load. A real-device measurement (owner PC and phone) is still pending.

Memory and load (same spec, 2026-10-26): the whole page's JS heap after 4 s of animation is
12.1 MB (desktop) / 10.7 MB (Pixel 7 profile); the figure is built in 30–80 ms and the first
frame follows DOMContentLoaded by well under a second. The spec fails above a 200 MB heap, so
the avatar stays within a sub-16 GB laptop's budget.

The test asserts only hardware-independent budgets:
- at most 50,000 points at high quality and 20,000 at low;
- low quality on dense phone screens;
- the backing store capped at 2× the CSS size;
- a running draw loop.

It records frame times but does not assert them.

## Three languages, no setup

| Step | What happens |
|---|---|
| Listen | **Auto** (the default) sends no language to the recogniser. You can also pin UZ, EN or RU. |
| Recognise | `/api/voice/transcribe` always returns `language`, which is `uz`, `en` or `ru`. If the provider names one of them (for example ElevenLabs `rus`), that is used. Otherwise, including near misses such as Whisper's "turkish" for Uzbek speech, the words decide. Uzbek heard in Cyrillic is shown in Latin script. |
| Answer | The voice turn carries `language_hint`. EZO answers in the language of the words. The hint decides only when the words are ambiguous, such as "Ok" or "2026". |
| Speak | The reply is read in the reply's language. OpenAI `gpt-4o-*-tts` also gets per-language delivery instructions, so Uzbek does not sound Turkish or Russian. Uzbek transcription gets a short Latin spelling prompt. |
| Desktop actions | The local replies ("Kalkulyator ochildi.", "Калькулятор открыт.", "Calculator is open.") exist in all three languages. |

**Detection** (`apps/api/src/ezo_api/core/language.py`)
- Short spoken turns are covered by word lists and script features:
  - Uzbek-only Cyrillic letters (ў қ ғ ҳ);
  - Russian-only letters (ы щ ь);
  - Uzbek q/x;
  - English w/th/c.
- It is tested on short real-world phrases, for example "Xo'p", "Мен уйдаман", "Кто ты?"
  and "Sure, go ahead".

## What is verified, and what is not

**Verified here**
- Unit tests:
  - avatar: 14;
  - API trilingual: 43 tests, plus a chat integration test for the hint;
  - desktop replies and language: 49;
  - mobile client: 9;
  - web: 84.
- End-to-end:
  - the humanoid renders with WebGL on the home screen and the voice stage;
  - a mocked server recogniser hears "Привет, как дела?", and the reply is spoken with
    `language: "ru"`;
  - Uzbek voice turns send `language_hint: "uz"`.
- The full API suite passes.

**Not verified**
- Real speech recognition and voices for all three languages on real hardware. This needs
  the owner's provider keys and a microphone.
- How natural the provider voices sound in Uzbek, which depends on the provider (OpenAI,
  ElevenLabs or VoiceStudio).
- Frame rate on a physical Android phone.
