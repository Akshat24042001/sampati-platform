import { Card } from "@/components/ui/card";
import { t, type TextKey } from "@/lib/i18n";

export function PlaceholderPage({ title, body }: { title: TextKey; body: TextKey }) {
  return (
    <>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">{t(title)}</h1>
      <Card>
        <p className="text-soft">{t(body)}</p>
      </Card>
    </>
  );
}
