"use client";

import { Row, Section } from "@/components/ui/section";
import { useAiUse } from "./queries";
import { TEXT } from "./texts";

/** Questions asked to Claude in the last 30 days and about what they cost. */
export function AiUseBox() {
  const use = useAiUse();
  return (
    <Section flush title={TEXT.aiUse} sub={TEXT.aiUseSub}>
      {use.isError && <p role="alert" className="px-4 py-3">{TEXT.loadFailed}</p>}
      {use.data && (
        <>
          <Row title={TEXT.aiQuestions}><span className="font-semibold tabular-nums">{use.data.questions}</span></Row>
          <Row title={TEXT.aiUnanswered}><span className="font-semibold tabular-nums">{use.data.unanswered}</span></Row>
          <Row title={TEXT.aiCost}><span className="font-semibold tabular-nums">Rs {use.data.rupees.toFixed(2)}</span></Row>
        </>
      )}
    </Section>
  );
}
