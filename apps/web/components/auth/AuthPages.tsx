"use client";

import { Button, Card, TextField } from "@ezo/ui";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, storedToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";

function Frame({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 p-4">
      <p className="text-base font-semibold tracking-[0.35em] text-ink-muted">EZO</p>
      <Card className="w-full max-w-md p-6">
        <h1 className="mb-3 text-xl font-semibold">{title}</h1>
        {children}
      </Card>
    </div>
  );
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

function Footer({ children }: { children: React.ReactNode }) {
  return <div className="mt-5 flex flex-col gap-1.5 border-t border-line pt-4 text-sm text-ink-muted">{children}</div>;
}

const done = (token: string) => {
  storedToken.set(token);
  // A full reload, so every page starts again with the new account's token.
  window.location.replace(`${window.location.origin}/`);
};

/** /join#code=…: an invited employee sets their own password (the code never leaves the fragment until sent). */
export function JoinPage() {
  const { m, f } = useI18n();
  const t = m.auth;
  const [code, setCode] = useState<string | null>(null);
  const [who, setWho] = useState<{ email: string; display_name: string } | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const found = new URLSearchParams(window.location.hash.slice(1)).get("code");
    void Promise.resolve().then(() => {
      setCode(found ?? "");
      if (found) {
        api
          .inviteInfo(found)
          .then(setWho)
          .catch((e: unknown) => setError(message(e)));
      }
    });
  }, []);

  return (
    <Frame title={t.joinTitle}>
      {code === "" ? <p className="text-sm text-danger">{t.noCode}</p> : null}
      {who ? <p className="mb-4 text-sm text-ink-muted">{f(t.joinFor, { name: who.display_name, email: who.email })}</p> : null}
      {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
      {who && code ? (
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (password !== confirm) {
              setError(t.mismatch);
              return;
            }
            setBusy(true);
            setError(null);
            api
              .acceptInvite(code, password)
              .then((r) => done(r.token))
              .catch((err: unknown) => setError(message(err)))
              .finally(() => setBusy(false));
          }}
        >
          <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="join-password" />
          <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="join-confirm" />
          <Button type="submit" disabled={busy} data-testid="join-submit">
            {t.join}
          </Button>
        </form>
      ) : null}
    </Frame>
  );
}

/** /login: everyone (admin, hokim, xodim) signs in with email and password. */
export function LoginPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Frame title={t.loginTitle}>
      <p className="mb-4 text-sm text-ink-muted">{t.loginLead}</p>
      {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          api
            .login(email, password)
            .then((r) => done(r.token))
            .catch((err: unknown) => setError(message(err)))
            .finally(() => setBusy(false));
        }}
      >
        <TextField label={t.email} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required data-testid="login-email" />
        <TextField label={t.loginPassword} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required data-testid="login-password" />
        <Button type="submit" disabled={busy} data-testid="login-submit">
          {t.login}
        </Button>
      </form>
      <Footer>
        <p>
          {t.noAccount}{" "}
          <Link href="/signup" className="font-medium text-accent hover:underline" data-testid="to-signup">
            {t.toSignup}
          </Link>
        </p>
        <Link href="/setup" className="text-xs text-ink-faint hover:text-ink hover:underline">
          {t.adminSetup}
        </Link>
      </Footer>
    </Frame>
  );
}

/** /signup: an employee registers; the admin or the hokim approves before the first sign-in. */
export function SignupPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [name, setName] = useState("");
  const [position, setPosition] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <Frame title={t.signupTitle}>
      {sent ? (
        <p className="text-sm" role="status" data-testid="signup-done">
          {t.signupDone}
        </p>
      ) : (
        <>
          <p className="mb-4 text-sm text-ink-muted">{t.signupSubtitle}</p>
          {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (password !== confirm) {
                setError(t.mismatch);
                return;
              }
              setBusy(true);
              setError(null);
              api
                .signup({ email, display_name: name.trim(), password, position: position.trim() || undefined })
                .then(() => setSent(true))
                .catch((err: unknown) => setError(message(err)))
                .finally(() => setBusy(false));
            }}
          >
            <TextField label={t.fullName} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={200} data-testid="signup-name" />
            <TextField label={t.position} autoComplete="organization-title" value={position} onChange={(e) => setPosition(e.target.value)} maxLength={120} data-testid="signup-position" />
            <TextField label={t.email} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required data-testid="signup-email" />
            <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="signup-password" />
            <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="signup-confirm" />
            <Button type="submit" disabled={busy} data-testid="signup-submit">
              {t.signup}
            </Button>
          </form>
        </>
      )}
      <Footer>
        <p>
          {t.haveAccount}{" "}
          <Link href="/login" className="font-medium text-accent hover:underline">
            {t.toLogin}
          </Link>
        </p>
      </Footer>
    </Frame>
  );
}

/** /setup: the administrator sets their password once with the installation key. */
export function SetupPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [key, setKey] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Frame title={t.setupTitle}>
      <p className="mb-4 text-sm text-ink-muted">{t.setupSubtitle}</p>
      {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (password !== confirm) {
            setError(t.mismatch);
            return;
          }
          setBusy(true);
          setError(null);
          api
            .ownerSetup(key.trim(), password)
            .then((r) => done(r.token))
            .catch((err: unknown) => setError(message(err)))
            .finally(() => setBusy(false));
        }}
      >
        <TextField label={t.setupKey} type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} required minLength={16} data-testid="setup-key" />
        <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="setup-password" />
        <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="setup-confirm" />
        <Button type="submit" disabled={busy} data-testid="setup-submit">
          {t.setupSubmit}
        </Button>
      </form>
      <Footer>
        <Link href="/login" className="text-accent hover:underline">
          {t.toLogin}
        </Link>
      </Footer>
    </Frame>
  );
}
