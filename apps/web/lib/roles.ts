import type { UserRole } from "@ezo/shared";

/** Pages that work without signing in (the shell shows them without the side menu). */
export const PUBLIC_PATHS = ["/login", "/signup", "/setup", "/join"] as const;

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

/**
 * What each role sees in the menu. Only a convenience: the API checks the role on
 * every request, so a hidden page opened by its address still gets "forbidden".
 * - Admin: everything.
 * - Hokim: everything but the technical tools (skills, JARVIS device control).
 * - Xodim (employee): the everyday tools — chat, presentations, office, knowledge,
 *   decisions, chancery, schedule — without management pages.
 */
const HIDDEN: Record<UserRole, readonly string[]> = {
  super_admin: [],
  hokim: ["/skills", "/jarvis"],
  user: ["/projects", "/district", "/skills", "/jarvis", "/admin"],
};

export function canSee(role: UserRole, href: string): boolean {
  return !HIDDEN[role].some((path) => href === path || href.startsWith(`${path}/`));
}
