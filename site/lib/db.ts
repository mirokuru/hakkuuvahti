import "server-only";
import { attachDatabasePool } from "@vercel/functions";
import { Pool } from "pg";

// Neon Postgres (Vercel Marketplace): kirjautuminen, käsittelytilat ja palaute. Hälytykset ovat tiedostoina (lib/data.ts).
const g = globalThis as { hvPool?: Pool };

export function db(): Pool {
  if (!g.hvPool) {
    // Neonin osoitteessa on sslmode=require, jota pg käsittelee kuten verify-full: sanotaan se suoraan (ei varoitusta)
    const url = process.env.DATABASE_URL?.replace("sslmode=require", "sslmode=verify-full");
    g.hvPool = new Pool({ connectionString: url, max: 5, connectionTimeoutMillis: 10_000 });
    attachDatabasePool(g.hvPool);
  }
  return g.hvPool;
}
