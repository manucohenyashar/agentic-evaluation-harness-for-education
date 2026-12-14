import { DateText } from "./ui/format";

/**
 * A recorded instant to the second (a job's start, a log line), in the console's one date
 * format (FR-UI-70: "9 Dec 2026, 20:38:57"), keeping the recorded instant for inspection.
 */
export function ShortTimestamp({ value, className, missing = "Not recorded" }: {
  value: string | null | undefined;
  className?: string;
  missing?: string;
}) {
  return <DateText value={value} seconds className={className} missing={missing} />;
}
