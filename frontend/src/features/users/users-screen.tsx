"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { DataTable, type Column } from "@/components/ui/data-table";
import { dateLocale, t } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { AddPersonForm } from "./add-form";
import { EditPersonForm } from "./edit-form";
import { roleKey, type Me, type Person } from "./logic";
import { usePeople } from "./queries";

const DATE = { format: (when: Date) => new Intl.DateTimeFormat(dateLocale(), { dateStyle: "medium", timeStyle: "short" }).format(when) };

export function PeopleTable({ people, meId, loading, onEdit }: {
  people: Person[];
  meId: string;
  loading: boolean;
  onEdit: (person: Person) => void;
}) {
  const columns: Column<Person>[] = [
    {
      key: "name",
      header: t("users.name"),
      sortValue: (p) => p.username,
      cell: (p) => (
        <span className="break-all font-semibold">
          {p.username}
          {p.id === meId ? <span className="ml-2 text-xs font-normal text-soft">{t("users.you")}</span> : null}
        </span>
      ),
    },
    { key: "role", header: t("users.role"), sortValue: (p) => p.role, cell: (p) => t(roleKey(p.role)) },
    {
      key: "status",
      header: t("users.status"),
      sortValue: (p) => (p.is_active ? 0 : 1),
      cell: (p) => (p.is_active ? t("users.on") : <span className="text-soft">{t("users.off")}</span>),
    },
    {
      key: "last",
      header: t("users.lastSignIn"),
      hideOnPhone: true,
      cell: (p) => (p.last_login_at ? DATE.format(new Date(p.last_login_at)) : t("users.never")),
    },
    {
      key: "edit",
      header: "",
      cell: (p) => (
        <Button type="button" onClick={(e) => { e.stopPropagation(); onEdit(p); }}>{t("users.change")}</Button>
      ),
    },
  ];
  return (
    <DataTable
      columns={columns}
      rows={people}
      rowKey={(p) => p.id}
      label={t("users.title")}
      search={(p, q) => p.username.includes(q)}
      loading={loading}
      onRowClick={onEdit}
    />
  );
}

/** `null` means only the list. `{id: null}` is the add panel. */
type Panel = { id: string | null } | null;

export function UsersScreen() {
  const people = usePeople();
  const user = useAuth((s) => s.user);
  const [panel, setPanel] = useState<Panel>(null);
  if (!user) return null;
  const me: Me = { id: user.id, role: user.role };
  const editing = people.data?.find((p) => p.id === panel?.id);
  return (
    <>
      <PageHeader
        title={t("users.title")}
        sub={t("users.sub")}
        actions={
          <Button variant="primary" onClick={() => setPanel({ id: null })}>
            <Plus className="mr-1.5 size-4" aria-hidden />
            {t("users.add")}
          </Button>
        }
      />
      {people.isError ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <p>{t("users.loadFailed")}</p>
          <Button type="button" onClick={() => void people.refetch()}>{t("users.retry")}</Button>
        </div>
      ) : (
        <PeopleTable people={people.data ?? []} meId={me.id} loading={people.isPending} onEdit={(p) => setPanel({ id: p.id })} />
      )}
      {panel?.id === null ? <AddPersonForm me={me} onDone={() => setPanel(null)} /> : null}
      {editing ? <EditPersonForm key={editing.id} person={editing} me={me} people={people.data ?? []} onDone={() => setPanel(null)} /> : null}
    </>
  );
}
