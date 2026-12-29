"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge, Row, Section } from "@/components/ui/section";
import { confirmAction, notify } from "@/lib/notify";
import type { Secret } from "./logic";
import { usePutAccount } from "./queries";
import { ACCOUNT_NAME, TEXT } from "./texts";

function AccountRow({ secret }: { secret: Secret }) {
  const [value, setValue] = useState("");
  const put = usePutAccount();
  const label = ACCOUNT_NAME[secret.name] ?? secret.name;

  function send(next: string): void {
    put.mutate(
      { name: secret.name, value: next },
      { onSuccess: () => { setValue(""); notify(TEXT.accountSaved); }, onError: (e) => notify(e.message, "error") },
    );
  }
  async function remove(): Promise<void> {
    if (await confirmAction({ title: TEXT.removeTitle, body: TEXT.removeBody, confirm: TEXT.remove })) send("");
  }

  const state = secret.is_set ? <Badge tone="ok">{TEXT.set}</Badge> : <Badge>{TEXT.notSet}</Badge>;
  return (
    <Row title={<>{label} {state}</>} sub={secret.hint ? `${TEXT.endsWith} ${secret.hint}` : undefined}>
      <Input type="password" autoComplete="off" aria-label={`${TEXT.newValue}: ${label}`} placeholder={TEXT.newValue} value={value} onChange={(e) => setValue(e.target.value)} />
      <Button type="button" disabled={value.trim() === "" || put.isPending} onClick={() => send(value)}>{put.isPending ? TEXT.saving : TEXT.set}</Button>
      {secret.is_set ? <Button type="button" disabled={put.isPending} onClick={() => void remove()}>{TEXT.remove}</Button> : null}
    </Row>
  );
}

export function Accounts({ secrets }: { secrets: Secret[] }) {
  return (
    <Section flush title={TEXT.accounts} sub={TEXT.accountsSub}>
      {secrets.map((s) => <AccountRow key={s.name} secret={s} />)}
    </Section>
  );
}
