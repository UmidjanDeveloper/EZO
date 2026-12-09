import { describe, expect, it } from "vitest";
import { initials } from "./avatar";

describe("profile initials", () => {
  it("uses the first and last name when given", () => {
    expect(initials({ display_name: "x", first_name: "jasur", last_name: "Karimov" })).toBe("JK");
  });

  it("falls back to the display name, then to a question mark", () => {
    expect(initials({ display_name: "Dilnoza Aliyeva" })).toBe("DA");
    expect(initials({ display_name: "Owner" })).toBe("O");
    expect(initials(null)).toBe("?");
  });
});
