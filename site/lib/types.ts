// Hakkuuvahdin vientiaineisto (src/hakkuuvahti/export.py: _sivu). Kentät suomeksi kuten Python-puolella.

import type { ThumbData } from "./geo";

export type Geometry =
  | { type: "Polygon"; coordinates: number[][][] }
  | { type: "MultiPolygon"; coordinates: number[][][][] }
  | { type: string; coordinates: unknown };

export interface Hanke {
  nimi?: string;
  kunta?: string;
  vaihe_teksti?: string;
  rekisteri_url?: string;
}

export interface Todiste {
  kuvaus?: string;
  lahde?: string;
  tunniste?: string;
}

/** Laji.fi-havainnot hälytyksen lähellä lajeittain (src/hakkuuvahti/lajit.py). */
export interface Laji {
  laji: string;
  tieteellinen?: string;
  taksoni: string;
  havaintoja: number;
  viimeisin?: string | null;
  etaisyys_m: number;
  liite_iv: boolean;
  erityisesti_suojeltava: boolean;
  uhanalaisuus?: string | null;
  url: string;
}

/** Metsänkäyttöilmoituksen kuvioon kirjattu luontokohde (Metsäkeskuksen koodisto, config/mki_koodisto.yaml). */
export interface Luontokohde {
  /** Ilmoitusnumero; null, kun kohde on vain Metsäkeskuksen rekisterissä */
  ilmoitus: string | null;
  /** Metsäkeskuksen rekisterin kohde (habitat-rajapinta) */
  rekisteri?: boolean;
  /** Ilmoituskuvio on myös rekisterissä */
  rekisterissa?: boolean;
  tunniste?: string;
  /** Rekisterikohteen alueelle tehdyt ilmoitukset */
  ilmoitukset?: string[];
  ha: number;
  /** Metsälain 10 §:n erityisen tärkeä elinympäristö (tarkenne, jos annettu) */
  elinymparisto?: string | null;
  metsalaki_10: boolean;
  /** Muu luontokohde, esim. liito-oravan esiintymisalue */
  luontokohde?: string | null;
  toimenpide?: string | null;
  hakkuutapa?: string | null;
  saapui?: string | null;
  /** Vahvistettu muutos kuvion metsäpikseleillä (src/hakkuuvahti/lajit.py: preserved) */
  sailyminen?: {
    tila: "muuttunut" | "osittain" | "ei_muutosta" | "ei_arvioitavissa";
    syy?: string;
    arvioitu_ha?: number;
    muuttunut_osuus?: number;
    muuttunut_ha?: number;
    ensimmainen?: string;
    ennen_ilmoitusta_osuus?: number;
    puuton_osuus?: number;
    puuton_pvm?: string;
  };
  vesilaki: boolean;
  korottava: boolean;
}

/** Lähde tai puro hälytyksen lähellä (src/hakkuuvahti/pienvedet.py): MML:n maastotietokanta, SYKE:n Purohelmi. */
export interface Pienvesi {
  tyyppi: "lähde" | "puro" | "virtavesi";
  tunniste: string;
  lahde: string;
  etaisyys_m: number;
  /** Purohelmi: ennustettu habitaatin luonnontilaisuusluokka 1–5 */
  luokka?: number;
  luonnontila?: string;
  tarkkuus?: string;
  valuma_km2?: number;
  /** 2–5 m:n virtavesien uomajaksoja */
  kpl?: number;
}

export interface Luontoarvot {
  lajit: Laji[];
  elinymparistot: Luontokohde[];
  pienvedet?: Pienvesi[];
  etaisyys_m: number;
}

export interface Alert {
  id: string;
  alue: string;
  taso: number;
  tyyppi: string;
  otsikko: string;
  kuvaus: string;
  jatkotoimi: string;
  tapahtuma_pvm: string;
  pinta_ala_ha?: number | null;
  pinta_alan_lahde?: string;
  pinta_ala_vali_ha?: [number | null, number | null] | null;
  korotukset?: string[];
  prioriteetti: string;
  hanke?: Hanke[];
  geometria?: Geometry;
  todisteet?: Todiste[];
  luontoarvot?: Luontoarvot;
  menetelma?: string;
  tyokalu_nki_ensin?: string | null;
  keskipiste_km?: [number, number];
  viety?: string;
}

export interface TilanneLyhyt {
  id: string;
  otsikko: string;
  pvm?: string;
}

export interface Tilanne extends TilanneLyhyt {
  tyyppi: string;
  kuvaus: string;
  perusteet: string[];
  vastaanottajat: string[];
  halytykset?: string[];
}

/** YVA-menettelyn tila datakeskusrekisterin mukaan (src/hakkuuvahti/yva.py). */
export type YvaTila = "paattynyt" | "ei_tarvita" | "kaynnissa" | "ei_tietoa";

export interface Yva {
  hanke?: string;
  tila: YvaTila;
  teksti: string;
  paatelma_pvm?: string | null;
  diaarinumero?: string | null;
  viimeisin?: { pvm?: string | null; kuvaus?: string | null; viranomainen?: string | null } | null;
  lahde_url?: string | null;
  rekisteri_url?: string | null;
  vaihe_viranomaislahteesta?: boolean;
  vaihe_vahvistettu?: boolean;
  ajoitus?: { suhde: "ennen_paatelmaa" | "paatelman_jalkeen" | "paatelma_puuttuu"; teksti: string } | null;
}

export interface KohdeLyhyt {
  alue: string;
  nimi?: string;
  kunta?: string;
  vaihe?: string;
  yva_tila?: YvaTila | null;
  /** Kuinka moni alueen hankkeista on tilassa yva_tila; hankkeita = alueen hankkeet yhteensä. */
  yva_hankkeita?: number;
  hankkeita?: number;
  keskipiste_km?: [number, number];
  laskettu?: string;
  tilanteet: TilanneLyhyt[];
}

export interface AikajanaTapahtuma {
  pvm: string;
  tapahtuma: string;
  taso: number;
  tyyppi: string;
  lahde: string;
  otsikko: string;
  prioriteetti: string;
}

export interface Sarja {
  viikot: string[];
  vyohyke: number[];
  vyohyke_herkka: number[];
  kontrolli_skaalattu: number[];
  vyohyke_metsaa_ha?: number;
  kontrollimetsaa_ha?: number;
}

export interface Kuva {
  tiedosto: string;
  kuvaus: string;
}

export interface Keskeytys {
  pvm: string;
  maaraaika?: string | null;
  viranomainen: string;
  laji: string;
  kuvaus?: string;
  lahde?: string;
  tila: string;
  laskettu?: string;
  s2?: {
    vertailukuva?: string | null;
    kuvat?: { pvm: string; vyohyke_ha: number; kontrolli_ha: number; peitto: number; muutosta: boolean; luotettava: boolean }[];
  };
  s1?: {
    ylilennot_jalkeen?: number;
    vyohyke_ha?: number | null;
    kontrolli_ha?: number | null;
    viimeisin?: string;
    muutosta?: boolean;
    herkkyys?: { riittava: boolean; havaittu_osuus: number; kontrolli_osuus: number; jakso: [string, string]; raivattu_ha: number } | null;
  };
}

export interface Kohde extends Omit<KohdeLyhyt, "tilanteet"> {
  rekisteri_url?: string;
  rooli?: string;
  keskipiste?: [number, number];
  vyohyke?: Geometry;
  vyohyke_ha?: number;
  ensimmainen_muutos?: string | null;
  yva?: Yva[];
  aikajana?: AikajanaTapahtuma[];
  sarja?: Sarja;
  tilanteet?: Tilanne[];
  keskeytykset?: Keskeytys[];
  kuvat?: Record<string, Kuva>;
  viety?: string;
}

export interface Kattavuus {
  alueita: number;
  analysoitu: { alue: string; nimi: string; laskettu?: string }[];
  odottaa: { alue: string; nimi: string }[];
  viety?: string;
}

/** Selaimelle lähtevä hälytys: geometrian tilalla valmiiksi laskettu pienoiskuva. */
export type CardAlert = Omit<Alert, "geometria"> & { thumb: ThumbData | null };
