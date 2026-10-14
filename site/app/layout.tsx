import type { Metadata } from "next";
import { Archivo_Narrow, IBM_Plex_Mono, Source_Sans_3 } from "next/font/google";
import { Kirjautuminen } from "@/components/Kirjautuminen";
import "./globals.css";

const archivo = Archivo_Narrow({ subsets: ["latin"], weight: ["500", "600", "700"], variable: "--font-archivo" });
const source = Source_Sans_3({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-source" });
const plex = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex" });

export const metadata: Metadata = {
  title: { default: "Hakkuuvahdin hälytykset", template: "%s · Hakkuuvahti" },
  description: "Vihjeitä metsän raivauksesta ja rakentamisaikeista datakeskushankkeiden alueilla. Laillisuuden arvioi viranomainen.",
  // Pilottivaihe: sivu on julkinen linkillä, mutta ei hakukoneissa (docs/migraatio.md, päätökset 14.10.2026)
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fi" className={`${archivo.variable} ${source.variable} ${plex.variable}`}>
      <body><Kirjautuminen />{children}</body>
    </html>
  );
}
