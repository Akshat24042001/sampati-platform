import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CheckChip, Checkbox } from "./checkbox";

const noop = (): void => undefined;

describe("themed checkbox", () => {
  it("keeps a real checkbox for keyboards and screen readers, with a drawn box", () => {
    const off = renderToStaticMarkup(<Checkbox checked={false} onChange={noop}>Agree</Checkbox>);
    expect(off).toContain('type="checkbox"');
    expect(off).toContain("sr-only");
    expect(off).toContain("border-line");
    expect(off).not.toContain("<svg");
    const on = renderToStaticMarkup(<Checkbox checked onChange={noop}>Agree</Checkbox>);
    expect(on).toContain("bg-ink");
    expect(on).toContain("<svg");
  });
  it("says why it is disabled, as text and as the title", () => {
    const html = renderToStaticMarkup(<Checkbox checked={false} onChange={noop} disabledReason="Switch the camera on first.">Agree</Checkbox>);
    expect(html).toContain("disabled");
    expect(html).toContain('title="Switch the camera on first."');
    expect(html.match(/Switch the camera on first\./g)).toHaveLength(2);
  });
  it("shows a picked chip with a check mark", () => {
    expect(renderToStaticMarkup(<CheckChip checked onChange={noop}>Helmet</CheckChip>)).toContain("<svg");
    expect(renderToStaticMarkup(<CheckChip checked={false} onChange={noop}>Helmet</CheckChip>)).not.toContain("<svg");
  });
});
