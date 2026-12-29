import type { components } from "@/lib/api-types";

export type ProviderState = components["schemas"]["ProviderStateOut"];
export type Limits = components["schemas"]["LimitsIO"];
export type Secret = components["schemas"]["SecretOut"];
export type Codes = components["schemas"]["CodesOut"];
export type AiUse = components["schemas"]["AiUseOut"];
export type Levels = Record<string, string>;

export const PROVIDER_PERMISSION = "provider.manage";
export const MIN_PASSWORD = 14;
export const CUSTOM = "custom";
/** Aivaura is signed out after this long without a touch: the screen is often the client's own. */
export const IDLE_MS = 15 * 60 * 1000;

/** The ready-made plan these levels match, or "custom". */
export function planOf(levels: Levels, plans: Record<string, Levels>): string {
  const same = (plan: Levels): boolean => Object.entries(plan).every(([name, level]) => levels[name] === level);
  return Object.keys(plans).find((name) => same(plans[name] ?? {})) ?? CUSTOM;
}

export const levelsOf = (state: ProviderState): Levels => Object.fromEntries(state.features.map((f) => [f.name, f.level]));

/** A typed limit: empty is no limit (null), a whole number of 1 or more is itself, the rest is undefined. */
export function limitOf(text: string): number | null | undefined {
  if (text.trim() === "") return null;
  const n = Number(text);
  return Number.isInteger(n) && n >= 1 && n <= 1000 ? n : undefined;
}
