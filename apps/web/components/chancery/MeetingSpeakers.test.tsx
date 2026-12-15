import type { MeetingTranscript } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { dictionaries } from "@/lib/i18n/messages";
import { defaultName, meetingNotes, SpeakerBoard, timeline } from "./MeetingSpeakers";

const texts = dictionaries.uz.recall.meeting;

const diarized: MeetingTranscript = {
  diarized: true,
  language: "uz",
  provider: "elevenlabs",
  segments: [
    { speaker: "speaker_0", text: "Gaz masalasi qanday?", start: 0, end: 4 },
    { speaker: "speaker_1", text: "Juma kunigacha quvur tortiladi.", start: 4, end: 10 },
    { speaker: "speaker_0", text: "Yaxshi, nazoratda.", start: 10, end: 12 },
  ],
  speakers: [
    { id: "speaker_1", turns: 1, words: 4, seconds: 6, share: 0.5 },
    { id: "speaker_0", turns: 2, words: 5, seconds: 6, share: 0.5 },
  ],
};

describe("meeting speakers", () => {
  it("numbers diarizer speakers from one and keeps real names", () => {
    expect(defaultName("speaker_0", texts)).toBe("Spiker 1");
    expect(defaultName("SPEAKER_01", texts)).toBe("Spiker 2");
    expect(defaultName("Hokim", texts)).toBe("Hokim");
  });

  it("writes minutes with the names the user gave and a participants line", () => {
    const notes = meetingNotes(diarized.segments, diarized.speakers, { speaker_0: "Hokim", speaker_1: " Gaz  bo‘limi " }, texts);
    expect(notes.split("\n")).toEqual([
      "Gaz bo‘limi (50%), Hokim (50%)",
      "",
      "Hokim: Gaz masalasi qanday?",
      "Gaz bo‘limi: Juma kunigacha quvur tortiladi.",
      "Hokim: Yaxshi, nazoratda.",
    ]);
  });

  it("joins consecutive turns of one speaker and caps the length", () => {
    const segments = [
      { speaker: "A", text: "bir", start: 0, end: 0 },
      { speaker: "A", text: "ikki", start: 0, end: 0 },
    ];
    expect(meetingNotes(segments, [{ id: "A", turns: 2, words: 2, seconds: 0, share: 1 }], {}, texts)).toBe("A: bir ikki");
    const long = [{ speaker: "A", text: "x".repeat(40000), start: 0, end: 0 }];
    expect(meetingNotes(long, [], {}, texts).length).toBe(30000);
  });

  it("lays the timeline out by time, or by words when there are no timestamps", () => {
    const byTime = timeline(diarized.segments);
    expect(byTime.map((b) => Math.round(b.left))).toEqual([0, 33, 83]);
    expect(Math.round(byTime[1].width)).toBe(50);
    const byWords = timeline([
      { speaker: "A", text: "bir ikki uch", start: 0, end: 0 },
      { speaker: "B", text: "to‘rt", start: 0, end: 0 },
    ]);
    expect(byWords.map((b) => b.left)).toEqual([0, 75]);
    expect(byWords.map((b) => b.width)).toEqual([75, 25]);
  });

  it("shows every speaker with share, the timeline and the coloured transcript", () => {
    const html = renderToStaticMarkup(<SpeakerBoard transcript={diarized} names={{ speaker_0: "Hokim" }} texts={texts} rename={() => undefined} />);
    expect(html.match(/data-testid="speaker-card"/g)).toHaveLength(2);
    expect(html).toContain("50% · 4 so‘z");
    expect(html).toContain("Hokim");
    expect(html).toContain('placeholder="Spiker 2"');
    expect(html).toContain("0:10");
    expect(html).not.toContain(texts.notDiarized);
  });

  it("says plainly when the provider could not tell voices apart", () => {
    const flat = { ...diarized, diarized: false, speakers: [{ id: "speaker_0", turns: 1, words: 3, seconds: 0, share: 1 }] };
    const html = renderToStaticMarkup(<SpeakerBoard transcript={flat} names={{}} texts={texts} rename={() => undefined} />);
    expect(html).toContain(texts.notDiarized);
  });
});
