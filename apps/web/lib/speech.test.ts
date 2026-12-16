import { afterEach, describe, expect, it, vi } from "vitest";
import { toSpeakableText, watchSpeech } from "./speech";

describe("toSpeakableText", () => {
  it("removes Markdown, code, links and emoji so the reply sounds natural", () => {
    const markdown = [
      "## Reja",
      "- **Birinchi**: [sayt](https://example.com) oching",
      "1. `npm install` qiling",
      "```bash\nrm -rf /\n```",
      "Tayyor! 🎉",
    ].join("\n");
    expect(toSpeakableText(markdown)).toBe("Reja Birinchi: sayt oching npm install qiling Tayyor!");
  });

  it("removes underscore emphasis but keeps names with underscores", () => {
    expect(toSpeakableText("_Muhim_: ANTHROPIC_API_KEY ni yozing")).toBe("Muhim: ANTHROPIC_API_KEY ni yozing");
  });

  it("reads an act's official text aloud but skips other code", () => {
    const markdown = "Javob.\n\n```lexuz\n2. Quyidagilar belgilansin:\na) hokimliklar;\n```\n\n```js\nx()\n```";
    expect(toSpeakableText(markdown)).toBe("Javob. Quyidagilar belgilansin: a) hokimliklar;");
  });

  it("keeps plain sentences unchanged", () => {
    expect(toSpeakableText("Salom! Qalaysiz?")).toBe("Salom! Qalaysiz?");
  });
});

describe("watchSpeech", () => {
  afterEach(() => vi.unstubAllGlobals());

  function fakeRecognition() {
    const made: Array<{
      lang: string; continuous: boolean; interimResults: boolean;
      onresult: ((event: unknown) => void) | null; onerror: ((event: { error: string }) => void) | null; onend: (() => void) | null;
      abort: ReturnType<typeof vi.fn>;
    }> = [];
    class Recognition {
      lang = ""; continuous = false; interimResults = false;
      onresult = null; onerror = null; onend = null;
      abort = vi.fn();
      start() { made.push(this as never); }
      stop() {}
    }
    vi.stubGlobal("window", { SpeechRecognition: Recognition });
    return made;
  }

  it("listens continuously, passes partial words on and restarts after silence", () => {
    const made = fakeRecognition();
    const heard: string[] = [];
    const stop = watchSpeech("uz", (text) => heard.push(text));
    expect(made[0]).toMatchObject({ lang: "uz-UZ", continuous: true, interimResults: true });
    made[0]!.onresult?.({ resultIndex: 0, results: { length: 1, 0: { isFinal: false, length: 1, 0: { transcript: " to'xta " } } } });
    expect(heard).toEqual(["to'xta"]);
    made[0]!.onerror?.({ error: "no-speech" });
    made[0]!.onend?.();
    expect(made).toHaveLength(2); // silence ended the session: it listens again
    stop();
    expect(made[1]!.abort).toHaveBeenCalled();
    made[1]!.onend?.();
    expect(made).toHaveLength(2); // stopped: no restart
  });

  it("gives up when the microphone is refused or missing", () => {
    const made = fakeRecognition();
    watchSpeech("ru", () => undefined);
    expect(made[0]!.lang).toBe("ru-RU");
    made[0]!.onerror?.({ error: "not-allowed" });
    made[0]!.onend?.();
    expect(made).toHaveLength(1);
  });

  it("does nothing where the browser has no speech recognition", () => {
    vi.stubGlobal("window", {});
    expect(() => watchSpeech("uz", () => undefined)()).not.toThrow();
  });
});
