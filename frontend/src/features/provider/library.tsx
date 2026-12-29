"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge, IconBox, Row, Section } from "@/components/ui/section";
import { Sheet } from "@/components/ui/sheet";
import { ruleIcon } from "@/features/rules/rule-icon";
import { notify } from "@/lib/notify";
import { LibraryForm } from "./library-form";
import { bodyOf, blankUse, copyOf, formOf, type LibForm } from "./library-logic";
import { useSaveUseCase } from "./queries";
import { packsOf, rupees, type LibraryItem } from "./sold";
import { TEXT } from "./texts";

/** Every use case Aivaura can sell. The client never sees this list, only what is ticked for them. */
export function Library({ items }: { items: LibraryItem[] }) {
  const [query, setQuery] = useState("");
  const [form, setForm] = useState<LibForm | null>(null);
  const [start, setStart] = useState<LibForm | null>(null);
  const save = useSaveUseCase();
  const wanted = query.trim().toLowerCase();
  const list = items.filter((u) => `${u.name} ${u.help} ${u.packs.join(" ")}`.toLowerCase().includes(wanted));

  function edit(next: LibForm | null): void {
    save.reset();
    setForm(next);
    setStart(next);
  }
  function onSave(f: LibForm): void {
    save.mutate({ id: f.id, body: bodyOf(f) }, { onSuccess: () => { edit(null); notify(TEXT.useSaved); } });
  }

  return (
    <Section
      flush
      title={TEXT.library}
      sub={TEXT.librarySub}
      action={<Button variant="primary" onClick={() => edit(blankUse())}><Plus className="mr-1.5 size-4" aria-hidden />{TEXT.addUse}</Button>}
    >
      <div className="border-b border-line px-4 py-3 sm:px-5">
        <Input aria-label={TEXT.find} placeholder={TEXT.find} value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <div className="max-h-[32rem] overflow-y-auto">
        {list.map((u) => {
          const Icon = ruleIcon(u.measure, u.compare, u.value);
          return (
            <Row
              key={u.id}
              icon={<IconBox><Icon className="size-5" aria-hidden /></IconBox>}
              title={<span className="inline-flex flex-wrap items-center gap-2">{u.name}{u.retired ? <Badge>{TEXT.retired}</Badge> : null}</span>}
              sub={`${u.help} ${u.packs.join(", ")}`}
            >
              <span className="whitespace-nowrap text-sm text-soft">{u.price == null ? TEXT.noPrice : rupees(u.price)}</span>
              <Button onClick={() => edit(formOf(u))} aria-label={`${TEXT.edit}: ${u.name}`}>{TEXT.edit}</Button>
              <Button onClick={() => edit(copyOf(u))} aria-label={`${TEXT.copy}: ${u.name}`}>{TEXT.copy}</Button>
            </Row>
          );
        })}
        {list.length === 0 ? <p className="px-5 py-6 text-center text-sm text-soft">{TEXT.nothing}</p> : null}
      </div>
      <Sheet
        open={form !== null}
        wide
        title={form?.id ? TEXT.editUse : TEXT.addUse}
        description={form?.id ? TEXT.editUseSub : TEXT.addUseSub}
        dirty={form !== null && JSON.stringify(form) !== JSON.stringify(start)}
        onClose={() => edit(null)}
      >
        {form ? (
          <LibraryForm form={form} packs={packsOf(items)} saving={save.isPending} error={save.error?.message ?? null} onChange={setForm} onSave={() => onSave(form)} onCancel={() => edit(null)} />
        ) : null}
      </Sheet>
    </Section>
  );
}
