/** The marker of a game system other than 5e 2014 (the rules the site is built on): «Інша система: Advanced 5th
 * Edition» for A5E, «Правила 2024» for the 2024 rules; `null` for 5e 2014 and for a user's entry (no system). */
const NAMES: Record<string, string> = {
  a5e: "Інша система: Advanced 5th Edition",
  "5e-2024": "Правила 2024",
};

export function systemMarker(gameSystem: string | null | undefined): string | null {
  if (!gameSystem || gameSystem === "5e-2014") return null;
  return Object.hasOwn(NAMES, gameSystem) ? NAMES[gameSystem] : `Інша система: ${gameSystem}`;
}
