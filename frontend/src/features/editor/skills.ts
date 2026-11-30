// The skills of a character sheet. The keys are dnd-sheet's `class Skill`
// (backend/src/dndsheet/shared/kernel.py): the same 18, in the same order, because a background's
// `skill_proficiencies` are read by the sheet by exactly these keys (ruling P3.1: nothing else is a skill choice).
// The labels are Ukrainian.

export const SKILLS = [
  { key: "athletics", label: "Атлетика" },
  { key: "acrobatics", label: "Акробатика" },
  { key: "sleight_of_hand", label: "Спритність рук" },
  { key: "stealth", label: "Непомітність" },
  { key: "arcana", label: "Магія" },
  { key: "history", label: "Історія" },
  { key: "investigation", label: "Розслідування" },
  { key: "nature", label: "Природа" },
  { key: "religion", label: "Релігія" },
  { key: "animal_handling", label: "Поводження з тваринами" },
  { key: "insight", label: "Проникливість" },
  { key: "medicine", label: "Медицина" },
  { key: "perception", label: "Уважність" },
  { key: "survival", label: "Виживання" },
  { key: "deception", label: "Обман" },
  { key: "intimidation", label: "Залякування" },
  { key: "performance", label: "Виступ" },
  { key: "persuasion", label: "Переконання" },
] as const;

export type SkillKey = (typeof SKILLS)[number]["key"];
