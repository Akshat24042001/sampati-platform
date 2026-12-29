"use client";

import { useState } from "react";
import { Input } from "@/components/ui/input";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { ruleIcon } from "./rule-icon";
import { type UseCase } from "./use-case";

const SEARCH_FROM = 8;

/** The use cases this site has, as cards. One tap fills the rule. */
export function UseCasePicker({ uses, picked, onPick }: { uses: UseCase[]; picked: string | null; onPick: (use: UseCase) => void }) {
  const [query, setQuery] = useState("");
  const wanted = query.trim().toLowerCase();
  const list = uses.filter((u) => `${u.name} ${u.help}`.toLowerCase().includes(wanted));
  if (uses.length === 0) return <p className="text-sm text-soft">{t("rules.useCase.none")}</p>;
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-semibold">{t("rules.useCase.label")}</p>
      {uses.length > SEARCH_FROM ? (
        <Input aria-label={t("common.search")} placeholder={t("common.search")} value={query} onChange={(e) => setQuery(e.target.value)} />
      ) : null}
      {list.length === 0 ? <p className="text-sm text-soft">{t("common.noResults")}</p> : null}
      <div className="grid max-h-80 gap-2 overflow-y-auto p-0.5 sm:grid-cols-2">
        {list.map((use) => {
          const Icon = ruleIcon(use.measure, use.compare, use.value);
          return (
            <button
              key={use.id}
              type="button"
              aria-pressed={picked === use.id}
              onClick={() => onPick(use)}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-control border bg-card p-3 text-left hover:border-line-strong",
                picked === use.id ? "border-forest ring-1 ring-forest" : "border-line",
              )}
            >
              <Icon className="mt-0.5 size-5 shrink-0 text-soft" aria-hidden />
              <span className="min-w-0">
                <span className="block font-semibold">{use.name}</span>
                <span className="block text-sm text-soft">{use.help}</span>
                {use.cameras != null ? <span className="block text-sm text-soft">{tf("rules.useCase.cameras", { used: use.cameras_used, n: use.cameras })}</span> : null}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
