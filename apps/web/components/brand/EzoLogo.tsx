import Image from "next/image";
import { cn } from "@ezo/ui";
import mark from "./ezo-mark.png";

/**
 * EZO's logo mark (the glowing head in a hexagon). `busy` adds a soft pulse while EZO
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
      <Image src={mark} alt="EZO" width={size} height={size} priority={size >= 30} />
    </span>
  );
}
