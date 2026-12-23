import { createElement } from "react";
import { Ban, CameraOff, Clock, DoorOpen, HardHat, Users, UserCheck, UserX, Timer, type LucideIcon } from "lucide-react";
import { PPE_MEASURE, STILL_MEASURE, ZONE_MEASURE, type TemplateId } from "./sentence";

const HEALTH_MEASURE = "camera_health";

export const TEMPLATE_ICONS: Record<TemplateId, LucideIcon> = {
  restricted: Ban,
  staffed: UserCheck,
  keep_clear: DoorOpen,
  no_lone: UserX,
  crowded: Users,
  still: Timer,
  ppe: HardHat,
};

/** The icon for a saved rule. A "more than 0 people" rule is a restricted area. */
export function ruleIcon(measure: string, compare: string, value: number): LucideIcon {
  if (measure === PPE_MEASURE) return HardHat;
  if (measure === STILL_MEASURE) return Timer;
  if (measure === HEALTH_MEASURE) return CameraOff;
  if (measure === ZONE_MEASURE) return (compare === "gt" && value === 0) || (compare === "gte" && value === 1) ? Ban : Users;
  return Clock;
}

/** The rule icon as an element, for places that only have the numbers. */
export function RuleGlyph({ measure, compare, value }: { measure: string; compare: string; value: number }) {
  return createElement(ruleIcon(measure, compare, value), { className: "size-5", "aria-hidden": true });
}
