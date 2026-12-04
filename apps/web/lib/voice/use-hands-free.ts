"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { HandsFreeListener, storedHandsFree, type HandsFreeStatus, type HandsFreeTrigger } from "./handsfree";

/**
 * Runs the hands-free listener while `active` (and the owner has it on and the page is
 * visible). A trigger stops it; it starts again when `active` becomes true again.
 */
export function useHandsFree(active: boolean, onTrigger: (trigger: HandsFreeTrigger) => void, canTranscribe: boolean) {
  const setting = storedHandsFree.useValue();
  const [status, setStatus] = useState<HandsFreeStatus>("off");
  const [visible, setVisible] = useState(() => typeof document === "undefined" || !document.hidden);
  const triggerRef = useRef(onTrigger);
  useEffect(() => {
    triggerRef.current = onTrigger;
  }, [onTrigger]);

  useEffect(() => {
    const onVisibility = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  const running = active && visible && setting === "on";
  useEffect(() => {
    if (!running) return;
    const listener = new HandsFreeListener({
      onTrigger: (trigger) => triggerRef.current(trigger),
      onStatus: setStatus,
      transcribe: canTranscribe
        ? async (audio, filename) => (await api.transcribe(audio, filename, null)).text ?? ""
        : undefined,
    });
    void listener.start();
    return () => listener.stop();
  }, [running, canTranscribe]);

  return {
    enabled: setting === "on",
    setEnabled: (on: boolean) => storedHandsFree.set(on ? "on" : "off"),
    status: running ? status : ("off" as HandsFreeStatus),
  };
}
