/** Day math for the calendar. A day is "YYYY-MM-DD" and a time is "HH:MM", both in the channel's timezone. */

const WEEKDAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
const at = (day: string) => new Date(`${day}T12:00:00Z`); // noon UTC: the same calendar day in every timezone
const text = (d: Date) => d.toISOString().slice(0, 10);

export const addDays = (day: string, n: number) => text(new Date(at(day).getTime() + n * 86_400_000));
export const weekdayOf = (day: string) => WEEKDAYS[at(day).getUTCDay()];

export const weekStart = (day: string) => addDays(day, -((at(day).getUTCDay() + 6) % 7)); // weeks start on Monday
export const weekDays = (day: string) => Array.from({ length: 7 }, (_, i) => addDays(weekStart(day), i));

/** Rows of 7 days covering the month of `day`, with the days around it that fill the first and last week. */
export function monthGrid(day: string): string[][] {
  const first = `${day.slice(0, 7)}-01`;
  const next = at(first);
  next.setUTCMonth(next.getUTCMonth() + 1);
  const rows: string[][] = [];
  for (let d = weekStart(first); d < text(next); d = addDays(d, 7)) rows.push(weekDays(d));
  return rows;
}

export const shiftMonth = (day: string, n: number) => {
  const d = at(`${day.slice(0, 7)}-01`);
  d.setUTCMonth(d.getUTCMonth() + n);
  return text(d);
};

/** Where an upload's UTC publish time falls on the channel's clock. */
export function localParts(iso: string, timeZone: string): { day: string; time: string } {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      .formatToParts(new Date(iso)).map((x) => [x.type, x.value]),
  );
  return { day: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

export const today = (timeZone: string) => localParts(new Date().toISOString(), timeZone).day;

/** "HH:MM" (24-hour) <-> 12-hour parts, for the time picker. */
export const to24 = (h12: number, minute: string, pm: boolean) => `${String((h12 % 12) + (pm ? 12 : 0)).padStart(2, "0")}:${minute}`;
export function from24(time: string): { h12: number; minute: string; pm: boolean } {
  const [h, m] = time.split(":").map(Number);
  return { h12: h % 12 || 12, minute: String(m).padStart(2, "0"), pm: h >= 12 };
}
