import { describe, expect, it } from "vitest";
import {
  STORE_GEO,
  STORE_GOOGLE_DIRECTIONS_URL,
  STORE_MAPS_URL,
  STORE_NESHAN_DIRECTIONS_URL,
  STORE_NESHAN_EMBED_URL,
  STORE_NESHAN_EMBED_GEO,
} from "../store-location";

describe("store contact navigation links", () => {
  it("uses the owner's confirmed Neshan place link, not an unverified hash route", () => {
    expect(STORE_NESHAN_DIRECTIONS_URL).toBe(STORE_MAPS_URL);
    expect(STORE_NESHAN_DIRECTIONS_URL).toBe("https://nshn.ir/71_bvEA-_xO63F");
    expect(STORE_NESHAN_DIRECTIONS_URL).not.toContain("/dir/currentLocation/");
  });

  it("locks the owner's corrected KarZar Tools business coordinates, not Abzar moghiim", () => {
    expect(STORE_GEO).toEqual({
      latitude: 35.6873,
      longitude: 51.40428,
    });
    expect(STORE_GEO).not.toEqual(STORE_NESHAN_EMBED_GEO);
  });

  it("routes to KarZar Tools on Google's published Maps URLs contract", () => {
    const url = new URL(STORE_GOOGLE_DIRECTIONS_URL);
    expect(url.protocol).toBe("https:");
    expect(url.hostname).toBe("www.google.com");
    expect(url.pathname).toBe("/maps/dir/");
    expect(url.searchParams.get("api")).toBe("1");
    expect(url.searchParams.get("destination")).toBe(
      "35.6873,51.40428",
    );
    expect(url.searchParams.get("destination")).not.toBe(
      "35.687073995675725,51.404335992844516",
    );
    expect(url.searchParams.get("travelmode")).toBe("driving");
    expect(url.searchParams.get("dir_action")).toBe("navigate");
    expect(url.searchParams.has("origin")).toBe(false);
  });

  it("does not silently move the still-unverified Neshan iframe place marker", () => {
    expect(STORE_NESHAN_EMBED_GEO).toEqual({
      latitude: 35.687073995675725,
      longitude: 51.404335992844516,
    });
    expect(STORE_NESHAN_EMBED_URL).toContain(
      `/${STORE_NESHAN_EMBED_GEO.latitude}/${STORE_NESHAN_EMBED_GEO.longitude}`,
    );
    expect(STORE_NESHAN_EMBED_URL).toContain("711a38050ef9c20948d8dc88589869e0");
  });
});
