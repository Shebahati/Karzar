import { describe, expect, it } from "vitest";
import {
  STORE_GEO,
  STORE_GOOGLE_DIRECTIONS_URL,
  STORE_MAPS_URL,
  STORE_NESHAN_DIRECTIONS_URL,
  STORE_NESHAN_EMBED_URL,
} from "../store-location";

describe("store contact navigation links", () => {
  it("uses the owner's confirmed Neshan place link, not an unverified hash route", () => {
    expect(STORE_NESHAN_DIRECTIONS_URL).toBe(STORE_MAPS_URL);
    expect(STORE_NESHAN_DIRECTIONS_URL).toBe("https://nshn.ir/71_bvEA-_xO63F");
    expect(STORE_NESHAN_DIRECTIONS_URL).not.toContain("/dir/currentLocation/");
  });

  it("uses Google's published Maps URLs directions contract with identical coordinates", () => {
    const url = new URL(STORE_GOOGLE_DIRECTIONS_URL);
    expect(url.protocol).toBe("https:");
    expect(url.hostname).toBe("www.google.com");
    expect(url.pathname).toBe("/maps/dir/");
    expect(url.searchParams.get("api")).toBe("1");
    expect(url.searchParams.get("destination")).toBe(
      `${STORE_GEO.latitude},${STORE_GEO.longitude}`,
    );
    expect(url.searchParams.get("travelmode")).toBe("driving");
    expect(url.searchParams.get("dir_action")).toBe("navigate");
    expect(url.searchParams.has("origin")).toBe(false);
  });

  it("keeps the exact published Neshan embed coordinates unchanged", () => {
    expect(STORE_NESHAN_EMBED_URL).toContain(
      `/${STORE_GEO.latitude}/${STORE_GEO.longitude}`,
    );
  });
});
