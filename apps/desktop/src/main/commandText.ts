// ASR often spells the final consonant of Hamroh as q or x.
export const WAKE = /^(?:[hx]amro[hxq]?(?:jon)?|[ҳх]амро[ҳхқ]?(?:жон)?)[,\s!:.—-]+/iu;
export function stripWake(raw: string) {
  return raw.trim().replace(WAKE, "");
}
