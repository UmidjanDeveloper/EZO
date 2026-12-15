import type { UserRole } from "@ezo/shared";

/** Pages that work without signing in (the shell shows them without the side menu). */
export const PUBLIC_PATHS = ["/login", "/signup", "/setup", "/join", "/verify", "/forgot", "/reset"] as const;

export function isPublicPath(pathname: string): boolean {
  return pathname === "/hamroh-demo" || PUBLIC_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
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
  hokim: ["/skills", "/jarvis", "/doctor"],
  user: ["/projects", "/district", "/twin", "/skills", "/jarvis", "/admin", "/doctor"],
};

export function canSee(role: UserRole, href: string): boolean {
  return !HIDDEN[role].some((path) => href === path || href.startsWith(`${path}/`));
}

/**
 * The row of tool icons at the bottom of the side menu. The hokim works through the
 * conversation with Hamroh (every feature is reachable by asking), so the row is hidden;
 * staff approval stays reachable from "Mening profilim".
 */
export function showsToolBar(role: UserRole): boolean {
  return role !== "hokim";
}
