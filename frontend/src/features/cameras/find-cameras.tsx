import { Button } from "@/components/ui/button";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useFindCameras } from "./queries";
import type { FoundCamera } from "./types";

interface ListProps {
  found: FoundCamera[];
  chosen: string;
  onPick: (host: string) => void;
}

/** What answered on the network. One click fills in the address. */
export function FoundList({ found, chosen, onPick }: ListProps) {
  if (found.length === 0) {
    return <p role="status" className="text-sm text-soft">{t("cameras.find.none")}</p>;
  }
  return (
    <div className="flex flex-col gap-2">
      <p role="status" className="text-sm text-soft">{tf("cameras.find.some", { n: found.length })}</p>
      <ul className="flex max-h-56 flex-col gap-1.5 overflow-y-auto">
        {found.map((d) => (
          <li key={d.host}>
            <button
              type="button"
              aria-pressed={chosen === d.host}
              onClick={() => onPick(d.host)}
              className={cn(
                "flex w-full flex-wrap items-center gap-x-3 rounded-control border border-line bg-card px-3 py-2 text-left text-sm",
                chosen === d.host && "border-forest font-semibold",
              )}
            >
              <span>{d.host}</span>
              <span className="text-soft">{d.name ?? t("cameras.find.noName")}</span>
              {d.added && <span className="ml-auto text-soft">{t("cameras.find.added")}</span>}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Above step 1 when adding: look for cameras instead of typing an address. */
export function FindCameras({ chosen, onPick }: Omit<ListProps, "found">) {
  const find = useFindCameras();
  return (
    <div className="mb-5 flex flex-col items-start gap-2.5">
      <Button disabled={find.isPending} onClick={() => find.mutate()}>
        {find.isPending ? t("cameras.find.running") : t("cameras.find.run")}
      </Button>
      {find.isError && <p role="alert" className="text-sm text-bad-text">{t("cameras.find.failed")}</p>}
      {find.data && <FoundList found={find.data} chosen={chosen} onPick={onPick} />}
    </div>
  );
}
