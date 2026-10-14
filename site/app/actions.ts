"use server";
import { updateTag } from "next/cache";
import { kayttaja } from "@/lib/auth";
import { db } from "@/lib/db";
import { ROOLIT, STATES, voiMuokata, type Rooli, type Tila } from "@/lib/tilat-yhteiset";
import { TILAT_TAG } from "@/lib/tilat";

type Tulos<T = object> = ({ ok: true } & T) | { ok: false; virhe: string };

const ID = /^[A-Za-z0-9_.:-]{1,200}$/;

/** Käsittelytilan tallennus: muokkaajat ja ylläpitäjät. Vanha arvo jää tila_historiaan. */
export async function tallennaTila(halytys: string, tila: string, huomio: string): Promise<Tulos<{ tila: Tila }>> {
  const u = await kayttaja();
  if (!u) return { ok: false, virhe: "Kirjaudu sisään tallentaaksesi." };
  if (!voiMuokata(u.rooli)) return { ok: false, virhe: "Sinulla ei ole oikeutta muuttaa käsittelytilaa." };
  if (!ID.test(halytys) || !STATES.some(([k]) => k === tila)) return { ok: false, virhe: "Virheellinen tila." };
  const h = huomio.trim().slice(0, 2000);
  const c = await db().connect();
  try {
    await c.query("begin");
    const { rows } = await c.query<{ muokattu: Date }>(
      `insert into tila (halytys, tila, huomio, muokattu, muokkaaja) values ($1, $2, $3, now(), $4)
       on conflict (halytys) do update set tila = excluded.tila, huomio = excluded.huomio, muokattu = now(), muokkaaja = excluded.muokkaaja
       returning muokattu`, [halytys, tila, h, u.id]);
    await c.query("insert into tila_historia (halytys, tila, huomio, muokkaaja) values ($1, $2, $3, $4)", [halytys, tila, h, u.id]);
    await c.query("commit");
    updateTag(TILAT_TAG);
    return { ok: true, tila: { tila, huomio: h, muokattu: rows[0].muokattu.toISOString() } };
  } catch (e) {
    await c.query("rollback");
    throw e;
  } finally {
    c.release();
  }
}

/** Palaute hälytyksestä, kohteesta tai palvelusta: kuka tahansa kirjautunut. Näkyy vain ylläpitäjille. */
export async function annaPalaute(kohde: { halytys?: string; alue?: string }, teksti: string): Promise<Tulos> {
  const u = await kayttaja();
  if (!u) return { ok: false, virhe: "Kirjaudu sisään antaaksesi palautetta." };
  const t = teksti.trim();
  if (!t) return { ok: false, virhe: "Kirjoita palaute ensin." };
  if (t.length > 4000) return { ok: false, virhe: "Palaute on liian pitkä (enintään 4000 merkkiä)." };
  if ((kohde.halytys && !ID.test(kohde.halytys)) || (kohde.alue && !ID.test(kohde.alue))) return { ok: false, virhe: "Virheellinen kohde." };
  const { rows } = await db().query<{ n: string }>(
    "select count(*) n from palaute where kayttaja = $1 and luotu > now() - interval '1 day'", [u.id]);
  if (Number(rows[0].n) >= 30) return { ok: false, virhe: "Olet lähettänyt tänään jo paljon palautetta. Yritä huomenna uudelleen." };
  await db().query("insert into palaute (halytys, alue, teksti, kayttaja) values ($1, $2, $3, $4)",
    [kohde.halytys || null, kohde.alue || null, t, u.id]);
  return { ok: true };
}

async function vainYllapitaja(): Promise<string | null> {
  const u = await kayttaja();
  return u?.rooli === "yllapitaja" ? null : "Vain ylläpitäjille.";
}

export async function merkitsePalaute(id: number, kasitelty: boolean): Promise<Tulos> {
  const v = await vainYllapitaja();
  if (v) return { ok: false, virhe: v };
  await db().query("update palaute set kasitelty = $2 where id = $1", [id, kasitelty]);
  return { ok: true };
}

export async function asetaRooli(kayttajaId: string, rooli: Rooli): Promise<Tulos> {
  const v = await vainYllapitaja();
  if (v) return { ok: false, virhe: v };
  if (!ROOLIT.some(([k]) => k === rooli)) return { ok: false, virhe: "Tuntematon rooli." };
  const u = await kayttaja();
  if (u?.id === kayttajaId && rooli !== "yllapitaja") return { ok: false, virhe: "Et voi poistaa omaa ylläpitäjän rooliasi." };
  await db().query(`update "user" set rooli = $2 where id = $1`, [kayttajaId, rooli]);
  return { ok: true };
}
