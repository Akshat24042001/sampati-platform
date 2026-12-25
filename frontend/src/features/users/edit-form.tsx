"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Sheet } from "@/components/ui/sheet";
import { t, tf } from "@/lib/i18n";
import { confirmAction, notify } from "@/lib/notify";
import { locksFor, MIN_PASSWORD, rolesFor, type Me, type Person, type Role } from "./logic";
import { PasswordField } from "./password-field";
import { useChangePerson, useResetPassword } from "./queries";
import { RoleField } from "./role-field";

export function EditPersonForm({ person, me, people, onDone }: { person: Person; me: Me; people: Person[]; onDone: () => void }) {
  const [role, setRole] = useState(person.role);
  const [active, setActive] = useState(person.is_active);
  const [password, setPassword] = useState("");
  const change = useChangePerson();
  const reset = useResetPassword();
  const locks = locksFor(person, me, people);
  const changed = role !== person.role || active !== person.is_active;

  async function save(): Promise<void> {
    if (!changed || change.isPending) return;
    if (person.is_active && !active) {
      const yes = await confirmAction({
        title: tf("users.offTitle", { name: person.username }),
        body: t("users.offBody"),
        confirm: t("users.offConfirm"),
      });
      if (!yes) return;
    }
    change.mutate(
      {
        id: person.id,
        change: {
          role: role !== person.role ? (role as Role) : null,
          is_active: active !== person.is_active ? active : null,
        },
      },
      {
        onSuccess: () => {
          notify(tf("common.savedNamed", { name: person.username }));
          onDone();
        },
        onError: (e) => notify(e.message, "error"),
      },
    );
  }

  function setNewPassword(): void {
    reset.mutate(
      { id: person.id, password },
      {
        onSuccess: () => {
          setPassword("");
          notify(tf("users.passwordSet", { name: person.username }));
        },
        onError: (e) => notify(e.message, "error"),
      },
    );
  }

  return (
    <Sheet
      open
      title={tf("users.editTitle", { name: person.username })}
      dirty={changed || password !== ""}
      onClose={onDone}
      footer={
        <>
          <Button type="button" onClick={onDone}>{t("common.cancel")}</Button>
          <Button type="button" variant="primary" disabled={!changed || change.isPending} onClick={() => void save()}>
            {change.isPending ? t("common.saving") : t("users.save")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        {locks.all ? <p className="text-sm text-soft">{t(locks.all)}</p> : null}
        <RoleField value={role} choices={rolesFor(me)} lockedWhy={locks.role ? t(locks.role) : undefined} onChange={setRole} />
        <Checkbox checked={active} onChange={setActive} disabledReason={locks.off ? t(locks.off) : undefined}>
          {t("users.canSignIn")}
        </Checkbox>
        {locks.all ? null : (
          <div className="flex flex-col items-start gap-3 border-t border-line pt-4">
            <div className="w-full">
              <PasswordField label={t("users.newPassword")} value={password} onChange={setPassword} />
            </div>
            <p className="text-sm text-soft">{t(person.id === me.id ? "users.passwordSelf" : "users.passwordOthers")}</p>
            <Button type="button" disabled={password.length < MIN_PASSWORD || reset.isPending} onClick={setNewPassword}>
              {reset.isPending ? t("common.saving") : t("users.setPassword")}
            </Button>
          </div>
        )}
      </div>
    </Sheet>
  );
}
