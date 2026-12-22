import type { BodyArea, PpeItem, PpeItemIn } from "./queries";

export interface ItemForm {
  id: string | null;
  name: string;
  words: string;
  area: BodyArea;
}

export const emptyItem = (): ItemForm => ({ id: null, name: "", words: "", area: "head" });

export const formOfItem = (item: PpeItem): ItemForm => ({ id: item.id, name: item.name, words: item.words, area: item.body_area });

/** Saving needs a name and at least one word with a letter. */
export const canSave = (form: ItemForm): boolean => form.name.trim() !== "" && /\p{L}/u.test(form.words);

export const bodyOfItem = (form: ItemForm): PpeItemIn => ({ name: form.name.trim(), words: form.words.trim(), body_area: form.area, enabled: true });

/** Items a rule can name: the switched-on ones. */
export const enabledItems = (items: PpeItem[]): PpeItem[] => items.filter((i) => i.enabled);
