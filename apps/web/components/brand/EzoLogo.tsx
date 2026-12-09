import Image from "next/image";
import { cn } from "@ezo/ui";

/**
 * Hamroh's logo mark (the ceramic head in a circuit hexagon). `busy` adds a soft pulse while Hamroh
 * is thinking or answering, so the mark next to a reply still shows that it is working.
 */
export function EzoLogo({ size = 32, busy = false, className }: { size?: number; busy?: boolean; className?: string }) {
  return (
    <span
      className={cn(
        "relative inline-flex shrink-0 overflow-hidden rounded-[22%] ring-1 ring-white/10",
        busy && "animate-pulse shadow-[0_0_14px_rgba(56,189,248,0.55)]",
        className,
      )}
      style={{ width: size, height: size }}
      data-testid="ezo-logo"
      data-busy={busy ? "true" : "false"}
    >
      <Image src="/brand/hamroh-mark.png" alt="Hamroh" width={size} height={size} priority={size >= 30} />
    </span>
  );
}

/** The owner's full Hamroh logo: the mark above the HAMROH wordmark, for sign-in and welcome screens. */
export function HamrohLogo({ size = 160, className }: { size?: number; className?: string }) {
  return (
    <span
      className={cn("relative inline-flex shrink-0 overflow-hidden rounded-[18%] ring-1 ring-white/10", className)}
      style={{ width: size, height: size }}
      data-testid="hamroh-logo"
    >
      <Image src="/brand/hamroh-logo.png" alt="Hamroh" width={size} height={size} priority />
    </span>
  );
}
