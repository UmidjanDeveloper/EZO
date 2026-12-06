/** Tools and transcript reports share a lane, including the first conversation creation. */
export class LiveQueue {
  private pending: Promise<unknown> = Promise.resolve();

  run<T>(operation: () => Promise<T>): Promise<T> {
    const result = this.pending.then(operation);
    // A failed save is reported to the caller but never poisons later turns.
    this.pending = result.catch(() => undefined);
    return result;
  }
}
