import { hanke, karttapaikka } from "./fmt";
import type { CardAlert as Alert, Kohde, Tilanne } from "./types";

// Tilanteiden viestipohjat (siirretty hälytyslistasivulta). Viestit ovat luonnoksia: lähettäjä tarkistaa,
// täydentää ja lähettää ne itse. Palvelu ei lähetä mitään.
export const RECIPIENTS: Record<string, { nimi: string; rooli: string; osoite: string | null; ohje?: string }> = {
  lvv: { nimi: "Lupa- ja valvontavirasto", rooli: "YVA-yhteysviranomainen ja ympäristövalvonta", osoite: "kirjaamo@lvv.fi" },
  rakennusvalvonta: { nimi: "Kunnan rakennusvalvonta", rooli: "rakentamisluvat ja ilmoitukset valmistelevista toimenpiteistä", osoite: null, ohje: "kunnan kirjaamo, osoite kunnan verkkosivuilta" },
  metsakeskus: { nimi: "Suomen metsäkeskus", rooli: "metsänkäyttöilmoitukset", osoite: "kirjaamo@metsakeskus.fi" },
  vinkki: { nimi: "Toimittaja tai järjestö", rooli: "vinkki jatkoselvitykseen", osoite: null, ohje: "valitse vastaanottaja itse" },
};
const LAW_YVA = "Ympäristövaikutusten arviointimenettelystä annetun lain (252/2017) 25 §:n mukaan viranomainen ei saa myöntää lupaa hankkeen toteuttamiseen ennen kuin sillä on käytössään arviointiselostus ja perusteltu päätelmä. Lain 35 §:n mukaan, jos hankkeen toteuttaminen ei edellytä lupaa ja toteuttamiseen ryhdytään ennen edellytettyä arviointia, toteuttaminen voidaan uhkasakon uhalla määrätä keskeytettäväksi, kunnes arviointimenettely on suoritettu.";
const LAW_RL = "Rakentamislain (751/2023) 109 §:n mukaan puiden kaataminen, kaivaminen, louhiminen ja muu rakentamista valmisteleva toimenpide ennen rakennustyön aloittamista on ilmoitettava rakennusvalvontaviranomaiselle ennen sen aloittamista, ja siinä on noudatettava, mitä maisematyöluvasta säädetään (53 §).";
const SIGN = "Ystävällisin terveisin\n[Nimi]\n[Organisaatio]\n[Puhelin ja sähköposti]";
const SOURCES = "Havainnot perustuvat avoimiin aineistoihin: Suomen metsäkeskuksen metsänkäyttöilmoitukset, Ryhti-tietojärjestelmän rakentamisluvat (Syke), datakeskushankkeiden kansallinen rekisteri ja Copernicus Sentinel-2- ja Sentinel-1-satelliittikuvat. Satelliittihavainnot ovat arvioita, ja pinta-aloissa ja päivämäärissä voi olla epätarkkuutta.";
function place(k: Kohde, alerts: Alert[]) {
  const km = k?.keskipiste_km || alerts[0]?.keskipiste_km;
  const h = alerts.length ? hanke(alerts[0]) : null;
  return {
    nimi: k?.nimi || h?.nimi || k?.alue, kunta: k?.kunta || h?.kunta || "",
    sijainti: km ? `ETRS-TM35FIN N ${Math.round(km[1] * 1000)}, E ${Math.round(km[0] * 1000)}` : "",
    kartta: karttapaikka(km, 8), rekisteri: k?.rekisteri_url || h?.rekisteri_url || "",
  };
}
function declNumbers(alerts: Alert[]) {
  const s = new Set<string>();
  for (const a of alerts) for (const t of a.todisteet || []) if ((t.lahde || "").includes("metsäkeskus") && t.tunniste) s.add(t.tunniste);
  return [...s];
}
export function draftFor(rk: string, t: Tilanne, k: Kohde, alerts: Alert[]): { aihe: string; teksti: string } {
  const P = place(k, alerts);
  const loc = [`Kohde: ${P.nimi}${P.kunta ? ", " + P.kunta : ""}`, P.sijainti && `Sijainti: ${P.sijainti}`, P.kartta && `Kartta: ${P.kartta}`, P.rekisteri && `Datakeskusrekisteri: ${P.rekisteri}`].filter(Boolean).join("\n");
  const facts = t.perusteet.map((x: string) => "- " + x).join("\n");
  const short = t.otsikko.replace(/ \([^)]*\)$/, "");
  if (rk === "lvv") return {
    aihe: `Selvityspyyntö: ${short} – ${P.nimi}${P.kunta ? ", " + P.kunta : ""}`,
    teksti: `Hyvä vastaanottaja,\n\npyydän Lupa- ja valvontavirastoa YVA-yhteysviranomaisena ja ympäristövalvonnasta vastaavana viranomaisena arvioimaan alla kuvatun tilanteen.\n\n${loc}\n\nHavainnot:\n${facts}\n\n${t.kuvaus}\n\n${LAW_YVA}\n\nPyydän tietoa siitä,\n1. onko hankkeelle tehty tai vireillä ympäristövaikutusten arviointimenettely ja missä vaiheessa se on,\n2. onko virasto arvioinut, kuuluvatko alueella tehdyt toimenpiteet hankkeen toteuttamiseen, ja\n3. aikooko virasto ryhtyä asiassa toimenpiteisiin, esimerkiksi YVA-lain 35 §:n nojalla.\n\n${SOURCES}\n\n${SIGN}`,
  };
  if (rk === "rakennusvalvonta") return {
    aihe: `Asiakirjapyyntö: rakentamisluvat ja ilmoitukset – ${P.nimi}${P.kunta ? ", " + P.kunta : ""}`,
    teksti: `Hyvä vastaanottaja,\n\npyydän julkisuuslain (621/1999) nojalla seuraavat julkiset asiakirjat ja tiedot, jotka koskevat alla kuvattua aluetta:\n\n- rakentamisluvat liitteineen (esimerkiksi asemapiirrokset) vuoden 2024 alusta,\n- rakentamislain (751/2023) 109 §:n mukaiset ilmoitukset rakentamista valmistelevista toimenpiteistä, kuten puiden kaatamisesta, kaivamisesta ja louhinnasta,\n- rakentamislain 53 §:n mukaiset maisematyöluvat sekä poikkeamispäätökset,\n- tieto siitä, mikä kaava alueella on voimassa ja onko alueella toimenpiderajoitus.\n\n${loc}\n\nTaustaksi havainnot:\n${facts}\n\n${LAW_RL} Jos alueelta ei löydy tällaisia ilmoituksia tai lupia, pyydän tietoa siitä, onko rakennusvalvonta arvioinut tilannetta ja harkinnut rakentamislain 146–147 §:n mukaisia toimia.\n\nPyydän asiakirjat sähköisesti tähän osoitteeseen. Jos jotakin asiakirjaa ei voida antaa, pyydän asiasta kirjallisen päätöksen valitusosoituksineen.\n\n${SIGN}`,
  };
  if (rk === "metsakeskus") {
    const nums = declNumbers(alerts);
    return {
      aihe: `Asiakirjapyyntö: metsänkäyttöilmoitukset – ${P.nimi}${P.kunta ? ", " + P.kunta : ""}`,
      teksti: `Hyvä vastaanottaja,\n\npyydän julkisuuslain (621/1999) nojalla julkiset tiedot seuraavista metsänkäyttöilmoituksista, mukaan lukien hakkuun tarkoitus, toteuttamistapa ja ilmoitetut uudistamistoimet:\n${nums.length ? nums.map(n => "- " + n).join("\n") : "- [ilmoitusnumerot]"}\n\n${loc}\n\nHavainnot:\n${facts}\n\n${t.kuvaus}\n\nPyydän lisäksi tietoa siitä, onko Metsäkeskus arvioinut, vastaako alueella toteutunut toimenpide ilmoitettua, ja onko alueelle tehty uudistamis- tai muita jälkitarkastuksia.\n\nPyydän tiedot sähköisesti tähän osoitteeseen. Jos jotakin tietoa ei voida antaa, pyydän asiasta kirjallisen päätöksen valitusosoituksineen.\n\n${SIGN}`,
    };
  }
  return {
    aihe: `Vinkki: ${short} – ${P.nimi}${P.kunta ? ", " + P.kunta : ""}`,
    teksti: `Hei,\n\navoimista aineistoista koottu havainto, jota voi olla syytä selvittää.\n\n${short}\n\n${t.kuvaus}\n\nHavainnot:\n${facts}\n\n${loc}\n\nMahdollisesti sovellettavia säännöksiä: YVA-laki (252/2017) 25 ja 35 §, rakentamislaki (751/2023) 53 ja 109 §.\n\nHavainnot ovat vihjeitä eivätkä väitteitä. Toimenpiteiden laillisuuden arvioi viranomainen. ${SOURCES}\n\n${SIGN}`,
  };
}
