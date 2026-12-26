"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LANGUAGE_QUERY } from "@/components/language-gate";
import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/section";
import { LANGUAGES, t, type Language } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { useChangeSetting } from "./queries";

export const LANGUAGE_KEY = "look.language";
/** Languages that cover the setup screens too. The others cover the everyday screens. */
const FULL = ["en", "hi", "gu"];

/** One click changes the screens and the Telegram alerts for everyone on this site. */
export function LanguagePicker({ value }: { value: string }) {
  const change = useChangeSetting();
  const client = useQueryClient();
  const choose = (code: Language) =>
    change.mutate({ key: LANGUAGE_KEY, value: code, reason: "" }, {
      onSuccess: () => void client.invalidateQueries({ queryKey: LANGUAGE_QUERY }),
      onError: () => notify(t("language.failed"), "error"),
    });
  return (
    <div className="mb-4">
      <Section title={t("language.title")}>
        <p className="mb-3 text-sm text-soft">{t("language.sub")}</p>
        <div role="group" aria-label={t("language.title")} className="flex flex-wrap gap-2">
          {LANGUAGES.map((l) => (
            <Button key={l.code} lang={l.code} aria-pressed={l.code === value} disabled={change.isPending || l.code === value} onClick={() => choose(l.code)} className={l.code === value ? "ring-2 ring-current" : undefined}>
              {l.name}
            </Button>
          ))}
        </div>
        {!FULL.includes(value) && <p className="mt-3 text-sm text-soft">{t("language.partial")}</p>}
      </Section>
    </div>
  );
}
