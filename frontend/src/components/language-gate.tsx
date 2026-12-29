"use client";

import { Fragment, useEffect, useSyncExternalStore, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { isLanguage, setLanguagePack, t, type Language } from "@/lib/i18n";

export const LANGUAGE_QUERY = ["language"] as const;
const STORED = "sampati.language";
const CHECK_MS = 60_000;

/** The site's language (`look.language`), asked without a sign in so the sign in page has it too. */
async function fetchLanguage(): Promise<Language | null> {
  const reply = await api<{ language: string }>("/settings/public/language");
  return reply.ok && isLanguage(reply.data?.language) ? reply.data.language : null;
}

function stored(): Language | null {
  const value = window.localStorage.getItem(STORED);
  return isLanguage(value) ? value : null;
}

const noChanges = (): (() => void) => () => undefined;
const unknown = (): null => null;

/** Draws the screens in the site's language, and draws them again when it changes. */
export function LanguageGate({ children }: { children: ReactNode }) {
  const site = useQuery({ queryKey: LANGUAGE_QUERY, queryFn: fetchLanguage, refetchInterval: CHECK_MS });
  // The first draw is English, as the built pages are; the last known language follows at once.
  const remembered = useSyncExternalStore(noChanges, stored, unknown);
  const language = site.data ?? remembered ?? "en";
  setLanguagePack(language);
  const client = useQueryClient();
  // Settings names and help come from the server, so ask for them again in the new language.
  useEffect(() => void client.invalidateQueries({ queryKey: ["settings"] }), [client, language]);
  useEffect(() => {
    document.documentElement.lang = language;
    if (site.data) window.localStorage.setItem(STORED, site.data);
  }, [language, site.data]);
  return (
    <Fragment key={language}>
      {/* The browser tab. React moves it into the page head. */}
      <title>{t("app.name")}</title>
      {children}
    </Fragment>
  );
}
