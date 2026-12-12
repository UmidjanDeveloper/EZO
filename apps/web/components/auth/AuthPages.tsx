"use client";

import { Button, Card, TextField } from "@ezo/ui";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, storedToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import { EzoLogo, HamrohLogo } from "../brand/EzoLogo";
import { SignInArt } from "./SignInArt";

function Frame({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 p-4">
      <HamrohLogo size={168} />
      <Card className="w-full max-w-md p-6">
        <h1 className="mb-3 text-xl font-semibold">{title}</h1>
        {children}
      </Card>
    </div>
  );
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

function OtpField({value,set}:{value:string;set:(v:string)=>void}) {
  return <TextField label="Authenticator · TOTP" inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="[0-9]{6}" value={value} onChange={e=>set(e.target.value)} />;
}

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
  const [otp,setOtp] = useState("");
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
              .acceptInvite(code, password, otp || undefined)
              .then((r) => done(r.token))
              .catch((err: unknown) => setError(message(err)))
              .finally(() => setBusy(false));
          }}
        >
          <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="join-password" />
        <details><summary className="cursor-pointer text-sm text-ink-muted">2FA · Authenticator</summary><OtpField value={otp} set={setOtp}/></details>
          <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="join-confirm" />
          <Button type="submit" disabled={busy} data-testid="join-submit">
            {t.join}
          </Button>
        </form>
      ) : null}
    </Frame>
  );
}

function SignInLayout({ title, children }: { title: string; children: React.ReactNode }) {
  const { m } = useI18n();
  return (
    <div className="flex min-h-full flex-col">
      <main className="grid w-full flex-1 place-items-center px-4 py-6 sm:px-8 sm:py-10">
        <div className="grid w-full max-w-[940px] gap-3 rounded-[1.55rem] border border-line bg-surface p-2 shadow-[0_20px_70px_-35px_#173a4866] md:grid-cols-[1.08fr_1fr] md:p-3">
          <header className="relative isolate flex flex-col justify-between overflow-hidden rounded-[1.15rem] bg-[#103638] px-5 pb-5 pt-4 text-[#edf7f1] sm:px-8 md:min-h-[29rem] md:pb-8 md:pt-7">
            <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_52%_52%,#287b74_0%,#164d50_41%,#102c30_82%)]" />
            <div className="flex items-center gap-2.5">
              <span aria-hidden="true"><EzoLogo size={32} /></span>
              <span className="text-lg font-semibold tracking-tight">Hamroh</span>
            </div>
            <SignInArt />
            <p className="max-w-[23ch] text-lg font-medium leading-tight tracking-tight sm:text-xl md:text-[1.7rem]">
              {m.auth.workspaceLead}
            </p>
          </header>
          <section aria-labelledby="hamroh-login-title" className="flex flex-col justify-center px-4 py-5 sm:px-8 md:px-9">
            <h1 id="hamroh-login-title" className="mb-6 text-2xl font-semibold tracking-tight text-ink">{title}</h1>
            {children}
          </section>
        </div>
      </main>
      <footer className="px-4 pb-[max(1.25rem,env(safe-area-inset-bottom))] text-center text-xs font-medium text-ink-muted">
        made by Umidjon Zoxiddinovich
      </footer>
    </div>
  );
}

/** /login: everyone (admin, hokim, xodim) signs in with email and password. */
export function LoginPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [email, setEmail] = useState("");
  const [otp,setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <SignInLayout title={t.loginTitle}>
      {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          api
            .login(email, password, otp || undefined)
            .then((r) => done(r.token))
            .catch((err: unknown) => setError(message(err)))
            .finally(() => setBusy(false));
        }}
      >
        <TextField label={t.email} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required className="h-11 bg-bg" data-testid="login-email" />
        <TextField label={t.loginPassword} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required className="h-11 bg-bg" data-testid="login-password" />
        <details><summary className="cursor-pointer text-sm text-ink-muted">2FA · Authenticator</summary><OtpField value={otp} set={setOtp}/></details>
        <button
          type="submit"
          disabled={busy}
          data-testid="login-submit"
          className="relative mt-1 grid min-h-11 place-items-center rounded-xl bg-[#173654] px-10 text-sm font-semibold text-white transition-colors hover:bg-[#244b72] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#466e99] disabled:cursor-wait disabled:opacity-70"
        >
          {t.login}
          <ArrowRight aria-hidden="true" className="absolute right-4 size-4" />
        </button>
      </form>
      <Footer>
        <p>
          {t.noAccount}{" "}
          <Link href="/signup" className="font-medium text-accent hover:underline" data-testid="to-signup">
            {t.toSignup}
          </Link>
        </p>
        <Link href="/forgot" className="text-accent hover:underline" data-testid="to-forgot">
          {t.forgot}
        </Link>
      </Footer>
    </SignInLayout>
  );
}

/**
 * /signup: an employee registers with their own email and password. With account emails
 * set up, a confirmation link goes to that address; otherwise the admin or the hokim approves.
 */
export function SignupPage() {
  const { m, f } = useI18n();
  const t = m.auth;
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [position, setPosition] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<"pending" | "verify_email" | null>(null);
  return (
    <Frame title={t.signupTitle}>
      {sent ? (
        <p className="text-sm" role="status" data-testid="signup-done">
          {sent === "verify_email" ? f(t.signupEmailSent, { email: email.trim() }) : t.signupDone}
        </p>
      ) : (
        <>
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
                .signup({
                  email: email.trim(),
                  first_name: first.trim(),
                  last_name: last.trim() || undefined,
                  password,
                  position: position.trim() || undefined,
                })
                .then((r) => setSent(r.status))
                .catch((err: unknown) => setError(message(err)))
                .finally(() => setBusy(false));
            }}
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <TextField label={t.firstName} autoComplete="given-name" value={first} onChange={(e) => setFirst(e.target.value)} required maxLength={100} data-testid="signup-first" />
              <TextField label={t.lastName} autoComplete="family-name" value={last} onChange={(e) => setLast(e.target.value)} required maxLength={100} data-testid="signup-last" />
            </div>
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

/** The one-time code from an emailed link (?code=…), then dropped from the address bar. */
function useLinkCode(): string | null {
  const [code, setCode] = useState<string | null>(null);
  useEffect(() => {
    const found = new URLSearchParams(window.location.search).get("code") ?? "";
    if (found) window.history.replaceState(null, "", window.location.pathname);
    void Promise.resolve().then(() => setCode(found));
  }, []);
  return code;
}

/** /verify?code=…: the confirmation link from the sign-up email. */
export function VerifyPage() {
  const { m } = useI18n();
  const t = m.auth;
  const code = useLinkCode();
  const [otp,setOtp] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!code) return;
    api
      .verifyEmail(code)
      .then((r) => done(r.token))
      .catch((err: unknown) => setError(message(err)));
  }, [code]);
  return (
    <Frame title={t.verifyTitle}>
      {code === "" ? <p className="text-sm text-danger">{t.noCode}</p> : null}
      {code && !error ? (
        <p className="text-sm text-ink-muted" role="status">
          {t.verifying}
        </p>
      ) : null}
      {error ? (
        <p className="text-sm text-danger" role="alert" data-testid="verify-error">
          {error}
        </p>
      ) : null}
      {code && error && <form onSubmit={e=>{e.preventDefault(); void api.verifyEmail(code,otp).then(r=>done(r.token)).catch(err=>setError(message(err)))}}>
        <OtpField value={otp} set={setOtp}/><button type="submit">{t.login}</button>
      </form>}
      <Footer>
        <Link href="/login" className="text-accent hover:underline">
          {t.toLogin}
        </Link>
      </Footer>
    </Frame>
  );
}

/** /forgot: ask for a password reset link by email. */
export function ForgotPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <Frame title={t.forgotTitle}>
      {sent ? (
        <p className="text-sm" role="status" data-testid="forgot-done">
          {t.forgotSent}
        </p>
      ) : (
        <>
          <p className="mb-4 text-sm text-ink-muted">{t.forgotLead}</p>
          {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              setBusy(true);
              setError(null);
              api
                .forgotPassword(email.trim())
                .then(() => setSent(true))
                .catch((err: unknown) => setError(message(err)))
                .finally(() => setBusy(false));
            }}
          >
            <TextField label={t.email} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required data-testid="forgot-email" />
            <Button type="submit" disabled={busy} data-testid="forgot-submit">
              {t.forgotSend}
            </Button>
          </form>
        </>
      )}
      <Footer>
        <Link href="/login" className="text-accent hover:underline">
          {t.toLogin}
        </Link>
      </Footer>
    </Frame>
  );
}

/** /reset?code=…: a new password from the emailed link. */
export function ResetPage() {
  const { m } = useI18n();
  const t = m.auth;
  const code = useLinkCode();
  const [otp,setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Frame title={t.resetTitle}>
      {code === "" ? <p className="text-sm text-danger">{t.noCode}</p> : null}
      {error ? <p className="mb-3 text-sm text-danger" role="alert">{error}</p> : null}
      {code ? (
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
              .resetPassword(code, password, otp || undefined)
              .then((r) => done(r.token))
              .catch((err: unknown) => setError(message(err)))
              .finally(() => setBusy(false));
          }}
        >
          <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="reset-password" />
        <details><summary className="cursor-pointer text-sm text-ink-muted">2FA · Authenticator</summary><OtpField value={otp} set={setOtp}/></details>
          <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="reset-confirm" />
          <Button type="submit" disabled={busy} data-testid="reset-submit">
            {t.resetSubmit}
          </Button>
        </form>
      ) : null}
      <Footer>
        <Link href="/forgot" className="text-accent hover:underline">
          {t.forgotTitle}
        </Link>
      </Footer>
    </Frame>
  );
}

/** /setup: the administrator sets their password once with the installation key. */
export function SetupPage() {
  const { m } = useI18n();
  const t = m.auth;
  const [key, setKey] = useState("");
  const [otp,setOtp] = useState("");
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
            .ownerSetup(key.trim(), password, otp || undefined)
            .then((r) => done(r.token))
            .catch((err: unknown) => setError(message(err)))
            .finally(() => setBusy(false));
        }}
      >
        <TextField label={t.setupKey} type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} required minLength={16} data-testid="setup-key" />
        <TextField label={t.password} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} data-testid="setup-password" />
        <details><summary className="cursor-pointer text-sm text-ink-muted">2FA · Authenticator</summary><OtpField value={otp} set={setOtp}/></details>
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
