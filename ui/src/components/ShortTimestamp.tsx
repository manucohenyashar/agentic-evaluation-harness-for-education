const shortDateTime = new Intl.DateTimeFormat(undefined, {
  year: "numeric", month: "short", day: "numeric",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});

/** Display local time through seconds, while retaining the recorded instant for inspection. */
export function ShortTimestamp({ value, className, missing = "Not recorded" }: {
  value: string | null | undefined;
  className?: string;
  missing?: string;
}) {
  // Old stored timestamps without an offset are UTC, as on the server.
  const instant = value && /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?$/.test(value)
    ? `${value.replace(" ", "T")}Z` : value;
  const stamp = instant ? Date.parse(instant) : NaN;
  if (!instant || Number.isNaN(stamp)) return <span className={className}>{missing}</span>;
  return (
    <time className={className} dateTime={instant} title={value ?? undefined}>
      {shortDateTime.format(stamp)}
    </time>
  );
}
