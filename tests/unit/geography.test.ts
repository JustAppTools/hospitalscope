import { describe, expect, it } from "vitest";
import {
  greatCircleKm,
  isCoordinates,
  nearestEligibleFacility,
} from "../../src/domain/geography";
import { hospital, point } from "../fixtures";

describe("coordinate validity", () => {
  it.each([
    null,
    {},
    { latitude: 0 },
    point(0, 91),
    point(-181),
    point(Infinity),
    point(0, NaN),
    { latitude: "0", longitude: 0 },
  ])("rejects %j", (value) => {
    expect(isCoordinates(value)).toBe(false);
  });
  it("accepts poles, antimeridian and zero coordinates", () => {
    expect(
      [point(-180, 90), point(180, -90), point(0)].every(isCoordinates),
    ).toBe(true);
  });
  it("raises a descriptive error instead of imputing a missing coordinate", () => {
    expect(() =>
      greatCircleKm({} as ReturnType<typeof point>, point(1)),
    ).toThrow(/valid latitude/);
    expect(() => nearestEligibleFacility(point(NaN), [])).toThrow(
      /valid population location/,
    );
    expect(() =>
      nearestEligibleFacility(point(0), [hospital("bad", 181)]),
    ).toThrow(/valid latitude/);
  });
});

describe("great-circle distance in kilometers", () => {
  it("matches an independent meridian arc calculation", () => {
    expect(greatCircleKm(point(0), point(0, 1))).toBeCloseTo(111.1950802335, 8);
  });
  it("matches geometric quarter and half circumferences", () => {
    expect(greatCircleKm(point(0), point(90))).toBeCloseTo(
      10007.55722101796,
      7,
    );
    expect(greatCircleKm(point(0), point(180))).toBeCloseTo(
      20015.114442035923,
      7,
    );
  });
  it("matches an independently calculated spherical cosine reference between Dallas and Houston", () => {
    expect(
      greatCircleKm(point(-96.797, 32.777), point(-95.3698, 29.7604)),
    ).toBeCloseTo(361.807307363, 8);
  });
  it("wraps the antimeridian, is symmetric and returns zero at coincident locations", () => {
    expect(greatCircleKm(point(179), point(-179))).toBeCloseTo(
      222.390160467,
      8,
    );
    expect(greatCircleKm(point(179), point(-179))).toBe(
      greatCircleKm(point(-179), point(179)),
    );
    expect(greatCircleKm(point(0, 90), point(150, 90))).toBe(0);
  });
});

describe("nearest eligible facility", () => {
  it("ignores unavailable and unknown facilities", () => {
    const facilities = [
      hospital("unavailable", 1, "unavailable"),
      hospital("unknown", 1, "unknown"),
      hospital("available", 3),
    ];
    expect(nearestEligibleFacility(point(1), facilities)).toMatchObject({
      facilityId: "available",
    });
  });
  it("chooses the lowest stable ID for ties regardless of input order", () => {
    const facilities = [hospital("z", -1), hospital("a", 1)];
    expect(nearestEligibleFacility(point(0), facilities)).toEqual(
      nearestEligibleFacility(point(0), [...facilities].reverse()),
    );
    expect(nearestEligibleFacility(point(0), facilities)).toMatchObject({
      facilityId: "a",
    });
  });
  it("returns an explicit result for an empty or ineligible network", () => {
    expect(nearestEligibleFacility(point(0), []).kind).toBe(
      "no-eligible-facility",
    );
    expect(
      nearestEligibleFacility(point(0), [hospital("a", 0, "unknown")]).kind,
    ).toBe("no-eligible-facility");
  });
});
