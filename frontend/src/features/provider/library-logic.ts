import type { components } from "@/lib/api-types";
import { COMPARES, emptyForm, PPE_MEASURE, problem, secondsOf, type RuleForm } from "@/features/rules/sentence";
import { applyUseCase } from "@/features/rules/use-case";
import type { LibraryItem } from "./sold";
import { TEXT } from "./texts";

export type UseCaseBody = components["schemas"]["UseCaseIn"];

/** A rule without a zone, plus what only Aivaura needs. */
export interface LibForm extends RuleForm {
  help: string;
  valueOpen: boolean;
  packs: string[];
  retired: boolean;
  /** Rupees per camera a month. Empty is no price yet. */
  price: string;
}

const MAX_PRICE = 1_000_000;

export const blankUse = (): LibForm => ({ ...emptyForm(), help: "", valueOpen: false, packs: [], retired: false, price: "" });

export function formOf(use: LibraryItem): LibForm {
  const rule = applyUseCase(emptyForm(), use, "");
  return { ...rule, id: use.id, help: use.help, valueOpen: use.value_open, packs: use.packs, retired: use.retired, price: use.price == null ? "" : String(use.price) };
}

export const copyOf = (use: LibraryItem): LibForm => ({ ...formOf(use), id: null, name: `${use.name} (${TEXT.copyWord})`, retired: false });

export function priceOf(text: string): number | null | undefined {
  if (text.trim() === "") return null;
  const n = Number(text);
  return Number.isInteger(n) && n >= 0 && n <= MAX_PRICE ? n : undefined;
}

/** Why it cannot be saved yet, or null. */
export function libraryProblem(form: LibForm): string | null {
  if (form.name.trim() === "") return TEXT.needName;
  // The zone and the kit items are chosen by the client, so they are not asked for here.
  const rule = problem({ ...form, zoneId: "any", items: ["any"] });
  if (rule !== null) return TEXT.badRule;
  if (form.valueOpen && Number(form.value) < 1) return TEXT.openNeedsOne;
  return priceOf(form.price) === undefined ? TEXT.badPrice : null;
}

export function bodyOf(form: LibForm): UseCaseBody {
  const kit = form.measure === PPE_MEASURE;
  return {
    name: form.name.trim(),
    help: form.help.trim(),
    measure: form.measure,
    compare: kit ? "gt" : (COMPARES.find((c) => c === form.compare) ?? "gt"),
    value: kit ? 0 : Number(form.value),
    value_open: !kit && form.valueOpen,
    for_seconds: secondsOf(form) ?? 0,
    severity: form.severity,
    window: form.window.on ? { days: form.window.days, start: form.window.start, end: form.window.end } : null,
    permit: form.permit,
    packs: form.packs,
    retired: form.retired,
    price: priceOf(form.price) ?? null,
  };
}
