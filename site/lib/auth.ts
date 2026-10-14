import "server-only";
import { betterAuth } from "better-auth";
import { nextCookies } from "better-auth/next-js";
import { headers } from "next/headers";
import { db } from "./db";
import type { Rooli } from "./tilat-yhteiset";

// Google-kirjautuminen (docs/migraatio.md, vaihe 5). Rooli: kayttaja (palaute), muokkaaja (käsittelytilat),
// yllapitaja (lisäksi palautteen luku ja roolit). Roolin antaa ylläpitäjä tai scripts/rooli.mjs.
export const auth = betterAuth({
  appName: "Hakkuuvahti",
  database: db(),
  socialProviders: {
    google: {
      clientId: process.env.GOOGLE_CLIENT_ID ?? "",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET ?? "",
      prompt: "select_account",
    },
  },
  user: {
    additionalFields: { rooli: { type: "string", defaultValue: "kayttaja", input: false } },
  },
  session: { cookieCache: { enabled: true, maxAge: 5 * 60 } },
  plugins: [nextCookies()],
});

export type Kayttaja = { id: string; name: string; email: string; rooli: Rooli };

/** Kirjautunut käyttäjä tietokannasta (ei evästevälimuistista, jotta roolimuutos tulee voimaan heti). */
export async function kayttaja(): Promise<Kayttaja | null> {
  const s = await auth.api.getSession({ headers: await headers(), query: { disableCookieCache: true } });
  if (!s) return null;
  const u = s.user as typeof s.user & { rooli?: string };
  return { id: u.id, name: u.name, email: u.email, rooli: (u.rooli as Rooli) || "kayttaja" };
}
