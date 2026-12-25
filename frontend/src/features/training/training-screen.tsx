"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Empty } from "@/components/ui/section";
import { usePpeItems } from "@/features/ppe/queries";
import { t } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { useAuth } from "@/stores/auth";
import { Accuracy } from "./accuracy";
import { Collections } from "./collections";
import { Marker } from "./marker";
import { downloadExport, TRAINING_PERMISSION, useCollections } from "./queries";

export function TrainingScreen() {
  const allowed = useAuth((s) => s.user?.permissions.includes(TRAINING_PERMISSION) ?? false);
  const collections = useCollections(allowed);
  const items = usePpeItems(allowed);
  const [open, setOpen] = useState<string | null>(null);
  const enabled = (items.data ?? []).filter((i) => i.enabled);

  if (!allowed) return <Empty title={t("training.ownerOnly")} sub={t("training.ownerOnlySub")} />;
  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={t("training.title")}
        sub={<span className="flex items-center gap-2">{t("training.sub")} <Info text={t("training.privacyHelp")} /></span>}
        actions={<Button onClick={() => void downloadExport(null).catch((e: Error) => notify(e.message, "error"))}>{t("training.exportAll")}</Button>}
      />
      <Collections list={collections.data ?? []} selected={open} onOpen={setOpen} />
      {open ? <Marker collectionId={open} items={enabled} onClose={() => setOpen(null)} /> : null}
      <Accuracy enabled={allowed} />
    </div>
  );
}
