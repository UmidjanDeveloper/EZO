"use client";

import { motion } from "framer-motion";
import { useI18n } from "@/lib/i18n/context";
import { EzoHumanoid } from "../robot/EzoHumanoid";

export function EmptyState({ onPick }: { onPick: (text: string) => void }) {
  const { m } = useI18n();
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-4 py-4 text-center sm:py-8">
      <motion.div initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.6 }}>
        <EzoHumanoid
          state="idle"
          framing="bust"
          style="holographic"
          className="relative h-[min(340px,28vh)] w-[min(560px,88vw)] sm:h-[min(360px,40vh)] [mask-image:linear-gradient(to_bottom,black_75%,transparent)]"
        />
      </motion.div>
      <motion.h1
        className="mt-2 text-xl font-semibold sm:mt-4 sm:text-3xl"
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.15, duration: 0.5 }}
      >
        {m.chat.greeting}
      </motion.h1>
      <motion.p
        className="mt-1.5 max-w-md text-[13px] text-ink-muted sm:mt-2 sm:text-sm"
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.25, duration: 0.5 }}
      >
        {m.chat.emptySubtitle}
      </motion.p>
      <div className="mt-4 flex max-w-2xl flex-wrap justify-center gap-1.5 sm:mt-6 sm:gap-2">
        {m.chat.suggestions.map((suggestion, index) => (
          <motion.button
            key={suggestion}
            type="button"
            onClick={() => onPick(suggestion)}
            className="rounded-full border border-line bg-surface px-3 py-1.5 text-[13px] text-ink-muted sm:px-4 sm:py-2 sm:text-sm transition-colors hover:border-accent/50 hover:text-ink"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.35 + index * 0.05 }}
          >
            {suggestion}
          </motion.button>
        ))}
      </div>
    </div>
  );
}
