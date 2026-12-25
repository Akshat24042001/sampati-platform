import { Button } from "@/components/ui/button";
import { t, tf, type TextKey } from "@/lib/i18n";
import type { CameraTest, TestState } from "./types";

const REASONS = ["unreachable", "wrong_login", "wrong_path", "timed_out", "codec_unsupported", "other_network"] as const;
const NETWORK_REASON = "network";

/** Plain words for a failure reason. An unknown reason gets the general sentence. */
export function reasonText(reason: string): string {
  if (reason === NETWORK_REASON) return t("cameras.test.network");
  const known = (REASONS as readonly string[]).includes(reason);
  return t((known ? `cameras.test.reason.${reason}` : "cameras.test.reason.other") as TextKey);
}

function Facts({ result }: { result: CameraTest }) {
  const fps = result.fps == null ? t("cameras.test.fpsUnknown") : String(Math.round(result.fps * 10) / 10);
  const rows: [TextKey, string][] = [
    ["cameras.test.codec", (result.codec ?? "").toUpperCase()],
    ["cameras.test.size", tf("cameras.test.sizeValue", { width: result.width ?? 0, height: result.height ?? 0 })],
    ["cameras.test.fps", fps],
  ];
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-soft">{t(label)}</dt>
          <dd className="font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

interface Props {
  state: TestState;
  onTest: () => void;
}

/** Step 2: one test per click. Shows the picture and facts, or a plain reason. */
export function TestStep({ state, onTest }: Props) {
  const running = state.kind === "running";
  return (
    <div className="flex flex-col gap-3.5">
      <h3 className="text-[15px] font-semibold">{t("cameras.test.title")}</h3>
      <p className="text-sm text-soft">{t("cameras.test.intro")}</p>
      <div>
        <Button variant="primary" disabled={running} onClick={onTest}>
          {running ? t("cameras.test.running") : state.kind === "idle" ? t("cameras.test.run") : t("cameras.test.again")}
        </Button>
      </div>
      {state.kind === "failed" && (
        <p role="alert" className="rounded-control bg-badbg px-3 py-2 text-bad-text">
          <b>{t("cameras.test.failed")}.</b> {state.message ?? reasonText(state.reason)}
        </p>
      )}
      {state.kind === "ok" && (
        <div role="status" className="flex flex-col gap-2.5">
          <p className="rounded-control bg-okbg px-3 py-2 font-semibold text-ok-text">{t("cameras.test.ok")}</p>
          {state.result.image_base64 && (
            // eslint-disable-next-line @next/next/no-img-element -- a data URL, not a file Next can optimise
            <img
              alt={t("cameras.test.picture")}
              src={`data:image/jpeg;base64,${state.result.image_base64}`}
              className="max-h-72 w-auto max-w-full rounded-control border border-line"
            />
          )}
          <Facts result={state.result} />
          <p className="text-sm text-soft">{t("cameras.test.notStored")}</p>
        </div>
      )}
    </div>
  );
}
