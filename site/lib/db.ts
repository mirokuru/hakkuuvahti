import "server-only";
import { attachDatabasePool } from "@vercel/functions";
import { Pool } from "pg";

// Neon Postgres (Vercel Marketplace): kirjautuminen, käsittelytilat ja palaute. Hälytykset ovat tiedostoina (lib/data.ts).
const g = globalThis as { hvPool?: Pool };

export function db(): Pool {
  if (!g.hvPool) {
    g.hvPool = new Pool({ connectionString: process.env.DATABASE_URL, max: 5 });
    attachDatabasePool(g.hvPool);
  }
  return g.hvPool;
}
