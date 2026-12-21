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

/** The times a channel slot list ("daily 18:00", "mon,thu 09:30") gives on one day. */
export function slotsOn(day: string, slots: string[]): string[] {
  const times = slots.flatMap((s) => {
    const [days, time] = s.split(" ");
    return days === "daily" || days.split(",").includes(weekdayOf(day)) ? [time] : [];
  });
  return [...new Set(times)].sort();
}

/** Where an upload's UTC publish time falls on the channel's clock. */
export function localParts(iso: string, timeZone: string): { day: string; time: string } {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      .formatToParts(new Date(iso)).map((x) => [x.type, x.value]),
  );
  return { day: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

export const today = (timeZone: string) => localParts(new Date().toISOString(), timeZone).day;
