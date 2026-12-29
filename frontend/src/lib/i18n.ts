import en from "@/lang/en.json";
import hiServer from "@/lang/server-hi.json";
import guServer from "@/lang/server-gu.json";
import mrServer from "@/lang/server-mr.json";
import bnServer from "@/lang/server-bn.json";
import taServer from "@/lang/server-ta.json";
import teServer from "@/lang/server-te.json";
import knServer from "@/lang/server-kn.json";
import mlServer from "@/lang/server-ml.json";
import paServer from "@/lang/server-pa.json";
import orServer from "@/lang/server-or.json";
import asServer from "@/lang/server-as.json";
import asPack from "@/lang/as.json";
import bnPack from "@/lang/bn.json";
import knPack from "@/lang/kn.json";
import mlPack from "@/lang/ml.json";
import mrPack from "@/lang/mr.json";
import orPack from "@/lang/or.json";
import paPack from "@/lang/pa.json";
import taPack from "@/lang/ta.json";
import tePack from "@/lang/te.json";
import gu from "@/lang/gu.json";
import hi from "@/lang/hi.json";

type Dict = typeof en;

type Paths<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${Paths<T[K]>}`;
}[keyof T & string];

export type TextKey = Paths<Dict>;

/**
 * Screen languages, each named in its own script. To add one: put `<code>.json` and `server-<code>.json`
 * in `src/lang`, add it here, and add the same code to `look.language` in the server settings, with its
 * settings and alert text. Every language must have every line.
 */
export const LANGUAGES = [
  { code: "en", name: "English", pack: en },
  { code: "hi", name: "हिन्दी", pack: hi },
  { code: "gu", name: "ગુજરાતી", pack: gu },
  { code: "mr", name: "मराठी", pack: mrPack },
  { code: "bn", name: "বাংলা", pack: bnPack },
  { code: "ta", name: "தமிழ்", pack: taPack },
  { code: "te", name: "తెలుగు", pack: tePack },
  { code: "kn", name: "ಕನ್ನಡ", pack: knPack },
  { code: "ml", name: "മലയാളം", pack: mlPack },
  { code: "pa", name: "ਪੰਜਾਬੀ", pack: paPack },
  { code: "or", name: "ଓଡ଼ିଆ", pack: orPack },
  { code: "as", name: "অসমীয়া", pack: asPack },
] as const;

export type Language = (typeof LANGUAGES)[number]["code"];

export const isLanguage = (value: unknown): value is Language => LANGUAGES.some((l) => l.code === value);

let current: Language = "en";

/** Change the language text is read in. The screens redraw when `LanguageGate` remounts them. */
export function setLanguagePack(code: Language): void {
  current = code;
}

function find(pack: unknown, key: string): string | null {
  let node = pack;
  for (const part of key.split(".")) {
    node = (node as Record<string, unknown> | undefined)?.[part];
  }
  return typeof node === "string" ? node : null;
}

/** Look up screen text by key, for example t("login.title"). Unknown keys fail type checks. */
export function t(key: TextKey): string {
  const pack = LANGUAGES.find((l) => l.code === current)?.pack;
  return find(pack, key) ?? find(en, key) ?? key;
}

/** Text for a key built from a server value, or null when no language has it. */
export function known(key: string): string | null {
  return find(LANGUAGES.find((l) => l.code === current)?.pack, key) ?? find(en, key);
}

/** Like `t`, with `{name}` placeholders filled from `vars`. */
export function tf(key: TextKey, vars: Record<string, string | number>): string {
  return t(key).replace(/\{(\w+)\}/g, (whole, name: string) => (name in vars ? String(vars[name]) : whole));
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/**
 * A date or time as day, month, year and a 24-hour clock, with ordinary digits, in the screen language.
 * The names come from the language files: browsers have none for some languages, such as Odia and Assamese.
 */
export function formatWhen(when: Date, options: Intl.DateTimeFormatOptions): string {
  if (Number.isNaN(when.getTime())) return "";
  return new Intl.DateTimeFormat("en-GB", options)
    .formatToParts(when)
    .map(({ type, value }) => {
      if (type === "month") {
        const zone = options.timeZone;
        return known(`dates.month.${new Intl.DateTimeFormat("en-GB", { month: "numeric", timeZone: zone }).format(when)}`) ?? value;
      }
      return type === "weekday" ? (known(`rules.window.day.${WEEKDAYS.indexOf(value)}`) ?? value) : value;
    })
    .join("");
}

/** Day, month, year, hour and minute. */
export const DAY_TIME: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" };

const SERVER_TEXT: Partial<Record<Language, Record<string, string>>> = {
  hi: hiServer,
  gu: guServer,
  mr: mrServer,
  bn: bnServer,
  ta: taServer,
  te: teServer,
  kn: knServer,
  ml: mlServer,
  pa: paServer,
  or: orServer,
  as: asServer,
};
const HOLE = /\{\d\}/;

/** The server writes its messages in English. Put a known one in the screen language; `{0}` keeps its value. */
export function serverText(message: string): string {
  const table = SERVER_TEXT[current];
  if (!table) return message;
  const exact = table[message];
  if (exact) return exact;
  for (const [english, own] of Object.entries(table)) {
    const parts = english.split(HOLE);
    if (parts.length === 1) continue;
    const pattern = parts.map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.+?)");
    const found = new RegExp(`^${pattern}$`).exec(message);
    if (found) return own.replace(/\{(\d)\}/g, (_, n: string) => found[Number(n) + 1] ?? "");
  }
  return message;
}
