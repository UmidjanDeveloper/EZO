"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useStepUp } from "@/components/security/StepUp";
import { useApiData } from "@/lib/use-api-data";
import { recordSpeakerSample } from "@/lib/voice/speaker-audio";

export function VoiceMemoryControls({ language, stop }: { language: string; stop: () => void }) {
  const fetchMe = useCallback(() => api.me(), []);
  const fetchSpeaker = useCallback(() => api.speakerStatus(), []);
  const { data: me, reload } = useApiData(fetchMe);
  const { data: speaker, reload: reloadSpeaker } = useApiData(fetchSpeaker);
  const recording = useRef<AbortController | null>(null);
  useEffect(() => () => recording.current?.abort(), []);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const stepUp = useStepUp();
  const uz = language === "uz"; const ru = language === "ru";
  const label = (a: string, b: string, c: string) => uz ? a : ru ? b : c;
  const prefs = me?.preferences;
  const remembering = Boolean(prefs?.memory_consent && prefs.auto_memory && prefs.memory_recall !== false);
  const act = async (operation: () => Promise<unknown>) => {
    stop(); setBusy(true); setError("");
    try { await operation(); reload(); reloadSpeaker(); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  return <div className="mt-3 space-y-2 border-t border-white/10 pt-3 text-xs text-sky-100">
    <label className="flex items-start gap-2">
      <input type="checkbox" disabled={!me || busy} checked={remembering} onChange={(e) => {
        const enabled = e.target.checked;
        void act(() => api.updatePreferences({ memory_consent: enabled, auto_memory: enabled, memory_recall: enabled }));
      }} />
      <span>{label("Ismim va afzalliklarimni keyingi suhbatlarda eslab qolishga roziman", "Разрешаю помнить имя и предпочтения в следующих беседах", "Allow Hamroh to remember my name and preferences across chats")}</span>
    </label>
    <p className="text-sky-100/60">{label("Chatni o‘chirish saqlangan xotiralarni o‘chirmaydi. Ularni Xotira sahifasida boshqaring.", "Удаление чата не удаляет сохранённые воспоминания. Управляйте ими на странице памяти.", "Deleting a chat keeps saved memories. Manage them on the Memory page.")}</p>
    {speaker?.available || speaker?.enrolled ? <>
      <p>{label("Ovoz profili — tajribaviy, kirish huquqini bermaydi.", "Голосовой профиль — экспериментальный, не способ входа.", "Experimental voice matching, not authentication.")}</p>
      {speaker.enrolled ? <div className="flex items-center gap-2"><span>{speaker.name}</span><button type="button" disabled={busy} onClick={() => void act(() => stepUp.guard(() => api.forgetSpeaker()))}>{label("Ovoz profilini o‘chirish", "Удалить голосовой профиль", "Delete voice profile")}</button></div> : <>
        <input aria-label={label("Ismingiz", "Ваше имя", "Your name")} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder={label("Ismingiz", "Ваше имя", "Your name")} className="rounded bg-white/10 p-2" />
        <button type="button" disabled={busy || !name.trim()} onClick={() => void act(async () => {
          // The voice template is confidential: prove it is you before the 8-second sample.
          if (!(await stepUp.ensure())) return;
          const controller = new AbortController(); recording.current = controller;
          try {
            const sample = await recordSpeakerSample(8, controller.signal);
            if (!controller.signal.aborted) await stepUp.guard(() => api.enrollSpeaker(sample, name.trim()));
          } finally { recording.current = null; }
        })}>{busy ? label("8 soniya tabiiy gapiring…", "Говорите 8 секунд…", "Speak naturally for 8 seconds…") : label("Ovozim namunasini saqlashga roziman — yozib olish", "Согласен сохранить образец голоса — запись", "I consent to save my voice template — record")}</button>
        <p>{label("Faqat ovoz belgisi saqlanadi, audioyozuv saqlanmaydi.", "Сохраняется только вектор голоса, не аудиозапись.", "Only a voice embedding is saved, not the recording.")}</p>
      </>}
    </> : null}
    {stepUp.notice ? <p role="alert">{stepUp.notice}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
    {stepUp.dialog}
  </div>;
}
