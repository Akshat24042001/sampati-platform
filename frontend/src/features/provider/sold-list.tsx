"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { CheckChip, Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Section } from "@/components/ui/section";
import { Segmented } from "@/components/ui/segmented";
import { limitOf } from "./logic";
import { monthlyTotal, packsOf, rupees, togglePack, type LibraryItem, type Sold } from "./sold";
import { TEXT } from "./texts";

interface Props {
  library: LibraryItem[];
  /** Null: the site is not sold by use case yet, so any rule can be made. */
  sold: Sold | null;
  siteCameras: number;
  onChange: (sold: Sold) => void;
}

/** What this client bought: a tick per use case, and on how many cameras. */
export function SoldList({ library, sold, siteCameras, onChange }: Props) {
  const [show, setShow] = useState<"all" | "ticked">("all");
  const [query, setQuery] = useState("");
  if (sold === null) {
    return (
      <Section title={TEXT.sold} sub={TEXT.soldOff}>
        <Button type="button" onClick={() => onChange({})}>{TEXT.soldStart}</Button>
      </Section>
    );
  }
  const total = monthlyTotal(sold, library, siteCameras);
  const wanted = query.trim().toLowerCase();
  const list = library.filter((u) => {
    if (u.retired && !(u.id in sold)) return false;
    if (show === "ticked" && !(u.id in sold)) return false;
    return `${u.name} ${u.packs.join(" ")}`.toLowerCase().includes(wanted);
  });
  function tick(id: string, on: boolean): void {
    if (sold === null) return;
    onChange(on ? { ...sold, [id]: "" } : Object.fromEntries(Object.entries(sold).filter(([key]) => key !== id)));
  }
  return (
    <Section title={TEXT.sold} sub={TEXT.soldSub} flush>
      <div className="flex flex-col gap-3 border-b border-line px-4 py-3 sm:px-5">
        <fieldset className="flex flex-wrap items-center gap-2">
          <legend className="mb-1 text-sm text-soft">{TEXT.packs}</legend>
          {packsOf(library.filter((u) => !u.retired)).map((pack) => (
            <CheckChip
              key={pack}
              checked={library.filter((u) => !u.retired && u.packs.includes(pack)).every((u) => u.id in sold)}
              onChange={() => onChange(togglePack(sold, library, pack))}
            >
              {pack}
            </CheckChip>
          ))}
        </fieldset>
        <div className="flex flex-wrap items-center gap-2">
          <Input className="min-w-48 flex-1" aria-label={TEXT.find} placeholder={TEXT.find} value={query} onChange={(e) => setQuery(e.target.value)} />
          <Segmented label={TEXT.show} value={show} onChange={setShow} options={[{ value: "all", label: TEXT.showAll }, { value: "ticked", label: `${TEXT.showTicked} (${Object.keys(sold).length})` }]} />
        </div>
      </div>
      <div className="max-h-[32rem] overflow-y-auto">
        {list.map((u) => (
          <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 first:border-t-0 sm:px-5">
            <Checkbox className="min-w-0 flex-1 basis-60" checked={u.id in sold} onChange={(on) => tick(u.id, on)}>
              <span className="font-semibold">{u.name}</span>
              <span className="block text-sm text-soft">{u.help}</span>
              <span className="block text-sm text-soft">{u.price == null ? TEXT.noPrice : `${rupees(u.price)} ${TEXT.perCamera}`}</span>
            </Checkbox>
            {sold[u.id] !== undefined ? (
              <label className="flex items-center gap-2 text-sm">
                <span className="text-soft">{u.cameras_used} {TEXT.used}</span>
                <Input
                  className="w-28"
                  inputMode="numeric"
                  aria-label={`${TEXT.cameras}: ${u.name}`}
                  aria-invalid={limitOf(sold[u.id] ?? "") === undefined}
                  placeholder={TEXT.allCameras}
                  value={sold[u.id]}
                  onChange={(e) => onChange({ ...sold, [u.id]: e.target.value })}
                />
              </label>
            ) : null}
          </div>
        ))}
        {list.length === 0 ? <p className="px-5 py-6 text-center text-sm text-soft">{TEXT.nothing}</p> : null}
      </div>
      <p className="border-t border-line px-4 py-3 text-sm sm:px-5" aria-live="polite">
        <span className="font-semibold">{TEXT.total}: {rupees(total.rupees)}</span>
        {total.unpriced > 0 ? <span className="text-soft"> {TEXT.unpriced} {total.unpriced}</span> : null}
      </p>
    </Section>
  );
}
