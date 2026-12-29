"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, MessageCircle, Send, type LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Loading } from "@/components/ui/loading";
import { Badge, IconBox, Section } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { serverText, t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { useChangeSetting } from "./queries";

export type AlertApp = components["schemas"]["AlertAppOut"];
export const ALERT_APP_KEYS: Record<AlertApp["app"], string> = {
  telegram: "alert.telegram_enabled",
  whatsapp: "alert.whatsapp_enabled",
};
const APPS_QUERY = ["alert-apps"] as const;
const LOOK: Record<AlertApp["app"], { name: string; icon: LucideIcon }> = {
  telegram: { name: "Telegram", icon: Send },
  whatsapp: { name: "WhatsApp", icon: MessageCircle },
};

async function fetchApps(): Promise<AlertApp[]> {
  const result = await api<AlertApp[]>("/alert-apps");
  if (!result.ok) throw new Error(result.error);
  return result.data;
}

async function sendTest(app: AlertApp["app"]): Promise<void> {
  const result = await api<unknown>(`/alert-apps/${app}/test`, { method: "POST" });
  if (!result.ok) throw new Error(result.error);
}

/** Set up and switched on: only then does an alert go there. */
export const sends = (a: AlertApp): boolean => a.enabled && a.ready;

export function AlertAppRow({ app: a, busy, testing, onSwitch, onTest }: { app: AlertApp; busy: boolean; testing: boolean; onSwitch: (on: boolean) => void; onTest: () => void }) {
  const { name, icon: Icon } = LOOK[a.app];
  return (
    <li className="flex flex-col gap-2 border-t border-line px-4 py-3 first:border-t-0">
      <div className="flex flex-wrap items-center gap-3">
        <IconBox><Icon className="size-4" aria-hidden /></IconBox>
        <span className="font-medium">{name}</span>
        <Badge>{t(!a.ready ? "alertApps.notReady" : a.enabled ? "alertApps.on" : "alertApps.off")}</Badge>
        <div className="ml-auto flex items-center gap-3">
          {a.ready && <Button disabled={testing} onClick={onTest}>{t(testing ? "alertApps.testing" : "alertApps.test")}</Button>}
          <Switch label={tf("alertApps.switch", { name })} checked={sends(a)} disabled={busy || !a.ready} onChange={onSwitch} />
        </div>
      </div>
      {!a.ready && <p className="text-sm text-soft">{t("alertApps.fill")}</p>}
    </li>
  );
}

/** Telegram, WhatsApp or both. An app stays locked until Aivaura has filled in its account (D63, D66). */
export function AlertApps() {
  const client = useQueryClient();
  const apps = useQuery({ queryKey: APPS_QUERY, queryFn: fetchApps });
  const change = useChangeSetting();
  const test = useMutation({
    mutationFn: sendTest,
    onSuccess: () => notify(t("alertApps.testSent")),
    onError: (e) => notify(serverText(e.message), "error"),
  });
  const flip = (a: AlertApp, on: boolean) =>
    change.mutate({ key: ALERT_APP_KEYS[a.app], value: on, reason: "" }, {
      onSuccess: () => {
        notify(tf(on ? "alertApps.turnedOn" : "alertApps.turnedOff", { name: LOOK[a.app].name }));
        void client.invalidateQueries({ queryKey: APPS_QUERY });
      },
      onError: (e) => notify(serverText(e.message), "error"),
    });
  return (
    <Section flush title={<><BellRing className="size-4 text-soft" aria-hidden />{t("alertApps.title")}</>} sub={t("alertApps.sub")}>
      {apps.isPending && <Loading label={t("settings.loading")} className="justify-center p-4" />}
      {apps.isError && <p role="alert" className="p-4 text-bad-text">{t("settings.loadFailed")}</p>}
      {apps.data && (
        <ul>
          {apps.data.map((a) => (
            <AlertAppRow
              key={a.app}
              app={a}
              busy={change.isPending}
              testing={test.isPending && test.variables === a.app}
              onSwitch={(on) => flip(a, on)}
              onTest={() => test.mutate(a.app)}
            />
          ))}
        </ul>
      )}
      {apps.data && !apps.data.some(sends) && <p role="status" className="border-t border-line px-4 py-3 text-sm text-short-text">{t("alertApps.none")}</p>}
    </Section>
  );
}
