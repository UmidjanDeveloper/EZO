"use client";

import { useEffect, useRef } from "react";

export function SignInArt() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    let active = true;
    let dispose: (() => void) | undefined;
    void import("./sign-in-scene").then(({ mountSignInScene }) => {
      if (active) dispose = mountSignInScene(canvas);
    }).catch(() => {
      // The gradient on the artwork panel covers browsers without WebGL.
    });
    return () => {
      active = false;
      dispose?.();
    };
  }, []);

  return (
    <div aria-hidden="true" className="relative h-40 shrink-0 sm:h-52 md:h-[18.5rem]">
      <div className="absolute inset-x-[14%] bottom-[12%] h-[10%] rounded-[50%] bg-[#1f5c64]/25 blur-xl" />
      <canvas ref={ref} className="peer absolute inset-0 size-full" />
      <div className="pointer-events-none absolute left-1/2 top-1/2 size-24 -translate-x-1/2 -translate-y-1/2 rotate-[32deg] rounded-[36%] bg-[conic-gradient(from_40deg,#134c52,#9edccd,#407b80,#c1ecdd,#134c52)] shadow-[0_14px_38px_#102c3077] peer-data-[rendered=true]:hidden" />
    </div>
  );
}
