import en from "@/lang/en.json";

type Dict = typeof en;

type Paths<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${Paths<T[K]>}`;
}[keyof T & string];

export type TextKey = Paths<Dict>;

/** Look up screen text by key, for example t("login.title"). Unknown keys fail type checks. */
export function t(key: TextKey): string {
  let node: unknown = en;
  for (const part of key.split(".")) {
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === "string" ? node : key;
}
