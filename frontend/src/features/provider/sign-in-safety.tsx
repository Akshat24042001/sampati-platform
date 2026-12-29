"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Section } from "@/components/ui/section";
import { notify } from "@/lib/notify";
import { MIN_PASSWORD, type Codes } from "./logic";
import { useChangePassword, useNewCodes } from "./queries";
import { TEXT } from "./texts";

function OnceOnly({ codes }: { codes: Codes }) {
  return (
    <div role="status" className="flex flex-col gap-2 rounded-control bg-shortbg p-3 text-sm text-short-text">
      <b>{TEXT.codesOnce}</b>
      <span>{TEXT.phoneKey}: <code className="break-all font-semibold">{codes.secret}</code></span>
      <span>{TEXT.recovery}: <code className="break-all font-semibold">{codes.recovery_code}</code></span>
    </div>
  );
}

export function SignInSafety() {
  const [password, setPassword] = useState("");
  const [next, setNext] = useState("");
  const change = useChangePassword();
  const codes = useNewCodes();
  const failed = (e: Error): void => { notify(e.message, "error"); };
  const done = (): void => { setPassword(""); setNext(""); };

  return (
    <Section title={TEXT.security}>
      <div className="flex flex-col gap-4">
        <label className="flex max-w-sm flex-col gap-1 text-sm font-semibold">
          {TEXT.password}
          <Input type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <div className="flex flex-wrap items-end gap-3 border-t border-line pt-4">
          <label className="flex min-w-60 flex-1 flex-col gap-1 text-sm font-semibold">
            {TEXT.newPassword}
            <Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
            <span className="font-normal text-soft">{TEXT.newPasswordHelp}</span>
          </label>
          <Button
            type="button"
            disabled={password === "" || next.length < MIN_PASSWORD || change.isPending}
            onClick={() => change.mutate({ password, new_password: next }, { onSuccess: () => { done(); notify(TEXT.passwordChanged); }, onError: failed })}
          >
            {TEXT.changePassword}
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <p className="min-w-60 flex-1 text-sm text-soft">{TEXT.newCodesHelp}</p>
          <Button type="button" disabled={password === "" || codes.isPending} onClick={() => codes.mutate(password, { onSuccess: done, onError: failed })}>
            {TEXT.newCodes}
          </Button>
        </div>
        {codes.data ? <OnceOnly codes={codes.data} /> : null}
      </div>
    </Section>
  );
}
