import { Pencil, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";

interface Props {
  name: string;
  /** Changes are waiting to be published, so nothing can be deleted yet. */
  blocked: boolean;
  busy: boolean;
  onEdit: () => void;
  onDelete: () => void;
}

/** Edit and delete for one rule in the list. */
export function RuleActions({ name, blocked, busy, onEdit, onDelete }: Props) {
  return (
    <>
      <Button onClick={onEdit}>
        <Pencil className="mr-1.5 size-4" aria-hidden />
        {t("rules.edit")}
      </Button>
      <Button aria-label={tf("rules.deleteNamed", { name })} title={blocked ? t("versions.pendingFirst") : undefined} disabled={blocked || busy} onClick={onDelete}>
        <Trash2 className="mr-1.5 size-4" aria-hidden />
        {t("common.delete")}
      </Button>
    </>
  );
}
