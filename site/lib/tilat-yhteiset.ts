// Käsittelytilat ja roolit: yhteiset palvelimelle ja selaimelle.
export const STATES: [string, string][] = [
  ["uusi", "Uusi"], ["tarkistettu", "Tarkistettu"], ["ilmoitettu", "Ilmoitettu viranomaiselle"], ["vaara_halytys", "Väärä hälytys"],
];
export const stateLabel = (v?: string) => STATES.find(([k]) => k === (v || "uusi"))?.[1] ?? "Uusi";

export type Tila = { tila: string; huomio: string; muokattu: string };
export type Tilat = Record<string, Tila>;

export type Rooli = "kayttaja" | "muokkaaja" | "yllapitaja";
export const ROOLIT: [Rooli, string][] = [["kayttaja", "Käyttäjä"], ["muokkaaja", "Muokkaaja"], ["yllapitaja", "Ylläpitäjä"]];
export const voiMuokata = (r?: string | null) => r === "muokkaaja" || r === "yllapitaja";
