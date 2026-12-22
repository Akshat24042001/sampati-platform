import type { LucideIcon } from "lucide-react";
import { Ban, DoorOpen, Eye, EyeOff, Gauge, UserCheck, UserX } from "lucide-react";
import type { Purpose } from "./editor";

export const PURPOSE_ICON: Record<Purpose, LucideIcon> = {
  watch: Eye,
  restricted: Ban,
  staffed: UserCheck,
  keep_clear: DoorOpen,
  no_lone: UserX,
  capacity: Gauge,
  ignore: EyeOff,
};

export function PurposeIcon({ purpose, className = "size-4" }: { purpose: Purpose; className?: string }) {
  const Icon = PURPOSE_ICON[purpose];
  return <Icon className={className} aria-hidden />;
}
