import type { AddressForm, Camera, CameraCreate, CameraTest, CameraTestRequest, CameraUpdate } from "./types";

const DEFAULT_PORT = "554";
const PORT_MIN = 1;
const PORT_MAX = 65535;

export function emptyForm(): AddressForm {
  return { name: "", host: "", port: DEFAULT_PORT, subPath: "", mainPath: "", username: "", password: "" };
}

/** Edit starts from the saved camera. The password stays blank, so the saved one is kept. */
export function formOf(camera: Camera): AddressForm {
  return {
    name: camera.name,
    host: camera.host ?? "",
    port: String(camera.port ?? DEFAULT_PORT),
    subPath: camera.sub_path ?? "",
    mainPath: camera.main_path ?? "",
    username: camera.username ?? "",
    password: "",
  };
}

export function portOf(form: AddressForm): number | null {
  const port = Number(form.port);
  return Number.isInteger(port) && port >= PORT_MIN && port <= PORT_MAX ? port : null;
}

/** Step 1 can go on when the needed fields are there. A saved camera keeps its password. */
export function addressComplete(form: AddressForm, editing: boolean): boolean {
  const hasPassword = editing || form.password !== "";
  return (
    form.name.trim() !== "" && form.host.trim() !== "" && form.username !== "" && hasPassword && portOf(form) !== null
  );
}

export function testRequest(form: AddressForm, cameraId: string | null): CameraTestRequest {
  return {
    camera_id: cameraId,
    host: form.host.trim(),
    port: portOf(form),
    sub_path: form.subPath,
    username: form.username,
    password: form.password === "" ? null : form.password,
  };
}

/** The stream paths the test found, unless the person typed their own. */
export function withPaths(form: AddressForm, found: CameraTest): AddressForm {
  return { ...form, subPath: form.subPath || (found.sub_path ?? ""), mainPath: form.mainPath || (found.main_path ?? "") };
}

export function createBody(form: AddressForm, privacyConfirmed: boolean): CameraCreate {
  return {
    name: form.name.trim(),
    host: form.host.trim(),
    port: portOf(form) ?? Number(DEFAULT_PORT),
    main_path: form.mainPath,
    sub_path: form.subPath,
    username: form.username,
    password: form.password,
    enabled: true,
    privacy_confirmed: privacyConfirmed,
  };
}

/** Edit sends the password only when a new one was typed. */
export function updateBody(form: AddressForm): CameraUpdate {
  return {
    name: form.name.trim(),
    host: form.host.trim(),
    port: portOf(form),
    main_path: form.mainPath,
    sub_path: form.subPath,
    username: form.username,
    password: form.password === "" ? null : form.password,
  };
}
