// Roolin asetus sähköpostiosoitteella (ensimmäinen ylläpitäjä; muut voi antaa sivulla /yllapito).
// node site/scripts/rooli.mjs <sähköposti> <kayttaja|muokkaaja|yllapitaja>
// Käyttäjän on täytynyt kirjautua sivulle kerran.
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import pg from "pg";

const here = path.dirname(fileURLToPath(import.meta.url));
const env = path.join(here, "..", ".env.local");
if (existsSync(env)) process.loadEnvFile(env);
const [email, rooli] = process.argv.slice(2);
if (!email || !["kayttaja", "muokkaaja", "yllapitaja"].includes(rooli)) {
  console.error("käyttö: node site/scripts/rooli.mjs <sähköposti> <kayttaja|muokkaaja|yllapitaja>");
  process.exit(2);
}
const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const { rows } = await pool.query(`update "user" set rooli = $2 where lower(email) = lower($1) returning name`, [email, rooli]);
await pool.end();
if (!rows.length) {
  console.error(`${email}: käyttäjää ei löydy (kirjaudu sivulle ensin)`);
  process.exit(1);
}
console.log(`${rows[0].name}: ${rooli}`);
