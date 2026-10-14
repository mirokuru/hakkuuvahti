import type { MetadataRoute } from "next";

// Pilottivaihe: ei hakukoneisiin
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/" } };
}
