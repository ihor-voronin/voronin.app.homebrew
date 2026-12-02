// Search words as a filter (plan 2026-12-02-catalog-facets, decision D8): a few Ukrainian phrases a player types
// («темний зір», «опір вогню», «ритуал») stand for a filter the catalog has. When the query holds one, the page offers
// a chip «Шукати як фільтр: …» that sets the filter and takes the phrase out of the query. No backend: the table is
// here, and a phrase is offered only where the chosen kind takes its filter.

import { type CatalogParams, type Filter, filtersOf } from "../../api/catalog";
import type { Category } from "../../api/client";

/** What a phrase stands for: the first candidate the chosen kind takes wins; one with `kind` may also pick that kind
 * when none is chosen. */
interface Candidate {
  filter: Filter;
  value: string;
  /** The chip's words after «Шукати як фільтр:». */
  label: string;
  kind?: Category;
}

/** The forms of dnd's damage types (`effects.schema.json` → `damage_type`, the keys a `defense` grant names) as they
 * follow «опір», «імунітет до»: genitive, dative and the plain word. */
const DAMAGE_FORMS: Record<string, string[]> = {
  acid: ["кислоти", "кислоті", "кислота"],
  bludgeoning: ["дробильної", "дробильній", "дробильна"],
  cold: ["холоду", "холод"],
  fire: ["вогню", "вогонь"],
  force: ["силової", "силовій", "сили", "силі"],
  lightning: ["блискавки", "блискавці", "блискавка", "електрики"],
  necrotic: ["некротичної", "некротичній", "некротична"],
  piercing: ["колотої", "колотій", "колота", "колючої"],
  poison: ["отрути", "отруті", "отрута", "отруєння"],
  psychic: ["психічної", "психічній", "психічна"],
  radiant: ["променистої", "променистій", "промениста", "сяйва"],
  slashing: ["рубаної", "рубаній", "рубана"],
  thunder: ["грому", "громові", "грім"],
};
const DAMAGE = Object.values(DAMAGE_FORMS).flat().join("|");
const DEFENSE = "(?:опір|опору|опори|опорів|імунітет|імунітету|імунітети)";

const PHRASES: { pattern: string; candidates: Candidate[] }[] = [
  {
    pattern: "темн(?:ий|ого|им|ому) з(?:ір|ору|ором|орі)",
    candidates: [
      { filter: "darkvision", value: "1", label: "темний зір" },
      { filter: "effect", value: "sense", label: "дає чуття" },
    ],
  },
  {
    // No filter of flying alone: the chip says it is any speed.
    pattern: "політ|польоту|польотом|літання|літати|літає|літаюч(?:ий|а|е|і)",
    candidates: [{ filter: "effect", value: "speed", label: "дає швидкість (будь-яка)" }],
  },
  { pattern: "швидкіст(?:ь|і|ю)", candidates: [{ filter: "effect", value: "speed", label: "дає швидкість" }] },
  {
    // No filter of a damage type: the chip says it is any.
    pattern: `${DEFENSE} (?:до )?(?:${DAMAGE})(?: шкоди| шкоді)?`,
    candidates: [{ filter: "effect", value: "defense", label: "опори й імунітети (будь-яка шкода)" }],
  },
  { pattern: DEFENSE, candidates: [{ filter: "effect", value: "defense", label: "опори й імунітети" }] },
  {
    pattern: "заряд(?:и|ів|ами|ом)?",
    candidates: [
      { filter: "charges", value: "1", label: "із зарядами" },
      { filter: "tag", value: "charges", label: "тег «Заряди»" },
    ],
  },
  {
    pattern: "налаштуванн(?:я|ям|ю)",
    candidates: [{ filter: "attunement", value: "1", label: "предмети з налаштуванням", kind: "item" }],
  },
  {
    pattern: "ритуал(?:и|ом|у|ьн(?:е|і|ий|а|их))?",
    candidates: [{ filter: "ritual", value: "1", label: "закляття-ритуали", kind: "spell" }],
  },
  {
    pattern: "концентраці(?:я|ї|єю|ю)",
    candidates: [{ filter: "concentration", value: "1", label: "з концентрацією", kind: "spell" }],
  },
  {
    pattern: "бонусн(?:а|ою|ій|ої) ді(?:я|єю|ї)",
    candidates: [{ filter: "cast", value: "bonus", label: "бонусна дія", kind: "spell" }],
  },
  {
    pattern: "реакці(?:я|ї|єю|ю)",
    candidates: [{ filter: "cast", value: "reaction", label: "закляття-реакції", kind: "spell" }],
  },
];
/** A phrase as a whole word: no letter, digit or apostrophe right before or after it. */
const EDGE = "\\p{L}\\p{N}'ʼ’";
const MATCHERS = PHRASES.map(({ pattern, candidates }) => ({
  regex: new RegExp(`(?<![${EDGE}])(?:${pattern})(?![${EDGE}])`, "iu"),
  candidates,
}));

export interface PhraseFilter {
  /** The chip's words after «Шукати як фільтр:». */
  label: string;
  /** What the chip changes: the query without the phrase, the filter (and the kind, when none was chosen). */
  patch: Partial<CatalogParams>;
}

/** The phrases of `q` that a filter of `kind` can stand for, in the table's order, each once; none whose filter is
 * already set so. */
export function phraseFilters(q: string, kind: Category | null, params: Partial<CatalogParams> = {}): PhraseFilter[] {
  const allowed = filtersOf(kind);
  const found: PhraseFilter[] = [];
  const seen = new Set<string>();
  for (const { regex, candidates } of MATCHERS) {
    const match = regex.exec(q);
    if (!match) continue;
    const candidate =
      candidates.find((option) => allowed.includes(option.filter)) ??
      (kind === null ? candidates.find((option) => option.kind && filtersOf(option.kind).includes(option.filter)) : undefined);
    if (!candidate) continue;
    const key = `${candidate.filter}=${candidate.value}`;
    if (seen.has(key) || params[candidate.filter] === candidate.value) continue;
    seen.add(key);
    const rest = (q.slice(0, match.index) + " " + q.slice(match.index + match[0].length)).replace(/\s+/g, " ").trim();
    const patch: Partial<CatalogParams> = { q: rest, [candidate.filter]: candidate.value };
    if (kind === null && candidate.kind && !allowed.includes(candidate.filter)) patch.kind = candidate.kind;
    found.push({ label: candidate.label, patch });
  }
  return found;
}
