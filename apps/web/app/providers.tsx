"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { AppProvider } from "@/lib/app-state";
import { I18nProvider } from "@/lib/i18n/context";
import { ThemeProvider } from "@/lib/theme";

export function Providers({ children }: { children: ReactNode }) {
  const demo = usePathname() === "/hamroh-demo";
  return (
    <ThemeProvider>
      <I18nProvider>
        {demo ? children : <AppProvider>{children}</AppProvider>}
      </I18nProvider>
    </ThemeProvider>
  );
}
