/**
 * Hamroh's Atlas commands in the browser: the same rules as the API's
 * `ezo_api/twin/command.py`, returning the same structured shape, so the 3D screen and the
 * voice act on one result.
 *
 * Deterministic and multilingual (Latin and Cyrillic Uzbek, dialect, Russian, English).
 * A legal question, the weather or a message to send is never a map command.
 */
import villages from "../geo/xatirchi-villages.json";

export type CommandKind =
  | "open_map"
  | "status"
  | "select_area"
  | "problems"
  | "indicator"
  | "streets"
  | "simulate"
  | "forecast"
  | "compare"
  | "objects"
  | "close"
  | "back";
export type Visualization =
  | "atlas_map"
  | "atlas_blocks"
  | "atlas_trend"
  | "atlas_decision"
  | "atlas_compare"
  | "none";
export type Layer =
  | "school"
  | "kindergarten"
  | "hospital"
  | "clinic"
  | "gas"
  | "power"
  | "water"
  | "road"
  | "construction";

export interface AtlasCommand {
  kind: CommandKind;
  visualization: Visualization;
  selected_area?: string;
  indicator?: string;
  layer?: Layer;
  /** Refers to an earlier mahalla ("shu mahalla", "oldingi"). */
  needs_context?: boolean;
}

/** The API's structured result (message metadata and the realtime tool's `presentation`). */
export type { HamrohPresentation } from "@ezo/shared";

/** UI-only commands: answered on the device. Data commands wait for the API's numbers. */
export const LOCAL_KINDS: readonly CommandKind[] = ["open_map", "streets", "close", "back", "simulate"];

const CYRILLIC: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "yo", ж: "j", з: "z", и: "i", й: "y",
  к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f",
  х: "x", ц: "ts", ч: "ch", ш: "sh", щ: "sh", ъ: "", ь: "", ы: "i", э: "e", ю: "yu", я: "ya",
  ў: "o", қ: "q", ғ: "g", ҳ: "h",
};

const flat = (s: string) => s.toLowerCase().replace(/[‘’ʻʼ`']/g, "").replace(/\s+/g, " ").trim();
const latin = (s: string) => s.replace(/[Ѐ-ӿ]/g, (ch) => CYRILLIC[ch] ?? ch);
/** The words as said and their Latin reading, lowercase, without apostrophes. */
export function readings(text: string) {
  const said = flat(text);
  const lat = latin(said);
  return lat === said ? said : said + "\n" + lat;
}

const LAYERS: [Layer, RegExp][] = [
  ["school", /maktab|школ|schools?/],
  ["kindergarten", /bogcha|bolalar bog|детск\S* сад|садик|kindergarten/],
  ["hospital", /kasalxona|shifoxona|больниц|hospital/],
  ["clinic", /poliklinika|klinika|\bqvp\b|поликлиник|clinic/],
  ["gas", /\bgaz\b|gaz taminot|газ|\bgas\b/],
  ["power", /elektr|электр|\bpower\b|electricity/],
  ["water", /ichimlik suv|suv taminot|\bsuv\b|вод[аыу]|water/],
  ["road", /\byol(?:lar)?\b|дорог|\broads?\b/],
  ["construction", /qurilish|стро[ий]|construction/],
];
const INDICATORS: [string, RegExp][] = [
  ["unemployment", /ishsiz|безработ|bezrabot|unemploy/],
  ["poverty", /kambagal|бедност|poverty/],
  ["tax_arrears", /soliq qarz|налогов\S* задолж|tax arrears/],
  ["employment", /bandlik darajas|занятост|employment rate/],
  ["population", /aholi soni|население|population/],
];

const LEGAL =
  /lex\.?uz|modda|konstitu|qonun(?!iy)|farmon|kodeks|qaror(?:i|lar)\b|\d+\s*-?\s*sonli|\b(?:pq|pf|vmq)\s*-?\s*\d|стать|закон|указ(?![а-я])|постановлени|кодекс|конституц|\barticle\s+\d|\bdecree|\blaws?\b/;
const ELSEWHERE =
  /ob-?havo|havo qanday|погод|weather|telegram|jonat|internetdan|yangilik|новост|(?<!ochib |korsatib |chiqarib )\byubor/;
const PLACE = /[xh][ao]t[iy]?rch|khat[iy]?rch|yangirabot|\btuman|\bmahalla|район/;
const SHOW =
  /korsat|korinsin|chiqar|ochib|\boch\b|\bochgin|\bochvor|namoyish|покаж|pokaj|откро|otkro|выведи|\bshow\b|\bopen\b|\bdisplay\b|bring up/;
const TWIN = /raqamli\s*egiza[kg]|цифров\S*\s*двойник|tsifrov\S*\s*dvoynik|digital\s*twin/;
const ATLAS = /(?:^|\s)(?:atlas|атлас)(?:ni|ga)?(?:$|[\s.!?,])/;
const MAP = /(?:^|\s)(?:[xh]arita|karta|карт[ауеы]?|kart[aue]?|map\b)|(?:3|uch|три)\s*-?\s*[dд](?![a-zа-я])/;
const CLOSE =
  /(?:[xh]arita|karta|atlas|карт|kart|map)\S*\s+(?:ni\s+)?(?:yop|berk|ochir)|\byop(?:ib qoy|gin)?\b|закр|zakro|убери карт|close (?:the )?(?:map|atlas)|hide (?:the )?map/;
const BACK =
  /oldingi\s+(?:mahalla|joy|hudud|tanlov)|orqaga qayt|avvalgi\s+mahalla|предыдущ|назад к|previous (?:mahalla|area|one)|go back/;
const HERE = /\bshu\s+(?:mahalla|joy|hudud)|\bu\s+mahalla|bu\s+mahalla|этой махалл|this (?:mahalla|area)|\bthere\b/;
const STATUS =
  /(?:bugungi|hozirgi|umumiy|joriy)\s+(?:[xh]olat|ahvol|axvol|vaziyat)|(?:[xh]olati|a[hx]voli)\s+(?:qanday|qanaqa|qalay)|tuman(?:i|ning)?\s+(?:[xh]olat|a[hx]vol)|состояни|situation|status\b|how is .{0,20} doing/;
const PROBLEMS =
  /muammoli|muammo\S*\s+(?:bor|kop)|ortda qol|orqada qol|xavfli\s+mahalla|проблемн|отста|problem (?:areas|mahallas)|at[- ]risk|worst/;
const WHERE_HIGH = /qayerda|qaysi\s+mahalla|eng\s+yuqori|eng\s+kop|где|which mahalla|where/;
const STREETS = /kocha|bino|улиц|здани|\bstreets?\b|\bbuildings?\b/;
const SIMULATE = /ssenariy|simulyat|сценари|scenario|ajratsak|ajratilsa|sarflasak|yonaltirsak|what if|если выдел/;
const FORECAST = /prognoz|bashorat|forecast|прогноз/;
const COMPARE = /otgan yil|avvalgi yil|oldingi yil|прошл\S* год|last year|year ago/;
// "Uyshun mahallasi nega ishlamayapti?" asks the people responsible, not for a map.
const WHY = /\bnega\b|nima uchun|sababi|почему|\bwhy\b|ishlamayap|qilmayap/;
const QUESTION_ONLY = /\bnima\b|\bqachon\b|degani|what is|что такое|yaratilganmi/;

const COMMON = new Set(
  ["Yangi", "Samarqand", "Maydon", "Saroy", "Tinchlik", "Madaniyat", "Guliston", "Mustaqillik",
    "Istiqlol", "Do'stlik", "Navro'z", "Navbahor", "Farovon", "Paxtakor", "Zarafshon", "Langar"].map(flat),
);
const AREAS = villages.map((v) => [flat(v.name), v.name] as const).sort((a, b) => b[0].length - a[0].length);
const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The Xatirchi mahalla named in the text (catalogue name), if exactly one. */
export function findArea(text: string): string | undefined {
  const q = readings(text);
  const found: string[] = [];
  for (const [k, name] of AREAS) {
    if (!new RegExp("(?<![a-z])" + escape(k) + "(?:ni|ga|da|dagi|ning|dan)?(?![a-z])").test(q)) continue;
    if (
      COMMON.has(k) &&
      !new RegExp(escape(k) + "\\S*\\s+mahalla").test(q) &&
      !(text.trim().split(/\s+/).length <= 3 && new RegExp(escape(k) + "(?:ni|ga)?\\s+(?:korsat|och|tanla)").test(q))
    )
      continue;
    if (found.some((other) => flat(other).includes(k))) continue;
    found.push(name);
  }
  return found.length === 1 ? found[0] : undefined;
}

/** The Atlas command in the words, or undefined when they ask for something else. */
export function atlasCommand(text: string): AtlasCommand | undefined {
  const q = readings(text);
  if (!q || LEGAL.test(q) || ELSEWHERE.test(q)) return;
  if (WHY.test(q) && !SHOW.test(q)) return;
  const place = PLACE.test(q);
  const show = SHOW.test(q);
  const area = findArea(text);
  const mapword = MAP.test(q) || ATLAS.test(q) || TWIN.test(q);
  if (CLOSE.test(q) && (mapword || text.trim().split(/\s+/).length <= 3)) return { kind: "close", visualization: "none" };
  if (BACK.test(q)) return { kind: "back", visualization: "atlas_map", needs_context: true };
  if (SIMULATE.test(q) && /bandlik|ish orin|занятост|jobs?\b|employment|milliard|mlrd|mln|million/.test(q))
    return { kind: "simulate", visualization: "atlas_decision", indicator: "employment" };
  const indicator = INDICATORS.find(([, re]) => re.test(q))?.[0];
  if (FORECAST.test(q) && (indicator || place))
    return { kind: "forecast", visualization: "atlas_trend", selected_area: area, indicator: indicator ?? "unemployment" };
  const layer = LAYERS.find(([, re]) => re.test(q))?.[0];
  const here = HERE.test(q);
  if (layer && (here || area) && (show || /qaysi|qancha|nechta|bormi|list|сколько|какие/.test(q)))
    return { kind: "objects", visualization: "atlas_map", selected_area: area, layer, needs_context: !area };
  if (STREETS.test(q) && (show || /3\s*d/.test(q)) && (place || area || mapword))
    return { kind: "streets", visualization: "atlas_blocks", selected_area: area };
  if (COMPARE.test(q) && /solishtir|taqqosla|сравн|compare|farq/.test(q))
    return { kind: "compare", visualization: "atlas_compare", selected_area: area, indicator: indicator ?? "unemployment", needs_context: here };
  if (PROBLEMS.test(q) && (place || /mahalla|hudud|махалл|район|areas?/.test(q)))
    return { kind: "problems", visualization: "atlas_map", indicator: "problems" };
  if (indicator && WHERE_HIGH.test(q)) return { kind: "indicator", visualization: "atlas_map", selected_area: area, indicator };
  if (STATUS.test(q) && place) return { kind: "status", visualization: "atlas_map", selected_area: area };
  if (area && (show || /mahalla/.test(q)) && !QUESTION_ONLY.test(q))
    return { kind: "select_area", visualization: "atlas_map", selected_area: area };
  if (!show && QUESTION_ONLY.test(q)) return;
  if (TWIN.test(q) || ATLAS.test(q)) return { kind: "open_map", visualization: "atlas_map", selected_area: area };
  if (MAP.test(q) && (show || place) && !/bank|plastik|kredit|банк/.test(q))
    return { kind: "open_map", visualization: "atlas_map", selected_area: area };
}

/**
 * Conversation context for "shu mahalla" and "oldingi mahalla": the mahallas shown, newest
 * last. Resolves a command's area without the earlier turns leaking anything else.
 */
export function resolveArea(command: AtlasCommand, history: readonly string[]): string | undefined {
  if (command.selected_area) return command.selected_area;
  if (command.kind === "back") return history.length > 1 ? history[history.length - 2] : undefined;
  if (command.needs_context) return history.at(-1);
  return undefined;
}

/** The history after a command (a "back" drops the newest one). */
export function nextHistory(command: AtlasCommand, history: readonly string[], area?: string): string[] {
  if (command.kind === "back") return history.slice(0, -1);
  if (!area || history.at(-1) === area) return [...history];
  return [...history.filter((name) => name !== area), area].slice(-12);
}
