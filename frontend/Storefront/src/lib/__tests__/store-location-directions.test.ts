import { describe, expect, it } from "vitest";
import {
  STORE_GEO,
  STORE_GOOGLE_DIRECTIONS_URL,
  STORE_GOOGLE_MAPS_FEATURE_ID,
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

  it("uses the exact KarZar business ID from the owner-supplied Google Maps place URL", () => {
    expect(STORE_GOOGLE_MAPS_FEATURE_ID).toBe(
      "0x3f8e01002501921b:0xf1af8e0b47b31b9f",
    );
    // Nearby Abzar moghiim is a different registered Google Maps business.
    expect(STORE_GOOGLE_MAPS_FEATURE_ID).not.toBe(
      "0x3f8e0122412edbb1:0x3c771d9d3cae8977",
    );
  });

  it("routes by the KarZar business entity, not by reverse-geocoded coordinates", () => {
    // Google's documented Places API directionsUri contains a 1s<feature-id>
    // entity target. No fixed origin or nearby point coordinates are used.
    const route = new URL(STORE_GOOGLE_DIRECTIONS_URL);
    expect(route.protocol).toBe("https:");
    expect(route.hostname).toBe("www.google.com");
    expect(route.pathname).toContain("/maps/dir/");
    expect(route.pathname).toContain(
      "1s0x3f8e01002501921b:0xf1af8e0b47b31b9f",
    );
    expect(route.pathname).toContain("!3e0");
    expect(STORE_GOOGLE_DIRECTIONS_URL).not.toContain(
      "0x3f8e0122412edbb1:0x3c771d9d3cae8977",
    );
    expect(STORE_GOOGLE_DIRECTIONS_URL).not.toContain(
      "destination=35.6873",
    );
    expect(STORE_GOOGLE_DIRECTIONS_URL).not.toContain(
      "35.687073995675725",
    );
    expect(STORE_GOOGLE_DIRECTIONS_URL).not.toContain("51.399468");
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
