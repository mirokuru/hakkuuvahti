// Tietokannan rakenne (Neon Postgres): Better Authin taulut (user, session, account, verification) ja omat
// taulut (tila, tila_historia, palaute). Ajetaan käyttöönotossa ja muutosten jälkeen: node site/scripts/kanta.mjs
// Turvallinen ajaa uudelleen. DATABASE_URL: site/.env.local (npx vercel env pull).
import { getMigrations } from "better-auth/db/migration";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import pg from "pg";

const here = path.dirname(fileURLToPath(import.meta.url));
const env = path.join(here, "..", ".env.local");
if (existsSync(env)) process.loadEnvFile(env);
if (!process.env.DATABASE_URL) throw new Error("DATABASE_URL puuttuu (cd site && npx vercel env pull)");

const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
// Sama lisäkenttä kuin lib/auth.ts:ssä
const { toBeCreated, toBeAdded, runMigrations } = await getMigrations({
  database: pool,
  user: { additionalFields: { rooli: { type: "string", defaultValue: "kayttaja", input: false } } },
});
console.log("Better Auth:", [...toBeCreated.map((t) => `+${t.table}`), ...toBeAdded.map((t) => `~${t.table}`)].join(" ") || "ajan tasalla");
await runMigrations();

await pool.query(`
  create table if not exists tila (
    halytys text primary key,
    tila text not null,
    huomio text not null default '',
    muokattu timestamptz not null default now(),
    muokkaaja text references "user"(id) on delete set null
  );
  create table if not exists tila_historia (
    id bigserial primary key,
    halytys text not null,
    tila text not null,
    huomio text not null default '',
    muokattu timestamptz not null default now(),
    muokkaaja text references "user"(id) on delete set null
  );
  create table if not exists palaute (
    id bigserial primary key,
    halytys text,
    alue text,
    teksti text not null,
    kayttaja text references "user"(id) on delete set null,
    luotu timestamptz not null default now(),
    kasitelty boolean not null default false
  );
  create index if not exists palaute_kayttaja on palaute (kayttaja, luotu);
`);
console.log("Omat taulut: tila, tila_historia, palaute");
await pool.end();
