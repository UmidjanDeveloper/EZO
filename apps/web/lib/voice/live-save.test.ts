import { ApiError } from "@ezo/shared";
import { expect, it } from "vitest";
import { saveErrorKind, saveWithRetry, transientSaveError } from "./live-core";

it("retries a save once when the server was busy", async () => {
  let calls = 0;
  const result = await saveWithRetry(async () => {
    calls += 1;
    if (calls === 1) throw new ApiError(500, "internal_error", "busy");
    return "saved";
  }, () => true, 0);
  expect(result).toBe("saved");
  expect(calls).toBe(2);
});

it("does not retry a refusal or an ended session", async () => {
  let calls = 0;
  const refused = () => { calls += 1; return Promise.reject(new ApiError(404, "conversation_not_found", "Not found.")); };
  await expect(saveWithRetry(refused, () => true, 0)).rejects.toThrow("Not found.");
  expect(calls).toBe(1);
  const busy = () => { calls += 1; return Promise.reject(new ApiError(503, "busy", "busy")); };
  await expect(saveWithRetry(busy, () => false, 0)).rejects.toThrow("busy");
  expect(calls).toBe(2);
});

it("names only the kind of a failure", () => {
  expect(saveErrorKind(new ApiError(500, "x", "secret detail"))).toBe("HTTP 500");
  expect(saveErrorKind(new TypeError("Failed to fetch"))).toBe("network");
  expect(saveErrorKind(new Error("other"))).toBe("error");
  expect(transientSaveError(new ApiError(429, "rate", "slow down"))).toBe(true);
  expect(transientSaveError(new ApiError(401, "auth", "no"))).toBe(false);
});
