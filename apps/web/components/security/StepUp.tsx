"use client";

import { ApiError, type StepUpMethod } from "@ezo/shared";
import { Button } from "@ezo/ui";
import { KeyRound, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import type { Messages } from "@/lib/i18n/messages";

type Texts = Messages["recall"]["stepUp"];
type ProofMethod = Extract<StepUpMethod, "totp" | "password">;

/** True when the API refused an action until the user proves it is them again. */
export function needsStepUp(error: unknown): error is ApiError {
  return (
    error instanceof ApiError &&
    error.status === 403 &&
    (error.code === "step_up_required" || error.code === "step_up_unavailable")
  );
}

interface Pending {
  method: ProofMethod;
  minutes: number;
  resolve: (ok: boolean) => void;
}

/**
 * Confidential data (sensitive memories, exports, the voice profile) opens only after a fresh
 * TOTP code or the password. `guard(run)` runs the action; when the API asks for that check it
 * shows the dialog and runs the action once more after a successful proof.
 */
export function useStepUp() {
  const { m, f } = useI18n();
  const texts = m.recall.stepUp;
  const [pending, setPending] = useState<Pending | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const ensure = useCallback(async (): Promise<boolean> => {
    setNotice(null);
    const status = await api.stepUpStatus();
    if (status.elevated || status.method === "none" || status.method === "owner_token") return true;
    if (status.method === "unavailable") {
      setNotice(texts.unavailable);
      return false;
    }
    return new Promise<boolean>((resolve) =>
      setPending({ method: status.method as ProofMethod, minutes: status.minutes, resolve }),
    );
  }, [texts.unavailable]);

  const guard = useCallback(
    async <T,>(run: () => Promise<T>): Promise<T | undefined> => {
      try {
        return await run();
      } catch (error) {
        if (!needsStepUp(error)) throw error;
        if (error.code === "step_up_unavailable") {
          setNotice(texts.unavailable);
          return undefined;
        }
        return (await ensure()) ? await run() : undefined;
      }
    },
    [ensure, texts.unavailable],
  );

  const finish = useCallback(
    (ok: boolean) => {
      pending?.resolve(ok);
      setPending(null);
    },
    [pending],
  );

  const dialog: ReactNode = pending ? (
    <StepUpDialog
      method={pending.method}
      texts={texts}
      why={f(texts.why, { minutes: pending.minutes })}
      submit={async (proof) => {
        await api.stepUp(proof);
        finish(true);
      }}
      cancel={() => finish(false)}
    />
  ) : null;

  return { guard, ensure, dialog, notice, clearNotice: () => setNotice(null) };
}

export function StepUpDialog({
  method,
  texts,
  why,
  submit,
  cancel,
}: {
  method: ProofMethod;
  texts: Texts;
  why: string;
  submit: (proof: { otp?: string; password?: string }) => Promise<void>;
  cancel: () => void;
}) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const totp = method === "totp";
  const ready = totp ? /^\d{6}$/.test(value) : value.length > 0;

  useEffect(() => {
    input.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") cancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cancel]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      await submit(totp ? { otp: value } : { password: value });
    } catch (reason) {
      setValue("");
      setError(reason instanceof ApiError && reason.status === 401 ? texts.failed : (reason as Error).message);
      input.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="step-up-title"
        data-testid="step-up-dialog"
        className="w-full max-w-sm rounded-2xl border border-line bg-surface p-5 shadow-2xl"
      >
        <div className="mb-3 flex items-center gap-2">
          <span className="grid size-9 place-items-center rounded-full bg-accent/15 text-accent">
            <ShieldCheck size={18} />
          </span>
          <h2 id="step-up-title" className="text-base font-semibold">
            {texts.title}
          </h2>
        </div>
        <p className="mb-4 text-sm text-ink-muted">{why}</p>
        <form onSubmit={(event) => void onSubmit(event)} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1.5 text-sm">
            <span className="flex items-center gap-1.5 font-medium">
              <KeyRound size={14} /> {totp ? texts.otp : texts.password}
            </span>
            <input
              ref={input}
              value={value}
              onChange={(event) => setValue(totp ? event.target.value.replace(/\D/g, "").slice(0, 6) : event.target.value)}
              type={totp ? "text" : "password"}
              inputMode={totp ? "numeric" : undefined}
              autoComplete={totp ? "one-time-code" : "current-password"}
              maxLength={totp ? 6 : 256}
              className="h-11 rounded-xl border border-line bg-surface-2 px-3 text-center text-lg tracking-[0.3em] outline-none focus:border-accent"
              data-testid="step-up-input"
            />
          </label>
          {error ? (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={cancel}>
              {texts.cancel}
            </Button>
            <Button type="submit" variant="primary" disabled={!ready || busy}>
              {texts.submit}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
