import { t, tf, type TextKey } from "@/lib/i18n";

/** Hours where the greeting changes: before noon morning, before 5 pm afternoon, else evening. */
const NOON = 12;
const EVENING = 17;

export function greetingKey(hour: number): TextKey {
  if (hour < NOON) return "today.greetMorning";
  if (hour < EVENING) return "today.greetAfternoon";
  return "today.greetEvening";
}

/** "Good evening, Akshat. Here is what needs you..." or the plain line when nobody is signed in. */
export function greetingLine(username: string | undefined, hour: number): string {
  if (!username) return t("today.sub");
  const name = username.charAt(0).toUpperCase() + username.slice(1);
  return tf("today.greetSub", { greeting: tf(greetingKey(hour), { name }) });
}
