"use client";

import { createVoiceFrame, EzoAvatar, toAvatarState, type AvatarState, type Framing, type Gaze, type VoiceFrame } from "@ezo/avatar";
import { cn } from "@ezo/ui";
import { useEffect, useMemo, useRef } from "react";
import type { EzoState } from "@/lib/ezo-state";
import { useI18n } from "@/lib/i18n/context";
import { subscribeVoiceLevel } from "@/lib/voice/level";
import { NeuralAgents, STAGE_AGENTS } from "./NeuralAgents";
import type { createPortrait } from "./neural-portrait";
import type { Mood } from "./stage";

interface EzoHumanoidProps {
  state: EzoState;
  /** "bust": head and shoulders on the voice stage; "head": a compact face. */
  framing?: Framing;
  showAgents?: boolean;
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

/** The voice controller drives the same approved portrait in chat and live talk. */
export function EzoHumanoid({ state, framing = "bust", showAgents = false, activeAgent, mood, className, label, frame = false, followPointer = false, onPointerGaze, onAvatar }: EzoHumanoidProps) {
  const { m, language } = useI18n();
  const agentIndex = STAGE_AGENTS.findIndex(agent => agent.id === activeAgent);
  const agentRef = useRef(agentIndex);
  const moodRef = useRef(mood);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const avatarRef = useRef<EzoAvatar | null>(null);
  const stateRef = useRef(state);
  const onAvatarRef = useRef(onAvatar);
  const onPointerGazeRef = useRef(onPointerGaze);
  const labels = useMemo(() => words(m), [m]);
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
    let surface: Awaited<ReturnType<typeof createPortrait>> | undefined;
    let avatar: EzoAvatar | undefined;
    let unsubscribe: (() => void) | undefined;
    let voiceFrame: VoiceFrame | undefined;
    let targetX = 0, targetY = 0, lastTime = 0;
    // Mood weights ease in and out, so a laugh or tears never snap on or off.
    const moods = { laugh: 0, happy: 0, sad: 0, cry: 0 };
    const poster = canvas.previousElementSibling as HTMLElement;
    const showPoster = () => { canvas.style.opacity = "0"; poster.hidden = false; };
    showPoster();
    canvas.addEventListener("webglcontextlost", showPoster);

    async function mount(element: HTMLCanvasElement) {
      try {
        const { createPortrait } = await import("./neural-portrait");
        if (abort.signal.aborted) return;
        surface = await createPortrait(element, abort.signal);
      } catch {
        // The poster remains visible, and the voice control surface still mounts.
      }
      if (abort.signal.aborted) { surface?.dispose(); return; }
      avatar = new EzoAvatar(element, {
        framing,
        reducedMotion: surface ? undefined : true,
        renderPortrait: ({ face, look, yaw, pitch, time }) => {
          if (!surface) return;
          const index = agentRef.current;
          const toX = index < 0 ? yaw * 1.7 : (index % 2 ? .76 : -.76);
          const toY = index < 0 ? -pitch * 2.3 : (Math.floor(index / 2) - 1) * .38;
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
            laugh: moods.laugh, cry: moods.cry, time });
          element.style.opacity = "1";
          poster.hidden = true;
        },
      });
      element.dataset.points = String(surface?.vertices ?? 0);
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
      canvas.removeEventListener("webglcontextlost", showPoster);
      unsubscribe?.(); voiceFrame?.destroy(); avatar?.destroy(); surface?.dispose();
      avatarRef.current = null;
      onAvatarRef.current?.(null);
    };
  }, [framing, frame]);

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
    <div
      className={cn("overflow-hidden ezo-night", className)}
      data-testid="ezo-humanoid"
      data-state={state}
      data-style="neural"
      data-scene={showAgents ? "agents" : undefined}
      data-agent={showAgents ? activeAgent : undefined}
      data-mood={mood}
      role="img"
      aria-label={`Hamroh — ${label ?? labels[toAvatarState(state)]}`}
      onPointerMove={onPointer}
      onPointerLeave={onLeave}
    >
      {/* One accessible image: the wrapper names Hamroh and the state; the canvas stays decorative. */}
      <div className={cn("absolute inset-x-0 top-0 flex justify-center", showAgents ? "h-[78%] items-center" : "h-full items-center")}>
        {/* The shoulders fade out instead of ending on the canvas's straight bottom edge. */}
        <div className="relative aspect-square max-h-full max-w-full [mask-image:linear-gradient(to_bottom,black_80%,transparent)]" style={{ height: "100%", maxWidth: showAgents ? "63%" : "100%" }}>
          <div className="absolute inset-0 bg-contain bg-center bg-no-repeat" style={{ backgroundImage: "url(/humanoid/neural.webp)" }} />
          <canvas ref={canvasRef} className="absolute inset-0 h-full w-full object-contain opacity-0" aria-hidden="true" />
        </div>
      </div>
      {showAgents && <NeuralAgents active={activeAgent} language={language} />}
      {frame ? <div ref={frameRef} className="pointer-events-none absolute inset-0" data-testid="voice-frame" /> : null}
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
