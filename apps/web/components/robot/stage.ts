/**
 * What the voice stage shows around Hamroh: which agent's brain lights up, and the face's
 * mood for the reply it is giving. Pure functions, shared by typed chat and live talk.
 */

/** The six brains on the stage (ids of `STAGE_AGENTS`). */
export type StageAgent = "research" | "document" | "chancery" | "district" | "legal_research" | "telegram";

/** Server agent keys → the brain that stands for them. General answers light nothing. */
const BRAIN: Record<string, StageAgent> = {
  research: "research",
  knowledge_os: "research",
  business: "research",
  document: "document",
  presentation: "document",
  visual: "document",
  developer: "document",
  chancery: "chancery",
  schedule: "chancery",
  district: "district",
  data_analyst: "district",
  legal_research: "legal_research",
  decisions: "legal_research",
};

export function stageAgentFor(agent: string | null | undefined, dispatched = false): StageAgent | undefined {
  if (dispatched) return "telegram";
  return agent ? BRAIN[agent] : undefined;
}

/** The face's mood for a reply: laughing, glad, sad or crying (none: the state decides). */
export type Mood = "laugh" | "happy" | "sad" | "cry";

const CRY = /(ta['ʼ‘’`]?ziya|vafot|qayg['ʼ‘’`]?u|motam|juda afsus|соболезн|скорб|кончин|condolence|passed away|😢|😭)/iu;
const LAUGH = /((?:^|[^\p{L}])(?:ha-?ha|xa-?xa|xi-?xi|ха-?ха|хи-?хи|lol)(?:$|[^\p{L}])|kulgili|kulib|hazil|смешно|шутк|funny|joke|😂|🤣|😆|😄|😁)/iu;
const SAD = /(afsus|kechirasiz|uzr|xafa|taassuf|minglar bo['ʼ‘’`]?lsin|к сожалению|извините|жаль|sorry|unfortunately|☹|🙁|😞|😔)/iu;
const HAPPY = /(tabrik|muborak|ajoyib|zo['ʼ‘’`]?r(?![\p{L}])|xursand|qoyil|barakalla|поздравля|отлично|(?:^|[^\p{L}])рад(?:а|ы)?(?=$|[^\p{L}])|congratulat|great news|wonderful|🎉|😊|🙂)/iu;

export function moodOf(text: string | null | undefined): Mood | undefined {
  if (!text) return undefined;
  // Legal / administrative references and negated jokes should not trigger a performance.
  if (/zo[‘’ʻʼ`']?ravon|guvohnoma|hazil emas|kulgili emas|not (?:a joke|funny)|не смешно|не шутка/iu.test(text)) return undefined;
  if (CRY.test(text)) return "cry";
  if (LAUGH.test(text)) return "laugh";
  if (SAD.test(text)) return "sad";
  if (HAPPY.test(text)) return "happy";
  return undefined;
}
