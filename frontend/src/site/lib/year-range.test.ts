import { describe, expect, it } from "vitest";

import { yearRange } from "./year-range";

describe("yearRange", () => {
  it("shows both years", () => expect(yearRange(2018, 2022)).toBe("2018–2022"));

  it("reads a missing or null end year as ongoing", () => {
    expect(yearRange(2022)).toBe("2022–present");
    expect(yearRange(2022, null)).toBe("2022–present");
  });

  it("shows a lone end year, and nothing when both are missing", () => {
    expect(yearRange(undefined, 2020)).toBe("2020");
    expect(yearRange()).toBeNull();
  });
});
