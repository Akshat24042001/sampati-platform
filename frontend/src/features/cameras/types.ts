import type { components } from "@/lib/api-types";

export type Camera = components["schemas"]["CameraOut"];
export type CameraTest = components["schemas"]["CameraTestOut"];
export type CameraTestRequest = components["schemas"]["CameraTestIn"];
export type CameraCreate = components["schemas"]["CameraCreate"];
export type FoundCamera = components["schemas"]["FoundCamera"];
export type CameraUpdate = components["schemas"]["CameraUpdate"];

/** What the person types in step 1. Port is text while typing. */
export interface AddressForm {
  name: string;
  host: string;
  port: string;
  subPath: string;
  mainPath: string;
  username: string;
  password: string;
}

export type TestState =
  | { kind: "idle" }
  | { kind: "running" }
  | { kind: "ok"; result: CameraTest }
  | { kind: "failed"; reason: string; message?: string };

export type WizardStep = "address" | "test" | "privacy";
