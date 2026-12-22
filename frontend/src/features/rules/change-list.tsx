import { t } from "@/lib/i18n";
import { changeLabel, fieldLabel, shownFields, valueText, type ItemChange } from "./changes";

/** Each waiting change in plain words, with before and after for changed fields. */
export function ChangeList({ items }: { items: ItemChange[] }) {
  if (items.length === 0) return <p className="text-sm text-soft">{t("rules.noChanges")}</p>;
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {items.map((c) => (
        <li key={`${c.kind}-${c.key}`} className="rounded-control border border-line bg-card p-2">
          <p className="font-semibold">
            {t(`rules.kind.${c.kind}`)} {c.name}: {changeLabel(c)}
          </p>
          {c.change === "changed" ? (
            <table className="mt-1 w-full">
              <thead>
                <tr className="text-left text-soft">
                  <th className="font-normal">{t("rules.what")}</th>
                  <th className="font-normal">{t("rules.before")}</th>
                  <th className="font-normal">{t("rules.after")}</th>
                </tr>
              </thead>
              <tbody>
                {shownFields(c.fields).map((f) => (
                  <tr key={f.field}>
                    <td>{fieldLabel(f.field)}</td>
                    <td>{valueText(f.field, f.old)}</td>
                    <td>{valueText(f.field, f.new)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
