/** Gemini transcript → bounded ElevenLabs phrases. Audio identity never falls back. */
export class HybridSpeech<T> {
  private buffer = "";
  private count = 0;
  private parts = 0;
  private epoch = 0;
  private requests = 0;
  private pending: Promise<void> = Promise.resolve();
  private controller = new AbortController();
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly options: {
    synthesize(text: string, signal: AbortSignal): Promise<T>;
    play(audio: T): void;
    error(error: unknown): void;
    idle(): void;
  }) {}

  get busy() { return this.requests > 0 || this.buffer.trim().length > 0; }

  begin() { clearTimeout(this.timer); this.buffer = ""; this.count = 0; this.parts = 0; }

  append(delta: string) {
    this.buffer += delta;
    this.take(false);
    clearTimeout(this.timer);
    // Don't wait for the whole answer if the transcript has no sentence punctuation.
    this.timer = setTimeout(() => { if (this.buffer.length >= 60) this.take(true); }, 350);
  }

  finish() { clearTimeout(this.timer); this.take(true); }

  cancel() {
    this.epoch++;
    clearTimeout(this.timer);
    this.controller.abort();
    this.controller = new AbortController();
    this.buffer = ""; this.count = 0; this.parts = 0; this.requests = 0;
    this.pending = Promise.resolve();
  }

  private take(final: boolean) {
    while (this.buffer.trim()) {
      const text = this.buffer;
      let end = -1;
      for (let i = 0; i < Math.min(text.length, 240); i++) {
        const sentence = /[.!?…]/.test(text[i]) && !(text[i] === "." && /\d/.test(text[i - 1] ?? ""));
        if (sentence && (i + 1 === text.length || /\s/.test(text[i + 1])) && (i >= 23 || (final && i + 1 === text.length))) { end = i + 1; break; }
      }
      if (end < 0 && text.length >= 240) end = text.lastIndexOf(" ", 240) > 0 ? text.lastIndexOf(" ", 240) : 240;
      if (end < 0 && final) end = Math.min(text.length, 240);
      if (end < 0) break;
      const phrase = text.slice(0, end).trim();
      this.buffer = text.slice(end);
      if (!phrase) continue;
      this.count += phrase.length;
      if (this.count > 4000 || ++this.parts > 24) {
        this.cancel(); this.options.error(new Error("Live speech reply exceeded its text limit.")); return;
      }
      this.enqueue(phrase);
    }
  }

  private enqueue(text: string) {
    const epoch = this.epoch;
    const signal = this.controller.signal;
    this.requests++;
    this.pending = this.pending.then(async () => {
      if (epoch !== this.epoch) return;
      try {
        const audio = await this.options.synthesize(text, signal);
        if (epoch === this.epoch && !signal.aborted) this.options.play(audio);
      } catch (error) {
        if (epoch === this.epoch && !signal.aborted) {
          this.cancel(); this.options.error(error);
        }
      } finally {
        if (epoch === this.epoch && --this.requests === 0 && !this.buffer.trim()) this.options.idle();
      }
    });
  }
}
