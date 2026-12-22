"use client";

import { useRef, useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge, Empty } from "@/components/ui/section";
import { Section } from "@/components/ui/section";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { useCameras } from "@/features/cameras/queries";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { endAfter, QUICK_MINUTES, windowProblem } from "./logic";
import { downloadExport, useCreateCollection, useStopCollection, useUpload, type Collection } from "./queries";

const CHIP = "inline-flex min-h-11 cursor-pointer items-center rounded-full border px-3 text-sm font-semibold";
const DEFAULT_MINUTES = 60;
const TONE = { collecting: "ok", waiting: "warn", finished: "muted", uploads: "muted" } as const;

function NewCollection({ onDone }: { onDone: (id: string) => void }) {
  const cameras = useCameras();
  const create = useCreateCollection();
  const [cameraId, setCameraId] = useState("");
  const [name, setName] = useState("");
  const [minutes, setMinutes] = useState<number>(DEFAULT_MINUTES);
  const end = cameraId === "" ? null : endAfter(minutes);
  const blocked = windowProblem(cameraId, end);
  const formId = "training-collection-form";

  function submit(): void {
    if (blocked !== null) return;
    const body = { name: name.trim() || null, camera_id: cameraId || null, ends_at: end?.toISOString() ?? null };
    create.mutate(body, {
      onSuccess: (c) => {
        notify(tf("training.created", { name: c.name }));
        onDone(c.id);
      },
      onError: (e) => notify(e.message, "error"),
    });
  }

  return (
    <Sheet
      open
      title={t("training.newTitle")}
      description={t("training.newSub")}
      dirty={cameraId !== "" || name !== ""}
      onClose={() => onDone("")}
      footer={
        <>
          <Button type="button" onClick={() => onDone("")}>{t("training.cancel")}</Button>
          <Button type="submit" form={formId} variant="primary" disabled={blocked !== null || create.isPending}>{create.isPending ? t("common.saving") : t("training.create")}</Button>
        </>
      }
    >
      <form id={formId} className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          <span className="flex items-center gap-2">{t("training.camera")} <Info text={t("training.cameraHelp")} /></span>
          <Select value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
            <option value="">{t("training.uploadOnly")}</option>
            {(cameras.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {t("training.name")}
          <Input placeholder={t("training.namePlaceholder")} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        {cameraId !== "" ? (
          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t("training.collectFor")}>
            <span className="mr-1 flex w-full items-center gap-2 text-sm font-semibold">{t("training.collectFor")} <Info text={t("training.collectHelp")} /></span>
            {QUICK_MINUTES.map((m) => (
              <button key={m} type="button" aria-pressed={minutes === m} onClick={() => setMinutes(m)} className={cn(CHIP, minutes === m ? "border-forest bg-forest text-white" : "border-line bg-card text-soft hover:text-ink")}>
                {m < DEFAULT_MINUTES ? tf("training.minutes", { m }) : tf("training.hours", { h: m / DEFAULT_MINUTES })}
              </button>
            ))}
          </div>
        ) : null}
        {blocked ? <p className="text-sm text-soft">{t(blocked)}</p> : null}
      </form>
    </Sheet>
  );
}

function UploadButton({ collection }: { collection: Collection }) {
  const input = useRef<HTMLInputElement>(null);
  const upload = useUpload();

  async function send(files: FileList | null): Promise<void> {
    let sent = 0;
    for (const file of Array.from(files ?? [])) {
      try {
        await upload.mutateAsync({ id: collection.id, file });
        sent += 1;
      } catch (e) {
        notify(e instanceof Error ? e.message : t("training.uploadFailed"), "error");
      }
    }
    if (sent > 0) notify(tf("training.uploaded", { n: sent }));
    if (input.current) input.current.value = "";
  }

  return (
    <>
      <input ref={input} type="file" accept="image/jpeg,image/png" multiple className="hidden" aria-label={t("training.upload")} onChange={(e) => void send(e.target.files)} />
      <Button onClick={() => input.current?.click()} disabled={upload.isPending}>{upload.isPending ? t("training.uploading") : t("training.upload")}</Button>
    </>
  );
}

export function CollectionRow({ c, selected, onOpen }: { c: Collection; selected: boolean; onOpen: () => void }) {
  const stop = useStopCollection();
  const running = c.status === "collecting" || c.status === "waiting";
  return (
    <li className={cn("flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 last:border-b-0 sm:px-5", selected && "bg-forest/5")}>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2 font-semibold">
          {c.name}
          <Badge tone={TONE[c.status]}>{t(`training.status.${c.status}`)}</Badge>
        </div>
        <p className="mt-0.5 text-sm text-soft">
          {tf("training.counts", { pictures: c.pictures, most: c.max_pictures, marked: c.marked })}
          {c.camera_name ? ` · ${tf("training.every", { s: c.every_seconds, camera: c.camera_name })}` : ""}
        </p>
      </div>
      {c.status === "uploads" ? <UploadButton collection={c} /> : null}
      {running ? (
        <Button onClick={() => stop.mutate(c.id, { onSuccess: () => notify(t("training.stopped")), onError: (e) => notify(e.message, "error") })} disabled={stop.isPending}>
          {t("training.stop")}
        </Button>
      ) : null}
      <Button onClick={() => void downloadExport(c.id).catch((e: Error) => notify(e.message, "error"))} disabled={c.marked === 0}>{t("training.export")}</Button>
      <Button variant="primary" onClick={onOpen} disabled={c.pictures === 0}>{t("training.mark")}</Button>
    </li>
  );
}

export function Collections({ list, selected, onOpen }: { list: Collection[]; selected: string | null; onOpen: (id: string) => void }) {
  const [adding, setAdding] = useState(false);
  return (
    <Section
      title={<>{t("training.collections")} <Info text={t("training.collectionsHelp")} /></>}
      sub={t("training.collectionsSub")}
      action={<Button variant="primary" onClick={() => setAdding(true)}>{t("training.new")}</Button>}
      flush
    >
      {list.length === 0 ? (
        <div className="p-5"><Empty title={t("training.none")} sub={t("training.noneSub")} /></div>
      ) : (
        <ul>
          {list.map((c) => (
            <CollectionRow key={c.id} c={c} selected={c.id === selected} onOpen={() => onOpen(c.id)} />
          ))}
        </ul>
      )}
      {adding ? <NewCollection onDone={(id) => { setAdding(false); if (id) onOpen(id); }} /> : null}
    </Section>
  );
}
