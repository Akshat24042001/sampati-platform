"use client";

import { Loading } from "@/components/ui/loading";
import { useEffect, useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Empty } from "@/components/ui/section";
import { Sheet } from "@/components/ui/sheet";
import type { PpeItem } from "@/features/ppe/queries";
import { DAY_TIME, formatWhen, t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { keyAction, markedCount, MARKS, nextUnmarked } from "./logic";
import { usePicture, useSamples, useSetMark, type Mark, type Sample } from "./queries";
import { itemName } from "@/features/ppe/names";

const MARK_STYLE: Record<Mark, string> = {
  yes: "border-forest bg-forest text-white",
  no: "border-bad bg-bad text-white",
  unsure: "border-ink bg-ink text-white",
};

function Picture({ sampleId }: { sampleId: string }) {
  const picture = usePicture(sampleId);
  useEffect(() => () => {
    if (picture.data) URL.revokeObjectURL(picture.data);
  }, [picture.data]);
  if (picture.isError) return <p className="p-8 text-center text-soft">{t("training.pictureGone")}</p>;
  if (!picture.data) return <Loading label={t("app.loading")} className="justify-center p-8" />;
  // eslint-disable-next-line @next/next/no-img-element -- a blob address, not a file Next can optimise
  return <img src={picture.data} alt={t("training.pictureAlt")} className="mx-auto max-h-[60vh] w-auto max-w-full rounded-card object-contain" />;
}

export function MarkButtons({ sample, item, focused, onMark }: { sample: Sample; item: PpeItem; focused: boolean; onMark: (value: Mark) => void }) {
  const current = sample.labels[item.id];
  return (
    <div className={cn("flex flex-wrap items-center gap-2 rounded-control border p-2", focused ? "border-forest ring-2 ring-forest/30" : "border-line")}>
      <span className="min-w-28 flex-1 font-semibold">{itemName(item.name)}</span>
      {MARKS.map((value, n) => (
        <button
          key={value}
          type="button"
          aria-pressed={current === value}
          onClick={() => onMark(value)}
          className={cn("min-h-11 min-w-24 rounded-control border px-3 text-sm font-semibold", current === value ? MARK_STYLE[value] : "border-line bg-card text-ink hover:bg-forest/5")}
        >
          {t(`training.marks.${value}`)} <span className="ml-1 text-xs opacity-70">{n + 1}</span>
        </button>
      ))}
    </div>
  );
}

export function Marker({ collectionId, items, onClose }: { collectionId: string; items: PpeItem[]; onClose: () => void }) {
  const samples = useSamples(collectionId);
  const mark = useSetMark(collectionId);
  const [at, setAt] = useState(0);
  const [focus, setFocus] = useState(0);
  const list = samples.data ?? [];
  const ids = items.map((i) => i.id);
  const sample = list[Math.min(at, Math.max(0, list.length - 1))];

  function move(to: number): void {
    if (list.length === 0) return;
    setAt((to + list.length) % list.length);
    setFocus(0);
  }

  function put(item: PpeItem, value: Mark): void {
    if (!sample) return;
    mark.mutate({ sampleId: sample.id, itemId: item.id, value }, { onError: (e) => notify(e.message, "error") });
    const index = items.indexOf(item);
    if (index < items.length - 1) setFocus(index + 1);
    else move(at + 1);
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent): void {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement || e.metaKey || e.ctrlKey) return;
      const action = keyAction(e.key);
      if (action === null) return;
      e.preventDefault();
      if (action.kind === "mark" && items[focus]) put(items[focus], action.value);
      else if (action.kind === "next") move(at + 1);
      else if (action.kind === "prev") move(at - 1);
      else if (action.kind === "skip") move(nextUnmarked(list, ids, at));
      else if (action.kind === "item") setFocus(Math.max(0, Math.min(items.length - 1, focus + action.step)));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const done = markedCount(list, ids);
  const nav = sample && items.length > 0 ? (
    <div className="flex w-full flex-wrap justify-between gap-2">
      <Button onClick={() => move(at - 1)}>{t("training.previous")}</Button>
      <Button onClick={() => move(nextUnmarked(list, ids, at))}>{t("training.skip")}</Button>
      <Button onClick={() => move(at + 1)}>{t("training.next")}</Button>
    </div>
  ) : undefined;
  return (
    <Sheet open xl title={t("training.marking")} description={list.length ? tf("training.progress", { done, total: list.length }) : undefined} onClose={onClose} footer={nav}>
      {items.length === 0 ? (
        <Empty title={t("training.noItems")} sub={t("training.noItemsSub")} />
      ) : !sample ? (
        <Empty title={t("training.noPictures")} sub={t("training.noPicturesSub")} />
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-line" aria-hidden>
              <div className="h-full bg-forest" style={{ width: `${(done / list.length) * 100}%` }} />
            </div>
            <Info text={t("training.keysHelp")} />
          </div>
          <Picture sampleId={sample.id} />
          <p className="text-center text-sm text-soft">{tf("training.pictureOf", { n: at + 1, total: list.length, time: formatWhen(new Date(sample.taken_at), DAY_TIME) })}</p>
          <div className="flex flex-col gap-2">
            {items.map((item, n) => (
              <MarkButtons key={item.id} sample={sample} item={item} focused={n === focus} onMark={(v) => put(item, v)} />
            ))}
          </div>
        </div>
      )}
    </Sheet>
  );
}
