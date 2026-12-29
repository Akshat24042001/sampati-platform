"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet } from "@/components/ui/sheet";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { AccessFields, type Levels } from "./access-fields";
import { addProblem, limitsOrNull, MAX_USERNAME, MIN_PASSWORD, rolesFor, type Me, type Role } from "./logic";
import { PasswordField } from "./password-field";
import { useAccessChoices, useAddPerson } from "./queries";
import { RoleField } from "./role-field";

const FORM_ID = "user-add-form";
const DEFAULT_ROLE: Role = "Viewer";

export function AddPersonForm({ me, onDone }: { me: Me; onDone: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>(DEFAULT_ROLE);
  const [features, setFeatures] = useState<Levels>({});
  const [cameraIds, setCameraIds] = useState<string[] | null>(null);
  const choices = useAccessChoices().data;
  const add = useAddPerson();
  const blocked = addProblem(username, password);

  function submit(): void {
    if (blocked !== null || add.isPending) return;
    add.mutate(
      { username: username.trim(), password, role, features: limitsOrNull(features), camera_ids: cameraIds },
      {
        onSuccess: (person) => {
          notify(tf("users.added", { name: person.username }));
          onDone();
        },
        onError: (e) => notify(e.message, "error"),
      },
    );
  }

  return (
    <Sheet
      open
      title={t("users.add")}
      description={t("users.addSub")}
      dirty={username !== "" || password !== "" || role !== DEFAULT_ROLE}
      onClose={onDone}
      footer={
        <>
          <Button type="button" onClick={onDone}>{t("common.cancel")}</Button>
          <Button type="submit" form={FORM_ID} variant="primary" disabled={blocked !== null || add.isPending}>
            {add.isPending ? t("common.saving") : t("users.add")}
          </Button>
        </>
      }
    >
      <form
        id={FORM_ID}
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <div className="flex flex-col gap-1">
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {t("users.name")}
            <Input autoComplete="off" autoCapitalize="none" maxLength={MAX_USERNAME} value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <p className="text-sm text-soft">{t("users.nameHelp")}</p>
        </div>
        <RoleField value={role} choices={rolesFor(me)} onChange={(r) => { setRole(r); setFeatures({}); setCameraIds(null); }} />
        <PasswordField label={t("users.password")} value={password} onChange={setPassword} />
        <AccessFields role={role} choices={choices} features={features} cameraIds={cameraIds} onFeatures={setFeatures} onCameras={setCameraIds} />
        {blocked ? <p className="text-sm text-soft">{tf(blocked, { count: MIN_PASSWORD })}</p> : null}
      </form>
    </Sheet>
  );
}
