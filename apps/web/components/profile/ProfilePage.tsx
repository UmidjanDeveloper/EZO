"use client";

import { Button, Card, TextField } from "@ezo/ui";
import { BadgeCheck, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { initials, shrinkPhoto, useAvatarUrl } from "@/lib/avatar";
import { useI18n } from "@/lib/i18n/context";

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

function Notice({ ok, text }: { ok: boolean; text: string | null }) {
  if (!text) return null;
  return (
    <p className={ok ? "text-sm text-success" : "text-sm text-danger"} role={ok ? "status" : "alert"}>
      {text}
    </p>
  );
}

/** /profile: "Mening profilim" — name, photo and password of the signed-in person. */
export function ProfilePage() {
  const { m } = useI18n();
  const t = m.auth;
  const { me, role, updateMe } = useApp();
  const avatar = useAvatarUrl(me);
  const fileInput = useRef<HTMLInputElement>(null);

  const [first, setFirst] = useState<string | null>(null);
  const [last, setLast] = useState<string | null>(null);
  const [nameNote, setNameNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [photoNote, setPhotoNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [passNote, setPassNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<"name" | "photo" | "password" | null>(null);

  if (!me) return null;
  const firstValue = first ?? me.first_name ?? me.display_name.split(" ")[0] ?? "";
  const lastValue = last ?? me.last_name ?? me.display_name.split(" ").slice(1).join(" ");

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-4 p-4" data-testid="profile-page">
      <h1 className="text-2xl font-semibold">{t.myProfile}</h1>

      <Card className="flex items-center gap-4 p-5">
        {avatar ? (
          // eslint-disable-next-line @next/next/no-img-element -- a local object URL, not a remote image
          <img src={avatar} alt="" className="h-20 w-20 rounded-full object-cover" data-testid="profile-avatar" />
        ) : (
          <div className="flex h-20 w-20 items-center justify-center rounded-full bg-surface-2 text-2xl font-semibold text-ink-muted">
            {initials(me)}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <p className="truncate text-lg font-medium">{me.display_name}</p>
          <p className="truncate text-sm text-ink-muted">{me.email}</p>
          <p className="mt-1 flex items-center gap-2 text-xs text-ink-faint">
            <span>{t.roles[role]}</span>
            {me.email_verified ? (
              <span className="flex items-center gap-1 text-success">
                <BadgeCheck size={14} /> {t.emailVerified}
              </span>
            ) : null}
          </p>
        </div>
      </Card>

      <Card className="flex flex-col gap-3 p-5">
        <h2 className="font-medium">{t.photo}</h2>
        <div className="flex flex-wrap gap-2">
          <input
            ref={fileInput}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            data-testid="profile-photo-input"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setBusy("photo");
              setPhotoNote(null);
              shrinkPhoto(file)
                .then(({ blob, filename }) => api.uploadAvatar(blob, filename))
                .then((user) => {
                  updateMe(user);
                  setPhotoNote({ ok: true, text: t.saved });
                })
                .catch((err: unknown) => setPhotoNote({ ok: false, text: message(err) }))
                .finally(() => setBusy(null));
            }}
          />
          <Button type="button" disabled={busy === "photo"} onClick={() => fileInput.current?.click()} data-testid="profile-photo-choose">
            {t.changePhoto}
          </Button>
          {me.avatar_updated_at ? (
            <Button
              type="button"
              variant="ghost"
              disabled={busy === "photo"}
              onClick={() => {
                setBusy("photo");
                api
                  .deleteAvatar()
                  .then(updateMe)
                  .catch((err: unknown) => setPhotoNote({ ok: false, text: message(err) }))
                  .finally(() => setBusy(null));
              }}
            >
              {t.removePhoto}
            </Button>
          ) : null}
        </div>
        <Notice ok={photoNote?.ok ?? true} text={photoNote?.text ?? null} />
      </Card>

      <Card className="p-5">
        <h2 className="mb-3 font-medium">{t.profileName}</h2>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setBusy("name");
            setNameNote(null);
            api
              .updateProfile({ first_name: firstValue.trim(), last_name: lastValue.trim() })
              .then((user) => {
                updateMe(user);
                setFirst(null);
                setLast(null);
                setNameNote({ ok: true, text: t.saved });
              })
              .catch((err: unknown) => setNameNote({ ok: false, text: message(err) }))
              .finally(() => setBusy(null));
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={t.firstName} autoComplete="given-name" value={firstValue} onChange={(e) => setFirst(e.target.value)} required maxLength={100} data-testid="profile-first" />
            <TextField label={t.lastName} autoComplete="family-name" value={lastValue} onChange={(e) => setLast(e.target.value)} maxLength={100} data-testid="profile-last" />
          </div>
          <div>
            <Button type="submit" disabled={busy === "name"} data-testid="profile-save-name">
              {t.save}
            </Button>
          </div>
          <Notice ok={nameNote?.ok ?? true} text={nameNote?.text ?? null} />
        </form>
      </Card>

      <Card className="p-5">
        <h2 className="mb-3 font-medium">{t.passwordSection}</h2>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (next !== confirm) {
              setPassNote({ ok: false, text: t.mismatch });
              return;
            }
            setBusy("password");
            setPassNote(null);
            api
              .changePassword(current, next)
              .then(() => {
                setCurrent("");
                setNext("");
                setConfirm("");
                setPassNote({ ok: true, text: t.passwordChanged });
              })
              .catch((err: unknown) => setPassNote({ ok: false, text: message(err) }))
              .finally(() => setBusy(null));
          }}
        >
          <TextField label={t.currentPassword} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required data-testid="profile-current" />
          <TextField label={t.newPassword} type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required minLength={8} data-testid="profile-new" />
          <TextField label={t.confirm} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required minLength={8} data-testid="profile-confirm" />
          <div>
            <Button type="submit" disabled={busy === "password"} data-testid="profile-save-password">
              {t.changePassword}
            </Button>
          </div>
          <Notice ok={passNote?.ok ?? true} text={passNote?.text ?? null} />
        </form>
      </Card>

      {role === "hokim" ? (
        <Link href="/admin" className="flex items-center gap-2 text-sm text-accent hover:underline" data-testid="profile-staff">
          <ShieldCheck size={16} /> {m.nav.admin}
        </Link>
      ) : null}
    </div>
  );
}
