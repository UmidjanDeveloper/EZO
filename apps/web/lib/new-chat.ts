/** "New chat" while the chat screen is already at "/" (its first reply still on the
 * way): the path does not change, so the screen is told to start fresh. */
export const NEW_CHAT_EVENT = "ezo:new-chat";

export function announceNewChat(): void {
  window.dispatchEvent(new Event(NEW_CHAT_EVENT));
}
