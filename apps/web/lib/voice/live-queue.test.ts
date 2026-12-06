import { expect, it } from "vitest";
import { LiveQueue } from "./live-queue";

it("serializes tools and reports so only the first turn creates a conversation", async () => {
  const queue = new LiveQueue();
  let conversation: string | null = null;
  let created = 0;
  const ids: string[] = [];
  const work = async () => {
    if (!conversation) { await Promise.resolve(); conversation = `chat-${++created}`; }
    ids.push(conversation);
  };
  await Promise.all([queue.run(work), queue.run(work), queue.run(work)]);
  expect(created).toBe(1);
  expect(ids).toEqual(["chat-1", "chat-1", "chat-1"]);
});

it("does not poison later turns after a failed save", async () => {
  const queue = new LiveQueue();
  await expect(queue.run(async () => { throw new Error("offline"); })).rejects.toThrow("offline");
  await expect(queue.run(async () => "saved")).resolves.toBe("saved");
});
