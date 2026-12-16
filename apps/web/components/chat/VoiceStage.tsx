"use client";

import type { LanguageCode, SourceCitation } from "@ezo/shared";
import { cn } from "@ezo/ui";
import { Languages, Mic, Radio, Square, X, Settings2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LocalMeeting } from "../robot/LocalMeeting";
import { councilText } from "../robot/council-text";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import { hasVoiceFor, speechRecognitionSupported, toSpeakableText, watchSpeech } from "@/lib/speech";
import { useApiData } from "@/lib/use-api-data";
import {
  listenWithBrowser,
  listenWithServer,
  pickListener,
  SERVER_FAILED,
  serverRecordingSupported,
  speakReply,
  spokenText as voiceSpokenText,
  stopVoice,
  storedVoiceVolume,
  unlockVoiceOutput,
} from "@/lib/voice/engine";
import { acknowledgementLanguage } from "@/lib/perception";
import { otherSide, parseInterpreterCommand, speakerSide, type LanguagePair } from "@/lib/voice/interpreter";
import { voicePresence, type VoicePhase } from "@/lib/ezo-state";
import { createStoredValue } from "@/lib/stored-value";
import type { EzoAvatar } from "@ezo/avatar";
import { FaceTracking } from "../robot/FaceTracking";
import { EzoHumanoid } from "../robot/EzoHumanoid";
import { meetingRoster } from "@/lib/voice/meeting-roster";
import { atlasResponse } from "../robot/atlas-model";
import { atlasCommand as parseAtlas, nextHistory, resolveArea, type HamrohPresentation } from "@/lib/intent/command";
import { presentationFor, resolveStage, type View } from "../robot/presentation";
import { moodOf, stageAgentFor, type StageAgent } from "../robot/stage";
import { ClapRow, useClap } from "./ClapControls";
import { CALLED_REPLY, type HandsFreeTrigger } from "@/lib/voice/handsfree";
import { useHandsFree } from "@/lib/voice/use-hands-free";
import { liveVoiceSupported, startLiveConversation, type LiveFailure, type LiveHandle, type LivePhase } from "@/lib/voice/live";
import { loadElevenLabs } from "@/lib/voice/live-elevenlabs";
import { bargeInAllowed, keywordWatchAllowed, watchForBargeIn } from "@/lib/voice/barge-in";
import { interruptOf } from "@/lib/voice/interrupt";
import { publishMouthShape, publishVoiceLevel } from "@/lib/voice/level";
import { currentSubtitle, subtitleAt } from "@/lib/voice/subtitle";
import type { useChatSession } from "./useChatSession";
import { VoiceMemoryControls } from "./VoiceMemoryControls";
import { EzoLogo } from "../brand/EzoLogo";

type Session = ReturnType<typeof useChatSession>;


type VoiceLanguage = "auto" | LanguageCode;
const LANGUAGES: VoiceLanguage[] = ["auto", "uz", "en", "ru"];
const storedVoiceLanguage = createStoredValue<VoiceLanguage | "">(
  "ezo-voice-language",
  "",
  (value): value is VoiceLanguage | "" => value === "" || value === "auto" || value === "uz" || value === "en" || value === "ru",
);
/** Hamroh greets aloud when the voice stage opens (once per page load); the owner can turn it off. */
const autoBrief = createStoredValue<"on" | "off">("hamroh-auto-brief", "off", (value): value is "on" | "off" => value === "on" || value === "off");
// Off by default: the face keeps its mood unless the owner asks for the reserved, neutral face.
/** Busy room (lib/voice/room.ts): Hamroh answers only words meant for it and keeps the owner's orders. */
const noisyRoom = createStoredValue<"on" | "off">("hamroh-noisy-room", "on", (value): value is "on" | "off" => value === "on" || value === "off");
const ROOM_TEXT = {
  uz: { label: "Shovqinli xona: faqat menga javob ber", hint: "Atrofdagilarning gapiga javob bermaydi. Bir muddat jim qolgandan keyin «Hamroh» deb murojaat qiling.", ignored: "Menga aytdingizmi? «Hamroh» deb murojaat qiling." },
  en: { label: "Busy room: answer only me", hint: "Does not answer people around you. After a pause, start with “Hamroh”.", ignored: "Was that for me? Start with “Hamroh”." },
  ru: { label: "Шумное помещение: отвечать только мне", hint: "Не отвечает окружающим. После паузы обращайтесь «Хамрох».", ignored: "Это мне? Обратитесь «Хамрох»." },
} as const;
const professionalMode = createStoredValue<"on" | "off">("hamroh-professional", "off", (value): value is "on" | "off" => value === "on" || value === "off");
const storedGreeting = createStoredValue<"on" | "off">("ezo-voice-greeting", "on", (value): value is "on" | "off" => value === "on" || value === "off");
let greetedThisPage = false;
/** Live speech-to-speech (talk over Hamroh like with a person) when the API offers it. */
const storedLive = createStoredValue<"on" | "off">("ezo-voice-live", "on", (value): value is "on" | "off" => value === "on" || value === "off");
/** Live failures after which the turn-by-turn voice takes over for this stage. */
const FALL_BACK: ReadonlySet<LiveFailure> = new Set(["unsupported", "quota", "not-configured", "connect-failed"]);
const LIVE_PHASE: Record<LivePhase, VoicePhase> = { connecting: "thinking", listening: "listening", thinking: "thinking", speaking: "speaking" };

/**
 * Hands-free conversation with Hamroh: tap the robot, speak, hear the answer.
 * After Hamroh finishes speaking it listens again, like talking to a person.
 */
// Keep official evidence readable after speech ends, until unpinned or the next turn.
function isOfficialAct(source: SourceCitation) {
  return /^https:\/\/(?:www\.)?lex\.uz\/(?:[a-z]{2}\/)?docs\/-?\d+\/?(?:[?#]|$)/i.test(source.url ?? "");
}

export function VoiceStage({
  session,
  onExit,
  offline = false,
  called = null,
  onCallHandled,
}: {
  session: Session;
  onExit: () => void;
  offline?: boolean;
  /** The stage was opened by a clap, a snap or "Hamroh" on the chat page. */
  called?: HandsFreeTrigger | null;
  onCallHandled?: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  const { m, f, language: uiLanguage } = useI18n();
  const storedLanguage = storedVoiceLanguage.useValue();
  const volume = storedVoiceVolume.useValue();
  // "auto": Hamroh hears uz, en or ru and answers in the language it heard.
  const choice: VoiceLanguage = storedLanguage || "auto";
  const lastHeardRef = useRef<LanguageCode | null>(null);
  const [lastHeardLanguage, setLastHeardLanguage] = useState<LanguageCode | null>(null);

  const [phase, setPhase] = useState<VoicePhase>("idle");
  const [greetingLine, setGreetingLine] = useState<string | null>(null);
  const [requested,setRequested] = useState<View>();
  const [atlasCommand, setAtlasCommand] = useState("");
  // The mahalla, layer and indicator the Atlas shows; "shu mahalla" / "oldingi" use the history.
  const [atlasView, setAtlasView] = useState<{ area?: string; layer?: string; indicator?: string }>({});
  const atlasAreas = useRef<string[]>([]);
  /** Opens (or closes) the Atlas for spoken words; returns the command, if they are one. */
  const applyAtlas = useCallback((text: string) => {
    const command = parseAtlas(text);
    if (!command) return;
    if (command.kind === "close") {
      setAtlasCommand("");
      return command;
    }
    const area = resolveArea(command, atlasAreas.current);
    atlasAreas.current = nextHistory(command, atlasAreas.current, area);
    setAtlasView({ area, layer: command.layer, indicator: command.indicator });
    setAtlasCommand(text);
    return command;
  }, []);
  /** The API chose the mahalla (e.g. the most problematic one): the screen follows it. */
  const followPresentation = useCallback((presentation?: HamrohPresentation | null) => {
    const area = presentation?.selected_area;
    if (!area) return;
    atlasAreas.current = nextHistory({ kind: "select_area", visualization: "atlas_map" }, atlasAreas.current, area);
    setAtlasView((view) => ({ ...view, area }));
  }, []);
  const [heard, setHeard] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  // Failures the owner must see (microphone refused, no voice, a live session that failed) stay on
  // the stage; every other line is for screen readers only, so the stage shows just the humanoid.
  const [problem, setProblem] = useState<string | null>(null);
  // Interpreter mode: two people take turns; each turn is translated and spoken in the other language.
  const [interp, setInterp] = useState<{ pair: LanguagePair; next: LanguageCode } | null>(null);
  const interpRef = useRef(interp);
  const [interpLine, setInterpLine] = useState<{ original: string; translated: string } | null>(null);
  // Server voice (VoiceStudio, OpenAI…) when the API has a provider; the browser otherwise.
  const fetchVoiceStatus = useCallback(() => api.voiceStatus(), []);
  const { data: voiceStatus, error: voiceStatusError } = useApiData(fetchVoiceStatus);
  const [serverFailed, setServerFailed] = useState(false);
  const serverFailedRef = useRef(false);
  const [canRecord] = useState(() => serverRecordingSupported() || speechRecognitionSupported());
  const engine = canRecord ? pickListener(voiceStatus, serverFailed) : null;
  const liveSetting = storedLive.useValue();
  const [liveFailed, setLiveFailed] = useState(false);
  const [liveSupported] = useState(() => liveVoiceSupported());
  const liveProviders = useMemo(() => voiceStatus?.realtime_providers ?? [], [voiceStatus]);
  const liveRef = useRef<LiveHandle | null>(null);
  const [livePhase, setLivePhase] = useState<LivePhase | null>(null);
  const [liveReply, setLiveReply] = useState("");
  /** The agent that answered the current live turn (its brain stays lit while Hamroh says it). */
  const [liveSource, setLiveSource] = useState<{ output: string; citations: SourceCitation[] }>();
  const [liveAgent, setLiveAgent] = useState<StageAgent | undefined>(undefined);
  const [liveUsed, setLiveUsed] = useState(false);
  const supported = engine !== null || (liveSupported && liveProviders.length > 0);

  const stopListeningRef = useRef<(() => void) | null>(null);
  const [avatar, setAvatar] = useState<EzoAvatar | null>(null);
  const professional = professionalMode.useValue() === "on";
  const busyRoom = noisyRoom.useValue() === "on";
  const roomText = ROOM_TEXT[uiLanguage];
  // "Was that for me?": shown for a moment when Hamroh heard the room and stayed quiet.
  const [roomHint, setRoomHint] = useState<string | null>(null);
  const roomHintTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(roomHintTimer.current), []);
  const [privateMeeting,setPrivateMeeting] = useState(false);
  const auto = autoBrief.useValue();
  const [daily,setDaily] = useState(()=>!called && autoBrief.get()==="on");
  const council = councilText(uiLanguage);
  const [meeting,setMeeting] = useState(false);
  const [roster,setRoster] = useState<ReturnType<typeof meetingRoster>>();
  const identify=Boolean(roster);
  const setIdentify=(enabled:boolean)=>setRoster(enabled ? meetingRoster({uz:"Ishtirokchi",ru:"Участник",en:"Participant"}[uiLanguage]) : undefined);
  const [notes,setNotes] = useState("");
  const minutesError = {uz:"Bayonnomani yaratib bo‘lmadi. Qaydlar shu oynada turibdi.",en:"Could not create minutes. Your notes are still here.",ru:"Не удалось создать протокол. Заметки остались в окне."}[uiLanguage];
  const minutes = {
    uz: ["Yig‘ilish", "Yig‘ilish qaydlari", "Bayonnoma va topshiriqlarni yaratish", "Yopish", "Yig‘ilish bayonnomasini tuz"],
    en: ["Meeting", "Meeting notes", "Create minutes and tasks", "Close", "Create meeting minutes"],
    ru: ["Совещание", "Заметки встречи", "Создать протокол и задачи", "Закрыть", "Составь протокол совещания"],
  }[uiLanguage];
  const [pinned,setPinned] = useState(false);
  const [transcript, setTranscript] = useState(false);
  const faceUntil = useRef(0);
  const followFace = useCallback((gaze: Parameters<EzoAvatar["setGaze"]>[0]) => {
    faceUntil.current = gaze ? performance.now() + 800 : 0;
    avatar?.setGaze(gaze);
  }, [avatar]);
  const ackRef = useRef(false); // an acknowledgement clip is playing (not a conversation turn)
  const listenAfterAckRef = useRef<() => void>(() => undefined);
  const clap = useClap(avatar, {
    language: acknowledgementLanguage(choice, lastHeardLanguage, uiLanguage),
    providerKey: (voiceStatus?.text_to_speech ?? []).join(","),
    interaction: phase === "listening" || phase === "recognizing" ? "listening" : phase === "speaking" ? "speaking" : null,
    onPlayback: (event) => {
      if (event === "start") {
        ackRef.current = true;
        stopVoice();
        setNotice(null); setProblem(null);
        setPhase("speaking");
      } else if (event === "unavailable" || event === "error") {
        // Not spoken: no provider, or the provider failed. Never a pretended playback.
        setProblem(m.voice.clap.unavailable);
      } else if (ackRef.current) {
        ackRef.current = false;
        setPhase("idle");
        listenAfterAckRef.current();
      }
    },
  });
  const turnRef = useRef(0); // increments on every user action; stale callbacks check it
  const mountedRef = useRef(true);
  const listenRef = useRef<() => void>(() => undefined);
  const respondRef = useRef<(text: string, turn: number, speechSeconds: number | null, language: LanguageCode | null) => Promise<void>>(
    async () => undefined,
  );

  const { send, stop: stopStreaming, messages } = session;
  const visible = voicePresence(phase, session.presence);
  // The stage around Hamroh: the brain of the agent that is answering, and the face's mood
  // while the answer is spoken. Live talk reports both from its own turn.
  const lastAnswer = session.messages.at(-1)?.role === "assistant" ? session.messages.at(-1) : undefined;
  const answering = session.streaming || visible === "thinking" || visible === "working" || visible === "speaking";
  const answeringAgent = livePhase
    ? liveAgent
    : (answering || pinned) && lastAnswer ? stageAgentFor(lastAnswer.agent, Boolean(lastAnswer.metadata?.dispatches?.length)) : undefined;
  const stageMood = livePhase
    ? (livePhase === "speaking" ? moodOf(liveReply) : undefined)
    : visible === "speaking" ? moodOf(lastAnswer?.content) : undefined;
  const lastAssistant = [...messages].reverse().find((message) => message.role === "assistant");
  const chatCaption = lastAssistant?.error ? lastAssistant.error.message : lastAssistant?.content ?? "";
  const caption = liveUsed ? liveReply || (pinned ? liveSource?.output ?? "" : "") : chatCaption;
  const citations = liveUsed ? liveSource?.citations : lastAnswer?.metadata?.citations;
  const sourceAnswer = liveUsed ? liveSource?.output : lastAnswer?.content;
  const presenting = (visible === "speaking" || pinned) && !interp && !transcript && !meeting;
  const hasLaw = citations?.some(source => /^https:\/\/(www\.)?lex\.uz\//i.test(source.url ?? "")) || sourceAnswer?.includes("```lexuz");
  const stage = resolveStage(requested, answeringAgent, caption, presenting && Boolean(hasLaw));
  const autoView = !atlasCommand && !daily && !privateMeeting && !meeting && !interp && !transcript && stage.view !== "laws" ? stage.view : undefined;
  const stageAgent = atlasCommand ? "district" : autoView || presenting ? stage.agent : answeringAgent;
  // Like film subtitles: only the sentence being spoken, replaced by the next one. The live
  // voice's words arrive as they are spoken; a recorded reply is followed by its play time.
  const [played, setPlayed] = useState<{ text: string; ms: number }>({ text: "", ms: 0 });
  const timed = !liveUsed && phase === "speaking";
  useEffect(() => {
    if (!timed) return;
    const started = performance.now();
    const timer = window.setInterval(() => setPlayed({ text: caption, ms: performance.now() - started }), 250);
    return () => window.clearInterval(timer);
  }, [timed, caption]);
  const spokenText = toSpeakableText(caption);
  const subtitle = liveUsed
    ? currentSubtitle(spokenText)
    : subtitleAt(spokenText, timed && played.text === caption ? played.ms : 0);
  const hybridRequired = liveSetting === "on" && voiceStatus?.realtime_output_voice === "elevenlabs" && !interp;
  const canLive = hybridRequired || (liveSetting === "on" && liveSupported && liveProviders.length > 0 && !liveFailed && !interp);
  // The ElevenLabs SDK downloads while the stage is open, not after the first tap.
  const firstLive = liveProviders[0];
  useEffect(() => {
    if (canLive && firstLive === "elevenlabs") void loadElevenLabs().catch(() => undefined);
  }, [canLive, firstLive]);

  const errorNotice = useCallback(
    (error: string) => {
      if (error === "not-allowed" || error === "service-not-allowed") return m.voice.micDenied;
      if (error === "no-speech" || error === "aborted") return m.voice.noSpeech;
      if (error === "network") return m.voice.network;
      return m.voice.failed;
    },
    [m.voice],
  );

  /** Start (pair) or stop (null) interpreter mode, say so aloud, then keep listening. */
  const switchInterpreter = useCallback(
    async (pair: LanguagePair | null, currentTurn: number) => {
      const next = pair ? { pair, next: pair[0] } : null;
      interpRef.current = next;
      setInterp(next);
      setInterpLine(null);
      setNotice(null); setProblem(null);
      const line = pair
        ? f(m.voice.interpreter.started, { a: m.voice.languages[pair[0]], b: m.voice.languages[pair[1]] })
        : m.voice.interpreter.stopped;
      setHeard("");
      setPhase("speaking");
      await speakReply(line, uiLanguage, voiceStatus);
      if (!mountedRef.current || currentTurn !== turnRef.current) return;
      if (pair) listenRef.current();
      else setPhase("idle");
    },
    [f, m.voice, uiLanguage, voiceStatus],
  );

  const listen = useCallback(() => {
    const turn = ++turnRef.current;
    stopVoice();
    setHeard("");
    setPhase("listening");
    let gotText = false;

    const useServer = pickListener(voiceStatus, serverFailedRef.current) === "server";
    if (!useServer) setNotice((current) => (serverFailedRef.current ? current : null));
    else setNotice(null);
    setProblem(null);
    const listenFn = useServer ? listenWithServer : listenWithBrowser;
    // The server recogniser can take any of the three languages; the browser's needs one.
    // Interpreting, the browser listens for the side whose turn it is.
    const interpreting = interpRef.current;
    const listenLanguage = interpreting
      ? useServer
        ? null
        : interpreting.next
      : choice !== "auto"
        ? choice
        : useServer
          ? null
          : (lastHeardRef.current ?? uiLanguage);
    stopListeningRef.current = listenFn(listenLanguage, {
      meetingSpeaker: meeting ? roster?.label : undefined,
      onInterim: (text) => turn === turnRef.current && setHeard(text),
      onRecognizing: () => turn === turnRef.current && setPhase("recognizing"),
      onFinal: (text, info) => {
        if (turn !== turnRef.current) return;
        gotText = true;
        setPinned(false);
        setHeard(text);
        setAtlasCommand("");
        if (!meeting) setDaily(false);
        setRequested(meeting || parseAtlas(text) ? undefined : presentationFor(text));
        if (meeting) {
          const line = info?.speaker ? info.speaker + ": " + text : text;
          setNotes(previous => previous ? previous + "\n" + line : line);
          // Start a new utterance after the recognizer releases the microphone.
          window.setTimeout(() => {
            if (mountedRef.current && turn === turnRef.current) listenRef.current();
          }, 240);
          return;
        }
        const heardLanguage = info?.language ?? (interpreting || choice === "auto" ? listenLanguage : choice);
        void respondRef.current(text, turn, info?.speechSeconds ?? null, heardLanguage ?? null);
      },
      onEnd: (error) => {
        stopListeningRef.current = null;
        if (turn !== turnRef.current || gotText) return;
        if (error === SERVER_FAILED) {
          // The server voice is down: say so once and continue with the browser's speech.
          serverFailedRef.current = true;
          setServerFailed(true);
          setNotice(m.voice.serverFallback);
          if (speechRecognitionSupported()) {
            listenRef.current();
            return;
          }
        }
        setPhase("idle");
        if (error && error !== SERVER_FAILED) setProblem(errorNotice(error));
      },
    });

  }, [choice, errorNotice, roster, meeting, m.voice, uiLanguage, voiceStatus]);


  /** Hamroh answers what was heard (or interprets it), speaks, then listens again. */
  const respond = useCallback(
    async (text: string, currentTurn: number, speechSeconds: number | null, heardLanguage: LanguageCode | null) => {
      /** One interpreted turn: what was said is translated and spoken in the other language. */
      async function interpretTurn(text: string, heardLanguage: LanguageCode | null, active: { pair: LanguagePair; next: LanguageCode }, currentTurn: number) {
        const from = speakerSide(active.pair, heardLanguage, active.next);
        const into = otherSide(active.pair, from);
        setPhase("thinking");
        try {
          const result = await api.translate({ text, source: from, target: into });
          if (!mountedRef.current || currentTurn !== turnRef.current) return;
          setInterpLine({ original: text, translated: result.text });
          const next = { pair: active.pair, next: into }; // the other person answers next
          interpRef.current = next;
          setInterp(next);
          setPhase("speaking");
          await speakReply(result.text, into, voiceStatus);
        } catch (error) {
          if (!mountedRef.current || currentTurn !== turnRef.current) return;
          setProblem(f(m.voice.interpreter.failed, { detail: error instanceof Error ? error.message : String(error) }));
        }
        if (!mountedRef.current || currentTurn !== turnRef.current) return;
        listenRef.current();
      }

        const command = parseInterpreterCommand(text, heardLanguage);
        const active = interpRef.current;
        if (command?.kind === "start" || (command?.kind === "stop" && active)) {
          await switchInterpreter(command.kind === "start" ? command.pair : null, currentTurn);
          return;
        }
        if (active) {
          await interpretTurn(text, heardLanguage, active, currentTurn);
          return;
        }
        const mapCommand = applyAtlas(text);
        if (mapCommand) {
          setRequested(undefined);
          setTranscript(false);
          setDaily(false);
        } else setAtlasCommand("");
        // Opening, closing and going back are answered here; the district's figures come
        // from the API (its dated rows), so the screen and the voice say the same numbers.
        const local = mapCommand?.kind === "back" && !atlasView.area && atlasAreas.current.length === 0
          ? "Oldingi mahalla esimda yo‘q. Mahalla nomini ayting."
          : atlasResponse(text);
        if (local) {
          setPhase("speaking");
          try { await speakReply(local, "uz", voiceStatus); }
          catch { if (mountedRef.current && currentTurn === turnRef.current) setProblem(m.voice.failed); }
          if (mountedRef.current && currentTurn === turnRef.current) listenRef.current();
          return;
        }
        setPhase("thinking");
        const reply = await send(text, "voice", { speechSeconds, languageHint: heardLanguage });
        if (!mountedRef.current || currentTurn !== turnRef.current) return;
        if (mapCommand) followPresentation(reply?.metadata?.presentation);
        if (!reply || !reply.content) {
          setPhase("idle");
          return;
        }
        if (reply.metadata?.citations?.some(isOfficialAct)) setPinned(true);
        const replyLanguage = reply.language ?? heardLanguage ?? uiLanguage;
        lastHeardRef.current = replyLanguage;
        setLastHeardLanguage(replyLanguage);
        const serverSpeech = (voiceStatus?.text_to_speech.length ?? 0) > 0;
        if (!serverSpeech && !hasVoiceFor(replyLanguage)) {
          setProblem(f(m.voice.noVoice, { language: m.voice.languages[replyLanguage] }));
        }
        setPhase("speaking");
        await speakReply(toSpeakableText(reply.content), replyLanguage, voiceStatus);
        if (!mountedRef.current || currentTurn !== turnRef.current) return;
        listenRef.current(); // keep the conversation going
    },
    [applyAtlas, atlasView.area, f, followPresentation, m.voice, send, switchInterpreter, uiLanguage, voiceStatus],
  );
  useEffect(() => {
    respondRef.current = respond;
  }, [respond]);

  useEffect(() => {
    listenRef.current = listen;
  }, [listen]);

  /**
   * Live conversation: the provider hears the microphone all the time and Hamroh stops as
   * soon as the user talks over it. If it cannot start, the turn-by-turn voice takes over.
   */
  const conversationRef = useRef(session.conversationId);
  const followVoiceRef = useRef(session.followVoice);
  useEffect(() => {
    conversationRef.current = session.conversationId;
    followVoiceRef.current = session.followVoice;
  }, [session.conversationId, session.followVoice]);

  const startLive = useCallback(
    (firstText: string | null = null) => {
      turnRef.current += 1;
      stopListeningRef.current?.();
      stopVoice();
      liveRef.current?.stop();
      setNotice(null); setProblem(null);
      setGreetingLine(null);
      setHeard(firstText ?? "");
      setAtlasCommand("");
      setDaily(false);
      setRequested(parseAtlas(firstText??"") ? undefined : presentationFor(firstText??""));
      setLiveReply("");
      setLiveAgent(undefined);
      setLiveSource(undefined);
      setLiveUsed(true);
      setLivePhase("connecting");
      setPhase("thinking");
      // Events can arrive synchronously (before the call returns): `handle` must already exist.
      let handle: LiveHandle | null = null;
      const isCurrent = () => handle !== null && liveRef.current === handle;
      handle = startLiveConversation({
        providers: liveProviders,
        language: choice === "auto" ? null : choice,
        maxSeconds: (voiceStatus?.realtime_max_minutes ?? 15) * 60,
        firstText,
        // Refs, not deps: a new conversation id must not restart a running live session.
        conversationId: conversationRef.current ?? null,
        focus: noisyRoom.get() === "on",
        onConversation: (id) => { if (isCurrent()) followVoiceRef.current(id); },
        events: {
          onPhase: (next) => {
            if (!isCurrent()) return;
            setLivePhase(next);
            setPhase(LIVE_PHASE[next]);
          },
          onLevel: (level) => isCurrent() && publishVoiceLevel(level),
          onMouth: (shape) => isCurrent() && publishMouthShape(shape),
          onHeard: (text) => {
            if (!isCurrent()) return;
            setHeard(text);
            if(text.trim()) setRequested(parseAtlas(text) ? undefined : presentationFor(text));
          },
          onAtlas: (command) => {
            if (!isCurrent()) return;
            if (applyAtlas(command)?.kind === "close") return;
            setRequested(undefined);
            setTranscript(false);
            setDaily(false);
            setLiveAgent("district");
            setLiveSource(undefined);
          },
          onTurnStart: () => {
            if (!isCurrent()) return;
            setAtlasCommand("");
            setLiveReply("");
            setPinned(false);
            setLiveAgent(undefined);
            setLiveSource(undefined);
          },
          onPresentation: (presentation) => isCurrent() && followPresentation(presentation),
          onAgent: (agent, dispatched, output, citations) => {
            if (!isCurrent()) return;
            setLiveAgent(stageAgentFor(agent, dispatched));
            setLiveSource({ output, citations });
            if (citations.some(isOfficialAct)) setPinned(true);
          },
          onReply: (text) => isCurrent() && setLiveReply(text),
          onIgnored: () => {
            if (!isCurrent()) return;
            setAtlasCommand("");
            // Words from the room never switch the presentation either.
            setRequested(undefined);
            setRoomHint(ROOM_TEXT[uiLanguage].ignored);
            clearTimeout(roomHintTimer.current);
            roomHintTimer.current = setTimeout(() => setRoomHint(null), 4_000);
          },
          onSpeaker: (status, name) => {
            if (!isCurrent()) return;
            setNotice(status === "recognized"
              ? `${name}, labbay, eshitaman.`
              : uiLanguage === "uz" ? (status === "unknown" ? "Ovoz tanilmadi — boshqa odam bo‘lishi mumkin." : "Ovozni aniq ajrata olmadim. Yana bir necha soniya gapiring.")
              : uiLanguage === "ru" ? "Не удалось уверенно узнать голос." : "Could not confidently recognize the voice.");
          },
          onPersistenceError: (kind) => { if (isCurrent()) setProblem((uiLanguage === "uz" ? "Suhbatni saqlab bo‘lmadi. Ulanishni tekshiring; xotiraga yozilganini tasdiqlay olmayman." : uiLanguage === "ru" ? "Не удалось сохранить разговор. Проверьте подключение." : "Could not save the conversation. Check your connection.") + (kind ? ` (${kind})` : "")); },
          onEnd: (reason, failure, detail) => {
            if (!isCurrent()) return;
            liveRef.current = null;
            publishVoiceLevel(0);
            publishMouthShape(null);
            setLivePhase(null);
            setLiveAgent(undefined);
            setLiveSource(undefined);
            if (!mountedRef.current) return;
            setPhase("idle");
            if (reason && reason !== "stopped") setNotice(m.voice.live.ended[reason]);
            if (failure) {
              if (FALL_BACK.has(failure) && voiceStatus?.realtime_output_voice !== "elevenlabs") {
                setLiveFailed(true);
                setLiveUsed(false);
                if (engine) listenRef.current(); // carry on turn by turn
              }
              setProblem(m.voice.live.failed[failure] + (detail ? ` (${detail})` : "")); // after listen(), which clears notices
            }
          },
        },
      });
      liveRef.current = handle;
    },
    [applyAtlas, choice, engine, followPresentation, liveProviders, m.voice.live, voiceStatus?.realtime_max_minutes, voiceStatus?.realtime_output_voice, uiLanguage],
  );
  const stopLive = useCallback(() => {
    const handle = liveRef.current;
    if (!handle) return;
    handle.stop(); // onEnd settles the stage
  }, []);

  /** Called by a clap, a snap or "Hamroh": answer "Labbay" and listen (or answer what followed the name). */
  const answerCall = useCallback(
    async (trigger: HandsFreeTrigger) => {
      if (canLive) {
        startLive(trigger.kind === "wake" && trigger.rest ? trigger.rest : null);
        return;
      }
      const turn = ++turnRef.current;
      stopVoice();
      setNotice(null); setProblem(null);
      setGreetingLine(null);
      if (trigger.kind === "wake" && trigger.rest) {
        setHeard(trigger.rest);
        await respondRef.current(trigger.rest, turn, null, choice === "auto" ? null : choice);
        return;
      }
      setHeard("");
      const language = acknowledgementLanguage(choice, lastHeardRef.current, uiLanguage);
      setPhase("speaking");
      await speakReply(CALLED_REPLY[language], language, voiceStatus ?? null);
      if (!mountedRef.current || turn !== turnRef.current) return;
      listenRef.current();
    },
    [canLive, choice, startLive, uiLanguage, voiceStatus],
  );
  const handsFree = useHandsFree(
    supported && phase === "idle" && !called && !meeting && !privateMeeting && !daily,
    (trigger) => void answerCall(trigger),
    (voiceStatus?.speech_to_text.length ?? 0) > 0,
  );
  // Opened by a call on the chat page: answer it once the voice settings are known.
  const answeredCallRef = useRef(false);
  useEffect(() => {
    if (!called || answeredCallRef.current || (!voiceStatus && !voiceStatusError)) return;
    answeredCallRef.current = true;
    greetedThisPage = true;
    void answerCall(called).finally(() => onCallHandled?.());
  }, [answerCall, called, onCallHandled, voiceStatus, voiceStatusError]);

  /** One button for everything: start, stop listening, stop thinking, interrupt speaking. */
  const toggle = useCallback(() => {
    if (privateMeeting || (!supported && !daily)) return;
    if (liveRef.current) {
      stopLive();
      return;
    }
    if (daily) {
      ++turnRef.current;
      stopVoice();
      setPhase("idle");
      return;
    }
    if (phase === "idle" && canLive && !meeting) {
      startLive();
      return;
    }
    if (!engine) return;
    if (phase === "idle") {
      listen();
    } else if (phase === "speaking") {
      listen(); // interrupt Hamroh and talk
    } else {
      turnRef.current += 1;
      stopListeningRef.current?.();
      stopStreaming();
      stopVoice();
      setPhase("idle");
    }
  }, [canLive, daily, engine, listen, meeting, privateMeeting, phase, startLive, stopLive, stopStreaming, supported]);

  useEffect(() => {
    // Only when the owner switched it on: after the spoken acknowledgement Hamroh starts listening.
    listenAfterAckRef.current = () => {
      if (!privateMeeting && !daily && !meeting && clap.startsListening && supported) listen();
    };
  }, [clap.startsListening, daily, listen, meeting, privateMeeting, supported]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      turnRef.current += 1;
      stopListeningRef.current?.();
      stopVoice();
      const live = liveRef.current;
      liveRef.current = null;
      live?.stop();
    };
  }, []);

  // A short spoken greeting when the stage opens (the click that opened it allows audio).
  const greeting = storedGreeting.useValue();
  useEffect(() => {
    // Wait for the voice status so the greeting uses the server voice when there is one.
    if (privateMeeting || daily || meeting || greeting === "off" || greetedThisPage || called || (!voiceStatus && !voiceStatusError)) return;
    greetedThisPage = true;
    if (canLive) {
      // The live voice greets by itself and keeps listening.
      void Promise.resolve().then(() => mountedRef.current && startLive());
      return;
    }
    const turn = ++turnRef.current;
    const line = m.voice.greeting.line;
    void Promise.resolve()
      .then(() => {
        if (!mountedRef.current || turn !== turnRef.current) return;
        setGreetingLine(line);
        setPhase("speaking");
        return speakReply(line, uiLanguage, voiceStatus ?? null);
      })
      .finally(() => {
        if (mountedRef.current && turn === turnRef.current) setPhase("idle");
      });
  }, [called, canLive, daily, privateMeeting, meeting, greeting, m.voice.greeting.line, startLive, uiLanguage, voiceStatus, voiceStatusError]);

  // Turn-by-turn mode: talking over Hamroh stops it and listens (where the device allows it).
  // Its keywords ("Hamroh", "to'xta", "yo'q, unaqa demadim") also work while it is still
  // working on the answer; in a busy room only they do, so other people's talk does not.
  useEffect(() => {
    if (daily || privateMeeting || livePhase || ackRef.current || !engine || interp || !bargeInAllowed()) return;
    if (phase !== "speaking" && phase !== "thinking") return;
    const stops: Array<() => void> = [];
    let done = false;
    const interrupt = () => {
      if (done) return;
      done = true;
      stops.forEach((stop) => stop());
      stopStreaming(); // the answer being prepared is dropped too
      listenRef.current();
    };
    // Phones beep on every recognition start: there the old loudness barge-in stays.
    const keywords = speechRecognitionSupported() && keywordWatchAllowed();
    if (phase === "speaking" && (!busyRoom || !keywords)) stops.push(watchForBargeIn(interrupt));
    else if (keywords) {
      const language = choice !== "auto" ? choice : (lastHeardRef.current ?? uiLanguage);
      stops.push(watchSpeech(language, (text) => { if (interruptOf(text, voiceSpokenText())) interrupt(); }));
    }
    return () => {
      done = true;
      stops.forEach((stop) => stop());
    };
  }, [busyRoom, choice, daily, privateMeeting, engine, interp, livePhase, phase, stopStreaming, uiLanguage]);

  // Switching live conversation off in the settings ends a running one.
  useEffect(() => {
    if (liveSetting === "off") liveRef.current?.stop();
  }, [liveSetting]);

  const status = !supported
    ? m.voice.unsupported
    : livePhase
      ? m.voice.live[livePhase]
    : phase === "listening"
      ? m.voice.listening
      : phase === "recognizing"
        ? m.voice.recognizing
      : phase === "thinking"
        ? visible === "thinking"
          ? m.voice.thinking
          : m.presence[visible]
        : phase === "speaking"
          ? m.voice.speaking
          : m.voice.idle;

  return (
    <dialog ref={dialogRef} onClickCapture={unlockVoiceOutput} onCancel={(event) => { event.preventDefault(); onExit(); }} aria-label={m.voice.modeVoice} className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none border-0 bg-[#030814] p-0 text-slate-100 backdrop:bg-black">
    <div
      className="ezo-night relative isolate h-dvh w-full overflow-hidden"
      data-testid="voice-stage"
      data-engine={engine ?? "none"}
    >

      <div className="pointer-events-none absolute inset-x-0 top-0 z-30 flex items-start justify-between gap-3 bg-gradient-to-b from-[#030814]/80 to-transparent p-4 pt-[max(1rem,env(safe-area-inset-top))]">
        <div className="text-[11px] tracking-wide text-sky-100/70" aria-live="polite">
          <span className="flex items-center gap-2">
            <EzoLogo size={28} />
            <span className="text-sm font-semibold tracking-[0.35em] text-sky-100">HAMROH</span>
            {livePhase ? (
              <span className="flex items-center gap-1 rounded-full border border-emerald-300/40 bg-emerald-400/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-200" data-testid="voice-live-badge">
                <Radio size={12} />
                {m.voice.live.badge}
              </span>
            ) : null}
          </span>
          {offline ? <p className="mt-2 text-amber-300" data-testid="voice-offline">{m.chat.offlineTitle}</p> : null}
          <p className="mt-2" data-testid="voice-sensor-status" data-handsfree={handsFree.status}>
            {handsFree.enabled ? m.voice.handsFree[handsFree.status] : clap.text}
          </p>
          {interp ? (
            <div className="pointer-events-auto mt-3 flex flex-wrap items-center gap-2" data-testid="voice-interpreter">
              <span className="flex items-center gap-1.5 rounded-full border border-amber-300/40 bg-amber-400/10 px-3 py-1 text-xs font-semibold text-amber-200">
                <Languages size={14} />
                {f(m.voice.interpreter.badge, { a: interp.pair[0].toUpperCase(), b: interp.pair[1].toUpperCase() })}
              </span>
              <span className="text-[11px] text-sky-100/70">{m.voice.interpreter.next}:</span>
              {interp.pair.map((code) => (
                <button
                  key={code}
                  type="button"
                  aria-pressed={interp.next === code}
                  onClick={() => {
                    const next = { pair: interp.pair, next: code };
                    interpRef.current = next;
                    setInterp(next);
                  }}
                  className={cn("rounded-full px-2.5 py-1 text-xs font-medium uppercase", interp.next === code ? "bg-sky-400/25 text-sky-100" : "text-slate-400 hover:text-slate-100")}
                >
                  {code}
                </button>
              ))}
              <button
                type="button"
                data-testid="voice-interpreter-stop"
                onClick={() => void switchInterpreter(null, ++turnRef.current)}
                className="rounded-full border border-slate-500 px-2.5 py-1 text-xs text-slate-200 hover:border-red-400 hover:text-red-300"
              >
                {m.voice.interpreter.stop}
              </button>
            </div>
          ) : null}
        </div>
        <button type="button" data-testid="mode-text" onClick={onExit} aria-label={m.voice.modeText} className="pointer-events-auto flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-sky-100/20 bg-slate-950/60 hover:bg-slate-800"><X size={20} /></button>
      </div>
      {!privateMeeting && !meeting && !interp && !livePhase && !transcript && !pinned && (daily || phase==="idle") &&
        <button type="button" className="absolute bottom-7 left-3 z-30 rounded-full md:bottom-auto md:left-auto md:right-20 md:top-20 border border-cyan-300/40 bg-slate-950/90 px-3 py-2 text-sm"
          onClick={()=>{if(daily && phase==="speaking") toggle();greetedThisPage=true;setRequested(undefined);setDaily(!daily)}}>{daily?council.stage.close:council.stage.briefing}</button>}
      {privateMeeting && <LocalMeeting t={council} close={()=>setPrivateMeeting(false)}/>}
      {!privateMeeting && !daily && !meeting && <details className="absolute right-4 top-20 z-40 max-h-[65dvh] w-auto open:w-[min(24rem,calc(100%-2rem))] overflow-y-auto rounded-2xl border border-sky-100/10 bg-slate-950/80 p-2 backdrop-blur-xl" data-testid="voice-settings">
        <summary className="flex min-h-7 min-w-7 cursor-pointer items-center justify-end gap-2 text-xs text-sky-100"><Settings2 size={18} /><span className="sr-only">{m.voice.volume} / {m.voice.language}</span></summary>
      <div className="flex w-full items-center justify-between gap-2 py-4">
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={volume}
          aria-label={m.voice.volume}
          title={m.voice.volume}
          onChange={(event) => storedVoiceVolume.set(event.target.value)}
          className="h-1 w-24 cursor-pointer accent-sky-300"
          data-testid="voice-volume"
        />
      <div className="flex justify-end gap-1" role="group" aria-label={m.voice.language}>
        {LANGUAGES.map((code) => (
          <button
            key={code}
            type="button"
            onClick={() => storedVoiceLanguage.set(code)}
            aria-pressed={choice === code}
            title={code === "auto" ? m.voice.autoHint : m.voice.languages[code]}
            className={cn(
              "rounded-full px-2.5 py-1 text-xs font-medium uppercase tracking-wider transition-colors",
              choice === code ? "bg-sky-400/20 text-sky-200" : "text-slate-400 hover:text-slate-100",
            )}
          >
            {code === "auto" ? m.voice.auto : code}
          </button>
        ))}
      </div>
      </div>

      <button
        type="button"
        data-testid="voice-interpreter-start"
        disabled={!supported}
        onClick={() => {
          (document.activeElement as HTMLElement | null)?.closest("details")?.removeAttribute("open");
          liveRef.current?.stop();
          void switchInterpreter(["uz", "en"], ++turnRef.current);
        }}
        className="mb-2 flex w-full items-center gap-2 rounded-xl border border-sky-100/10 px-3 py-2 text-left text-xs text-sky-100 hover:bg-sky-400/10 disabled:opacity-40"
      >
        <Languages size={16} />
        <span>
          <span className="block font-semibold">{m.voice.interpreter.start}</span>
          <span className="block text-sky-100/60">{m.voice.interpreter.hint}</span>
        </span>
      </button>
      {liveProviders.length > 0 ? (
        <label className="mb-2 flex items-center justify-between gap-2 rounded-xl border border-sky-100/10 px-3 py-2 text-xs text-sky-100">
          <span>
            <span className="block font-semibold">{m.voice.live.toggle}</span>
            <span className="block text-sky-100/60">{voiceStatus?.realtime_output_voice === "elevenlabs" ? "Gemini Live → ElevenLabs" : m.voice.live.hint}</span>
          </span>
          <input
            type="checkbox"
            data-testid="voice-live-toggle"
            checked={liveSetting !== "off"}
            onChange={(event) => {
              storedLive.set(event.target.checked ? "on" : "off");
              if (event.target.checked) setLiveFailed(false);
            }}
            className="h-4 w-4 accent-sky-300"
          />
        </label>
      ) : null}
      <label className="mb-2 flex items-center justify-between gap-2 rounded-xl border border-sky-100/10 px-3 py-2 text-xs text-sky-100">
        <span>
          <span className="block font-semibold">{m.voice.handsFree.toggle}</span>
          <span className="block text-sky-100/60">{m.voice.handsFree.hint}</span>
        </span>
        <input
          type="checkbox"
          data-testid="voice-handsfree-toggle"
          checked={handsFree.enabled}
          onChange={(event) => handsFree.setEnabled(event.target.checked)}
          className="h-4 w-4 accent-sky-300"
        />
      </label>
      <label className="mb-2 flex items-center justify-between gap-2 rounded-xl border border-sky-100/10 px-3 py-2 text-xs text-sky-100">
        <span>{m.voice.greeting.toggle}</span>
        <input
          type="checkbox"
          data-testid="voice-greeting-toggle"
          checked={greeting !== "off"}
          onChange={(event) => storedGreeting.set(event.target.checked ? "on" : "off")}
          className="h-4 w-4 accent-sky-300"
        />
      </label>
      {handsFree.enabled ? null : <ClapRow clap={clap} />}
        <label className="flex items-start justify-between gap-2 p-2 text-xs" title={roomText.hint}>
          <span>{roomText.label}<span className="mt-0.5 block text-[11px] text-sky-100/60">{roomText.hint}</span></span>
          <input type="checkbox" data-testid="voice-busy-room" checked={busyRoom} onChange={e=>noisyRoom.set(e.target.checked?"on":"off")} />
        </label>
        <label className="flex items-center justify-between p-2 text-xs">
          {{uz:"Rasmiy rejim",en:"Professional mode",ru:"Деловой режим"}[uiLanguage]}
          <input type="checkbox" checked={professional} onChange={e=>professionalMode.set(e.target.checked?"on":"off")} />
        </label>
        <label className="flex items-center justify-between p-2 text-xs">
          {council.stage.autoBrief}
          <input type="checkbox" checked={auto==="on"} onChange={e=>autoBrief.set(e.target.checked?"on":"off")}/>
        </label>
        <a className="block rounded-lg border border-cyan-200/30 p-3 text-sm text-cyan-200" href="/hamroh-demo" target="_blank" rel="noopener noreferrer">
          {{uz:"3D taqdimot · namuna",en:"3D presentation · demo",ru:"3D-презентация · демо"}[uiLanguage]} ↗
        </a>
        <FaceTracking language={uiLanguage} look={followFace}/>
        <VoiceMemoryControls language={uiLanguage} stop={() => { stopLive(); stopListeningRef.current?.(); stopVoice(); stopStreaming(); turnRef.current++; setPhase("idle"); }} />
        <button type="button" disabled={phase!=="idle" || Boolean(interp) || Boolean(livePhase) || !voiceStatus || session.streaming}
          className="mt-2 w-full rounded-lg border border-sky-200/30 p-3 disabled:opacity-40"
          onClick={event=>{
            event.currentTarget.closest("details")?.removeAttribute("open");
            setTranscript(false);
            setPinned(false);
            setMeeting(true);
          }}>{minutes[0]}</button>
        <button type="button" disabled={phase!=="idle" || Boolean(interp) || Boolean(livePhase) || session.streaming || clap.running}
          className="mt-2 w-full rounded-lg border border-sky-200/30 p-3 disabled:opacity-40"
          onClick={()=>{greetedThisPage=true;setTranscript(false);setPinned(false);setPrivateMeeting(true)}}>{council.stage.privateMeeting}</button>
    </details>}
      {meeting && <section className="absolute inset-x-4 bottom-28 z-30 mx-auto max-w-lg rounded-2xl border border-sky-300/40 bg-slate-950/95 p-4">
        <label className="text-sm">{minutes[1]}
          <textarea className="my-2 block h-[20dvh] w-full rounded-lg bg-slate-900 p-3" value={notes}
            onChange={e=>setNotes(e.target.value)} />
        </label>
        {engine==="server" &&
          <label className="mb-3 flex gap-2 text-xs"><input type="checkbox" checked={identify} disabled={phase!=="idle"}
            onChange={e=>setIdentify(e.target.checked)}/>{council.stage.verifyConsent}</label>}
        {phase==="listening" && <p className="text-xs text-sky-200">{heard}</p>}
        <div className="flex items-center justify-between gap-3 text-sm">
          <button type="button" disabled={phase!=="idle"} onClick={()=>{setIdentify(false);setMeeting(false)}}>{minutes[3]}</button>
          <button type="button" className="rounded-lg bg-sky-200 px-3 py-2 text-slate-950 disabled:opacity-40"
            disabled={!notes.trim()||phase!=="idle"||session.streaming}
            onClick={async()=>{
              const turn=++turnRef.current;
              setPhase("thinking");
              try{
                const result=await send(minutes[4]+": "+notes.trim(),"voice",{languageHint:uiLanguage});
                if(turn!==turnRef.current)return;
                if(result&&!result.error){setNotes("");setIdentify(false);setMeeting(false);setLiveUsed(false);setTranscript(true)}
                else setProblem(result?.error?.message || minutesError);
              } catch {
                if(turn===turnRef.current)setProblem(minutesError);
              } finally { if(turn===turnRef.current)setPhase("idle") }
            }}>{minutes[2]}</button>
        </div>
      </section>}
      <div className="absolute inset-0" data-testid="voice-scene"
        onPointerMove={(event) => { if (performance.now() < faceUntil.current) return; const r = event.currentTarget.getBoundingClientRect(); avatar?.setGaze({ yaw: (event.clientX-r.left)/r.width*2-1, pitch: (1-(event.clientY-r.top)/r.height*2)*0.6 }); }}
        onPointerLeave={() => { if (performance.now() >= faceUntil.current) avatar?.setGaze(null); }}>
        {autoView && <button type="button" className="absolute left-4 top-24 z-40 rounded-xl bg-slate-900 px-3 py-2 text-xs" onClick={()=>setRequested(undefined)}>{council.stage.close} ×</button>}
        <EzoHumanoid onAtlasClose={()=>setAtlasCommand("")} atlasArea={atlasView.area} atlasLayer={atlasView.layer} atlasFocus={atlasView.indicator} onAtlasArea={(area)=>{atlasAreas.current=nextHistory({kind:"select_area",visualization:"atlas_map"},atlasAreas.current,area)}} atlasQuery={!privateMeeting&&!daily&&!meeting&&!interp&&!transcript&&(atlasCommand||stage.view!=="laws")?atlasCommand:undefined} recent={requested === "laws" && /(?:oxirgi|so[‘’ʻʼ`']?nggi|yangi|сўнгги|охирги|последн|latest|recent)/iu.test(heard)} view={autoView ?? (stageAgent === "legal_research" ? "laws" : undefined)} state={visible} framing="bust" showAgents activeAgent={daily ? "chancery" : stageAgent}
          daily={daily || autoView ? async line=>{
            if(phase!=="idle") return;
            const turn=++turnRef.current;
            setPhase("speaking");
            try { await speakReply(line,uiLanguage,voiceStatus??null) }
            catch { setProblem(council.stage.readError) }
            finally { if(turn===turnRef.current)setPhase("idle") }
          }:undefined}
          citations={citations} spoken={liveUsed ? caption : subtitle.text}
          sourceAnswer={sourceAnswer}
          councilMode mood={professional && stageMood==="laugh" ? "happy" : professional && stageMood==="cry" ? "sad" : stageMood} reply={presenting ? caption : ""} label={status} onAvatar={setAvatar} className="absolute inset-0" />

        {phase==="idle" && supported && !privateMeeting && !daily && !meeting && !pinned && !transcript && (
          <button type="button" aria-label={m.voice.start} onClick={toggle}
            className="absolute left-1/2 top-[24%] h-[24%] w-[18%] -translate-x-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-sky-300" />
        )}
        {/* Barge-in: while Hamroh listens, thinks or speaks, a tap anywhere on the stage stops it
            (the evidence panels sit above this layer and stay usable). */}
        {phase!=="idle" && !privateMeeting && !meeting && (
          <button type="button" aria-label={status} onClick={toggle}
            className="absolute inset-0 z-10 focus-visible:outline-2 focus-visible:outline-sky-300" />
        )}
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-24 z-10 flex max-h-[30dvh] flex-col items-center gap-2 overflow-y-auto px-6 py-3 text-center" data-testid="voice-controls">
        {transcript && !interp && caption && <p className="pointer-events-auto max-w-lg overflow-y-auto whitespace-pre-wrap rounded-xl bg-slate-950/95 p-4 text-sm">{caption}</p>}
        <p className="sr-only" aria-live="polite" data-testid="voice-status">{status}</p>
        {heard ? <p className="sr-only" data-testid="voice-heard">“{heard}”</p> : null}

        {interp && interpLine ? (
          <div className="pointer-events-auto w-full max-w-2xl text-center" data-testid="voice-interpretation">
            <p className="text-sm text-slate-400">{interpLine.original}</p>
            <p className="text-lg leading-relaxed text-amber-100 [text-shadow:0_1px_8px_rgba(0,0,0,0.8)]">{interpLine.translated}</p>
          </div>
        ) : !interp && !caption && greetingLine && phase !== "listening" ? (
          // What Hamroh says is not written on the stage (owner request: no subtitles under the
          // humanoid); it stays readable to screen readers only.
          <p className="sr-only" aria-live="polite" data-testid="voice-greeting">{greetingLine}</p>
        ) : !interp && subtitle.text && phase !== "listening" ? (
          <p className="sr-only" aria-live="polite" data-testid="voice-caption">{subtitle.text}</p>
        ) : null}

        {notice ? <p className="sr-only" role="status">{notice}</p> : null}
        {problem ? (
          <p className="max-w-md rounded-lg bg-black/45 px-3 py-1 text-center text-sm text-amber-300" role="alert" data-testid="voice-problem">{problem}</p>
        ) : null}
      </div>

      <div hidden={daily || privateMeeting} className="pointer-events-none absolute bottom-10 right-[calc(50%+42px)] z-20 max-w-[23vw] max-md:bottom-20 max-md:right-3 max-md:max-w-[55vw] rounded bg-slate-950/75 px-2 py-1 text-right text-xs text-sky-100">{roomHint ?? status}</div>
      {!privateMeeting && !daily && !meeting && !interp && caption && (stage.agent === "district" || stage.agent === "legal_research" || hasLaw || pinned) && (
        <button type="button" className="absolute bottom-[5.25rem] left-3 z-20 rounded-full border border-sky-200/40 bg-slate-950/90 px-3 py-2 text-xs text-sky-100"
          aria-pressed={pinned}
          onClick={() => {setTranscript(false);setPinned(!pinned)}}>
          {pinned ? {uz:"Avto",en:"Auto",ru:"Авто"}[uiLanguage] : {uz:"Ekranda saqlash",en:"Keep on screen",ru:"Закрепить"}[uiLanguage]}
        </button>
      )}
      {!privateMeeting && !daily && !meeting && !interp && caption && <button className="absolute bottom-7 left-[calc(50%+42px)] z-20 rounded-full border border-sky-200/40 bg-slate-950/80 px-3 py-2 text-sm" aria-pressed={transcript} onClick={()=>{setPinned(false);setTranscript(!transcript)}}>{{uz:"Matn",en:"Text",ru:"Текст"}[uiLanguage]}</button>}
      <button
        type="button"
        onClick={toggle}
        hidden={privateMeeting || (daily && phase==="idle")}
        disabled={privateMeeting || (daily ? phase==="idle" : !supported)}
        data-testid="voice-toggle"
        aria-label={phase === "idle" ? m.voice.start : livePhase ? m.voice.live.stop : m.voice.stop}
        className={cn(
          "absolute bottom-[max(1.5rem,env(safe-area-inset-bottom))] left-1/2 z-20 flex h-14 w-14 -translate-x-1/2 items-center justify-center rounded-full transition-all disabled:opacity-40",
          phase === "idle"
            ? "bg-accent text-on-accent shadow-[0_0_30px_-4px_var(--accent)] hover:scale-105"
            : "border border-slate-500 bg-slate-900/70 text-slate-100 hover:border-red-400 hover:text-red-300",
        )}
      >
        {phase === "idle" ? <Mic size={26} /> : <Square size={20} className="fill-current" />}
      </button>

    </div>
    </dialog>
  );
}
