"use client";

import { createVoiceFrame, EzoAvatar, toAvatarState, type AvatarState, type Framing, type Gaze, type VoiceFrame } from "@ezo/avatar";
import { cn } from "@ezo/ui";
import { useEffect, useMemo, useRef, useState } from "react";
import type { EzoState } from "@/lib/ezo-state";
import { useI18n } from "@/lib/i18n/context";
import { subscribeMouthShape, subscribeVoiceLevel } from "@/lib/voice/level";
import type { MouthShape } from "@/lib/voice/mouth";
import {Atlas} from "./Atlas";
import {atlasIntent} from "./atlas-model";
import {StudioSky} from "./StudioSky";
import { CouncilOverlay } from "./CouncilOverlay";
import { NeuralAgents, STAGE_AGENTS } from "./NeuralAgents";
import type { Portrait } from "./office-portrait";
import type { StageCitation } from "./articles";
import type { Mood } from "./stage";

interface EzoHumanoidProps {
  atlasQuery?: string;
  /** The mahalla, object layer and indicator a command asked for (from the conversation). */
  atlasArea?: string;
  atlasLayer?: string;
  atlasFocus?: string;
  onAtlasArea?: (area: string) => void;
  onAtlasClose?: () => void;
  state: EzoState;
  /** "bust": head and shoulders on the voice stage; "head": a compact face. */
  framing?: Framing;
  recent?: boolean;
  showAgents?: boolean;
  view?: import("./presentation").View;
  daily?: (text:string)=>void;
  councilMode?: boolean;
  reply?: string;
  sourceAnswer?: string;
  spoken?: string;
  citations?: StageCitation[];
  activeAgent?: string;
  /** The face's mood for the current reply (laughing, glad, sad, crying). */
  mood?: Mood;
  /** Size and position (e.g. "absolute inset-0" or "relative h-56 w-56"). */
  className?: string;
  /** Accessible name, e.g. the current status. */
  label?: string;
  /** The voice frame: ring, equaliser following the real level, and the state word. */
  frame?: boolean;
  /** Hamroh turns its head towards the pointer (mouse or touch) over the figure. */
  followPointer?: boolean;
  /** Receives the pointer gaze instead of the figure (an AttentionDriver with a camera). */
  onPointerGaze?: (gaze: Gaze | null, source: "pointer" | "touch") => void;
  /** The mounted figure (null when unmounted or without WebGL). */
  onAvatar?: (avatar: EzoAvatar | null) => void;
}

/**
 * Hamroh at its hokimiyat desk: the white robot with the black visor, drawn from the owner's chosen
 * picture on a 2D canvas, with live eyes and mouth, armour lights that breathe with the voice, and
 * (on the voice stage) the six agents' brains above its head, lit when that agent answers. The
 * voice controller drives it in chat and live talk.
 */
export function EzoHumanoid({ atlasQuery, atlasArea, atlasLayer, atlasFocus, onAtlasArea, onAtlasClose, recent, view, daily, state, framing = "bust", showAgents = false, councilMode = false, reply = "", spoken, sourceAnswer, citations, activeAgent, mood, className, label, frame = false, followPointer = false, onPointerGaze, onAvatar }: EzoHumanoidProps) {
  const { m, language } = useI18n();
  const agentIndex = STAGE_AGENTS.findIndex(agent => agent.id === activeAgent);
  const agentRef = useRef(agentIndex);
  const moodRef = useRef(mood);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  /** The 3D stage draws the agents' brains on this 2D layer over its WebGL canvas. */
  const brainRef = useRef<HTMLCanvasElement>(null);
  const avatarRef = useRef<EzoAvatar | null>(null);
  const stateRef = useRef(state);
  const onAvatarRef = useRef(onAvatar);
  const onPointerGazeRef = useRef(onPointerGaze);
  const labels = useMemo(() => words(m), [m]);
  const agentLabels = useRef<(HTMLDivElement | null)[]>([]);
  const [manual,setManual]=useState<string>();
  const [dismissed,dismiss]=useState<string>();
  const intent=atlasIntent(atlasQuery??"");
  const atlas=atlasQuery!==undefined&&(manual===atlasQuery||!!intent&&dismissed!==atlasQuery);
  const [previousQuery,track]=useState(atlasQuery);
  if(previousQuery!==atlasQuery){
    track(atlasQuery);
    setManual(undefined);
    dismiss(undefined);
  }
  const [rig, setRig] = useState(false);
  const [full, setFull] = useState(false);
  const [live, setLive] = useState(false);
  useEffect(() => { agentRef.current = agentIndex; }, [agentIndex]);
  useEffect(() => { moodRef.current = mood; }, [mood]);

  useEffect(() => {
    stateRef.current = state;
    avatarRef.current?.setState(toAvatarState(state));
  }, [state]);

  useEffect(() => {
    onAvatarRef.current = onAvatar;
    onPointerGazeRef.current = onPointerGaze;
  }, [onAvatar, onPointerGaze]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const abort = new AbortController();
    let surface: Portrait | undefined;
    let avatar: EzoAvatar | undefined;
    let unsubscribe: (() => void) | undefined;
    // The lips' shape from Hamroh's voice ("a" opens, "o"/"u" round, "i"/"e" spread, "s" shows teeth).
    let mouth: MouthShape | null = null;
    const unsubscribeMouth = subscribeMouthShape(shape => { mouth = shape; });
    let voiceFrame: VoiceFrame | undefined;
    const size = { width: canvas.clientWidth, height: canvas.clientHeight };
    const sizeObserver = new ResizeObserver(() => { size.width = canvas.clientWidth; size.height = canvas.clientHeight; });
    sizeObserver.observe(canvas);
    let targetX = 0, targetY = 0, lastTime = 0;
    // Mood weights ease in and out, so a laugh or tears never snap on or off.
    const moods = { laugh: 0, happy: 0, sad: 0, cry: 0 };
    const poster = canvas.previousElementSibling as HTMLElement;
    const showPoster = () => { canvas.style.opacity = "0"; poster.hidden = false; };
    showPoster();
    let lost = false;
    const loseContext = (event: Event) => { event.preventDefault(); lost = true; showPoster(); };
    const restoreContext = () => { lost = false; };
    canvas.addEventListener("webglcontextlost", loseContext);
    canvas.addEventListener("webglcontextrestored", restoreContext);

    async function mount(element: HTMLCanvasElement) {
      try {
        const { createPortrait } = await import("./office-portrait");
        if (abort.signal.aborted) return;
        // The same rule as the avatar's "auto" quality: small views and dense phone screens get the light build.
        const rect = element.getBoundingClientRect();
        const low = (rect.width > 0 && Math.max(rect.width, rect.height) < 260) || (window.devicePixelRatio ?? 1) > 2.5;
        if (councilMode) {
          const { createOfficeRig } = await import("./office-rig");
          if (abort.signal.aborted) return;
          const layer = brainRef.current;
          surface = await createOfficeRig(element, abort.signal,
            showAgents && layer ? { brains: { layer, agents: STAGE_AGENTS, low } } : undefined).catch(() => undefined);
          if (abort.signal.aborted) { surface?.dispose(); return; }
          setRig(Boolean(surface));
        }
        surface ??= await createPortrait(element, abort.signal, {
          quality: low ? "low" : "high",
          council: councilMode,
          agents: showAgents ? STAGE_AGENTS : [],
        });
      } catch {
        // The poster remains visible, and the voice control surface still mounts.
      }
      if (abort.signal.aborted) { surface?.dispose(); return; }
      avatar = new EzoAvatar(element, {
        framing,
        reducedMotion: surface ? undefined : true,
        renderPortrait: ({ face, look, yaw, pitch, time }) => {
          if (!surface || lost) return;
          // Face the speaker during conversation. The evidence target in the
          // 3D rig still takes priority while presenting.
          const index = stateRef.current === "listening" || stateRef.current === "speaking" ? -1 : agentRef.current;
          // Hamroh looks towards the brain that is answering: even ones float on the left, odd ones on
          // the right, the first pair highest over the head and the last pair beside it.
          const toX = index < 0 ? yaw * 1.7 : (index % 2 ? 1 : -1) * [.45, .8, 1][Math.min(2, Math.floor(index / 2))];
          const row = Math.floor(index / 2);
          const above = size.width <= 1.1 * size.height;
          const rows = councilMode && !surface.anchors.length ? (above ? [-1, -.8, -.6] : [-.55, 0, .42]) : [-1, -.7, -.25];
          const toY = index < 0 ? -pitch * 2.3 : rows[row];
          const ease = element.dataset.motion === "reduced" ? 1 : 1 - Math.exp(-Math.min(.12, Math.max(0, time - lastTime)) * 9);
          lastTime = time;
          targetX += (toX - targetX) * ease;
          targetY += (toY - targetY) * ease;
          const moodEase = element.dataset.motion === "reduced" ? 1 : ease * 0.45;
          for (const key of ["laugh", "happy", "sad", "cry"] as const) {
            moods[key] += ((moodRef.current === key ? 1 : 0) - moods[key]) * moodEase;
          }
          surface.draw({ x: targetX, y: targetY, eyeX: index < 0 ? face.eye.yaw : targetX,
            eyeY: index < 0 ? -face.eye.pitch : targetY, roll: -.02 * look.listen,
            jaw: face.mouth, roundness: face.mouth * (.5 + .3 * Math.sin(time * 9)),
            blink: Math.max(face.blink, face.droop), smile: Math.max(0, face.smile, moods.happy * .85),
            sad: Math.max(0, -face.smile, moods.sad * .8), anger: look.work * .12, attention: look.listen + .4 * look.work,
            laugh: moods.laugh, cry: moods.cry, time, agent: agentRef.current, flow: Math.max(look.think, look.work), mouth: mouth ?? undefined });
          // The labels follow their brains with a transform (moved by the compositor alone): moving
          // them by left/top re-lays out the page every frame while the camera glides.
          surface.anchors.forEach((anchor, i) => {
            const label = agentLabels.current[i];
            if (!label) return;
            // The brains rest while the 3D stage shows the full body or presents a panel.
            const hidden = "hidden" in anchor && anchor.hidden ? "hidden" : "";
            if (label.style.visibility !== hidden) label.style.visibility = hidden;
            if (label.style.left !== "0px") { label.style.left = "0px"; label.style.top = "0px"; }
            // Keep the whole name on screen (the outer brains sit near the edges on a phone).
            const half = label.offsetWidth / 2 + 6;
            const x = Math.min(size.width - half, Math.max(half, anchor.x * size.width));
            label.style.transform = `translate3d(${x.toFixed(1)}px, ${(anchor.y * size.height).toFixed(1)}px, 0)`;
          });
          element.style.opacity = "1";
          poster.hidden = true;
        },
      });
      element.dataset.points = String(surface?.vertices ?? 0);
      setLive(Boolean(surface));
      element.dataset.ezoAvatar = surface ? "webgl" : "poster";
      avatar.setState(toAvatarState(stateRef.current));
      avatarRef.current = avatar;
      onAvatarRef.current?.(avatar);
      unsubscribe = subscribeVoiceLevel(level => avatar?.setLevel(level));
      if (frame && frameRef.current) {
        voiceFrame = createVoiceFrame(frameRef.current, { showWord: false });
        voiceFrame.follow(avatar);
      }
    }
    void mount(canvas);
    return () => {
      abort.abort();
      canvas.removeEventListener("webglcontextlost", loseContext);
      canvas.removeEventListener("webglcontextrestored", restoreContext);
      sizeObserver.disconnect();
      unsubscribe?.(); unsubscribeMouth(); voiceFrame?.destroy(); avatar?.destroy(); surface?.dispose();
      avatarRef.current = null;
      onAvatarRef.current?.(null);
      setLive(false);
    };
  }, [framing, frame, showAgents, councilMode]);

  const onPointer = followPointer
    ? (event: React.PointerEvent<HTMLDivElement>) => {
        const rect = event.currentTarget.getBoundingClientRect();
        const x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        const y = 1 - ((event.clientY - rect.top) / rect.height) * 2;
        const gaze = { yaw: x, pitch: y * 0.6 };
        if (onPointerGazeRef.current) onPointerGazeRef.current(gaze, event.pointerType === "touch" ? "touch" : "pointer");
        else avatarRef.current?.setGaze(gaze);
      }
    : undefined;
  const onLeave = followPointer
    ? () => {
        if (onPointerGazeRef.current) onPointerGazeRef.current(null, "pointer");
        else avatarRef.current?.setGaze(null);
      }
    : undefined;

  return (
    <div className={cn("overflow-hidden ezo-night", className)} data-hamroh-stage="" onPointerMove={onPointer} onPointerLeave={onLeave}>
    <div
      className="absolute inset-0"
      data-testid="ezo-humanoid"
      data-state={state}
      data-style="neural"
      data-scene={showAgents ? "agents" : undefined}
      data-agent={showAgents ? activeAgent : undefined}
      data-mood={mood}
      role="img"
      aria-label={`Hamroh — ${label ?? labels[toAvatarState(state)]}`}
    >
      {/* One accessible image: the wrapper names Hamroh and the state; the canvas stays decorative. */}
      {/* The poster (a still of the same stage) shows until the first drawn frame, or instead of it without a canvas. */}
      <div className="absolute inset-0 bg-[#050608] bg-cover bg-no-repeat [@media(min-aspect-ratio:3/2)]:bg-contain" style={{ backgroundImage: "url(/humanoid/office-poster.webp)", backgroundPosition: showAgents ? "50% 30%" : "51% 38%" }} />
      <canvas ref={canvasRef} data-full={full}
        onPointerUp={e => { delete e.currentTarget.dataset.turn; }}
        onPointerCancel={e => { delete e.currentTarget.dataset.turn; }}
        onPointerLeave={e => { delete e.currentTarget.dataset.turn; }}
        onPointerMove={event => {
          if (!full || !event.buttons) return;
          const rect = event.currentTarget.getBoundingClientRect();
          event.currentTarget.dataset.turn = String(((event.clientX - rect.left) / rect.width - .5) * 2.4);
        }} className="absolute inset-0 h-full w-full opacity-0 transition-opacity duration-700" aria-hidden="true" />
      {showAgents && (!councilMode || live) && <NeuralAgents active={activeAgent} language={language} labels={agentLabels} live={live} />}
      {frame ? <div ref={frameRef} className="pointer-events-none absolute inset-0" data-testid="voice-frame" /> : null}
    </div>
      {/* Controls and evidence panels sit beside the image, not inside it: an image's children are presentational. */}
      {/* The 3D stage's brains: a decorative layer of its own over the picture. */}
      {councilMode && showAgents && <canvas ref={brainRef} className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true" />}
      {atlas&&<Atlas key={atlasQuery} initial={intent} query={atlasQuery} area={atlasArea} layer={atlasLayer} focus={atlasFocus} onArea={onAtlasArea} close={()=>{setManual(undefined);dismiss(atlasQuery);onAtlasClose?.()}}/>}
      {rig&&!atlas&&!daily&&atlasQuery!==undefined&&<button type="button" className="absolute left-32 top-24 z-20 rounded-xl border border-white/20 bg-slate-950/85 px-3 py-2 text-xs text-white" onClick={()=>{setFull(false);setManual(atlasQuery)}}>Atlas</button>}
      {rig&&councilMode&&!atlas&&!full&&!daily&&atlasQuery!==undefined&&<StudioSky/>}
      {rig && !atlas && !daily && <button type="button" aria-pressed={full} className="absolute left-4 top-24 z-20 rounded-xl border border-white/20 bg-slate-950/85 px-3 py-2 text-xs text-white" onClick={() => setFull(value => !value)}>
        {full ? {uz:"Kabinet",ru:"Кабинет",en:"Office"}[language] : {uz:"To‘liq tana",en:"Full body",ru:"В полный рост"}[language]}
      </button>}
      {!atlas && councilMode && activeAgent && <CouncilOverlay recent={recent} view={view} brains={showAgents && live} daily={daily} language={language} active={activeAgent} reply={reply} spoken={spoken} citations={citations} sourceAnswer={sourceAnswer} />}
    </div>
  );
}

/** Accessible names for the figure's own states, in the UI language. */
function words(m: ReturnType<typeof useI18n>["m"]): Record<AvatarState, string> {
  return {
    idle: m.presence.idle,
    listening: m.presence.listening,
    recognizing: m.presence.recognizing,
    thinking: m.presence.thinking,
    working: m.presence.working,
    speaking: m.presence.speaking,
    success: m.presence.completed,
    error: m.presence.error,
    offline: m.presence.offline,
  };
}
