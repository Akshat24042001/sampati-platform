import { createElement } from "react";
import { Ear, Footprints, Glasses, Hand, HardHat, Shirt, ShieldCheck, Wind, type LucideIcon } from "lucide-react";

/** First match wins, so more specific words come first. */
const RULES: [RegExp, LucideIcon][] = [
  [/helmet|hard\s?hat|\bhat\b/i, HardHat],
  [/goggle|glasses|spectacle|eye/i, Glasses],
  [/glove/i, Hand],
  [/shoe|boot|footwear/i, Footprints],
  [/vest|jacket|coat|hi-?vis|apron/i, Shirt],
  [/\bear|plug|muff/i, Ear],
  [/mask|respirator/i, Wind],
];

function pick(text: string): LucideIcon | null {
  return RULES.find(([re]) => re.test(text))?.[1] ?? null;
}

/** The icon for a safety kit item. The name decides first, then the words the model looks for. */
export function ppeIcon(name: string, words = ""): LucideIcon {
  return pick(name) ?? pick(words) ?? ShieldCheck;
}

/** The item icon as an element. */
export function ItemIcon({ name, words = "", className }: { name: string; words?: string; className?: string }) {
  return createElement(ppeIcon(name, words), { className, "aria-hidden": true });
}
