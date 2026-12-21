import { describe, expect, it } from "vitest";
import { addDays, localParts, monthGrid, shiftMonth, slotsOn, weekDays, weekdayOf } from "./calendar";

describe("calendar", () => {
  it("adds days across month and year ends", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
    expect(weekdayOf("2026-12-21")).toBe("mon");
  });

  it("starts weeks on Monday", () => {
    expect(weekDays("2026-12-27")).toEqual(["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"]);
    expect(weekDays("2026-12-21")[0]).toBe("2026-12-21");
  });

  it("fills the month grid with whole weeks", () => {
    const grid = monthGrid("2026-12-15"); // 1 Dec 2026 is a Tuesday, 31 Dec a Thursday
    expect(grid[0][0]).toBe("2026-11-30");
    expect(grid.at(-1)![6]).toBe("2027-01-03");
    expect(grid.every((w) => w.length === 7)).toBe(true);
    expect(monthGrid("2026-02-10").length).toBe(5); // Feb 2026 starts on a Sunday: Mon 26 Jan .. Sun 1 Mar
    expect(shiftMonth("2026-12-15", 1)).toBe("2027-01-01");
    expect(shiftMonth("2026-01-31", -1)).toBe("2025-12-01");
  });

  it("reads channel slots", () => {
    expect(slotsOn("2026-12-21", ["daily 18:00"])).toEqual(["18:00"]);
    expect(slotsOn("2026-12-21", ["mon,thu 09:30", "daily 18:00"])).toEqual(["09:30", "18:00"]);
    expect(slotsOn("2026-12-22", ["mon,thu 09:30"])).toEqual([]);
    expect(slotsOn("2026-12-22", ["sat 18:00", "sat 18:00"])).toEqual([]);
  });

  it("puts a UTC time on the channel clock", () => {
    expect(localParts("2026-12-25T12:30:00Z", "Asia/Kolkata")).toEqual({ day: "2026-12-25", time: "18:00" });
    expect(localParts("2026-12-25T20:00:00Z", "Asia/Kolkata")).toEqual({ day: "2026-12-26", time: "01:30" });
  });
});
