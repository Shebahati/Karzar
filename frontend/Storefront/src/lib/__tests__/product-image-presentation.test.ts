import { describe, expect, it } from "vitest";
import {
  productPhotoContainClassName,
  productPhotoMediaSurfaceClassName,
  productPhotoThumbContainClassName,
} from "@/lib/product-image-presentation";

describe("product-image-presentation", () => {
  it("uses contain fit for primary product frames", () => {
    expect(productPhotoContainClassName).toContain("object-contain");
    expect(productPhotoContainClassName).not.toContain("object-cover");
  });

  it("uses contain fit for gallery thumbnails", () => {
    expect(productPhotoThumbContainClassName).toContain("object-contain");
    expect(productPhotoThumbContainClassName).not.toContain("object-cover");
  });

  it("uses white media surfaces behind contained photos", () => {
    expect(productPhotoMediaSurfaceClassName).toBe("bg-white");
  });
});
