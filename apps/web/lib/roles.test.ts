import { describe, expect, it } from "vitest";
import { canSee, isPublicPath } from "./roles";

describe("role menus", () => {
  it("shows the admin everything", () => {
    for (const href of ["/admin", "/skills", "/jarvis", "/projects", "/district"]) expect(canSee("super_admin", href)).toBe(true);
  });

  it("keeps technical tools away from the hokim but lets them manage staff", () => {
    expect(canSee("hokim", "/admin")).toBe(true);
    expect(canSee("hokim", "/projects")).toBe(true);
    expect(canSee("hokim", "/skills")).toBe(false);
    expect(canSee("hokim", "/jarvis")).toBe(false);
  });

  it("gives employees the everyday tools only", () => {
    for (const href of ["/presentations", "/office", "/knowledge", "/decisions", "/chancery", "/schedule", "/student"])
      expect(canSee("user", href)).toBe(true);
    for (const href of ["/admin", "/projects", "/district", "/skills", "/jarvis"]) expect(canSee("user", href)).toBe(false);
  });

  it("knows which pages need no sign-in", () => {
    expect(isPublicPath("/login")).toBe(true);
    expect(isPublicPath("/signup")).toBe(true);
    expect(isPublicPath("/setup")).toBe(true);
    expect(isPublicPath("/join")).toBe(true);
    expect(isPublicPath("/")).toBe(false);
    expect(isPublicPath("/settings")).toBe(false);
    expect(isPublicPath("/loginx")).toBe(false);
  });
});
