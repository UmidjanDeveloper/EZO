"use client";

import type { User } from "@ezo/shared";
import { useEffect, useState } from "react";
import { api } from "./api";

/** The signed-in person's photo as an object URL (token auth cannot go in an <img src>). */
export function useAvatarUrl(me: User | null): string | null {
  const stamp = me?.avatar_updated_at ?? null;
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let made: string | null = null;
    let cancelled = false;
    if (stamp) {
      api
        .avatar()
        .then((blob) => {
          if (cancelled) return;
          made = URL.createObjectURL(blob);
          setUrl(made);
        })
        .catch(() => {
          if (!cancelled) setUrl(null);
        });
    } else {
      void Promise.resolve().then(() => {
        if (!cancelled) setUrl(null);
      });
    }
    return () => {
      cancelled = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [stamp]);
  return url;
}

/** Initials for the round placeholder when there is no photo. */
export function initials(me: Pick<User, "display_name" | "first_name" | "last_name"> | null): string {
  if (!me) return "?";
  const first = me.first_name?.trim() || me.display_name.trim().split(/\s+/)[0] || "";
  const last = me.last_name?.trim() || me.display_name.trim().split(/\s+/)[1] || "";
  return ((first[0] ?? "") + (last[0] ?? "")).toUpperCase() || "?";
}

export const AVATAR_SIZE = 256;

/**
 * Square-crop and shrink a chosen photo to 256×256 JPEG in the browser, so uploads stay
 * small (the API accepts up to 512 KB). Falls back to the original file if the browser
 * cannot decode it here; the API still checks the real type.
 */
export async function shrinkPhoto(file: File): Promise<{ blob: Blob; filename: string }> {
  try {
    const bitmap = await createImageBitmap(file);
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = AVATAR_SIZE;
    canvas.height = AVATAR_SIZE;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no canvas");
    ctx.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, AVATAR_SIZE, AVATAR_SIZE);
    bitmap.close();
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.88));
    if (!blob) throw new Error("no blob");
    return { blob, filename: "avatar.jpg" };
  } catch {
    return { blob: file, filename: file.name || "avatar" };
  }
}
