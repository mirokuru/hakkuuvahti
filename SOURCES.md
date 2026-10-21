# Lähteet, käyttöehdot ja lisenssit

Tallennetaan vain avointa dataa ja omia johdannaisia. Omistajatietoja ei haeta. Kiinteistötunnuksia
ei julkaista. Kohdat, joissa on merkintä **[tarkista]**, varmistetaan ennen julkaisua.

| Aineisto | Lähde | Lisenssi / ehdot | Nimeäminen |
|---|---|---|---|
| Sentinel-2 L2A (collection 1) | Element 84 Earth Search, AWS Open Data | Copernicus Sentinel -datan avoin lisenssi | "Contains modified Copernicus Sentinel data [vuosi]" |
| Sentinel-1 RTC | Microsoft Planetary Computer `sentinel-1-rtc` | Copernicus-ehdot + Planetary Computerin käyttöehdot **[tarkista RTC-käsittelyn lisenssi kokoelman metatiedoista]** | "Contains modified Copernicus Sentinel data [vuosi], processed by Microsoft Planetary Computer" |
| Metsänkäyttöilmoitukset, metsämaski, latvusmalli, metsävarakuviot | Suomen metsäkeskus, avoin metsätieto | CC BY 4.0 **[tarkista]** | Suomen metsäkeskus |
| Suojelualueet, Natura 2000, pohjavesialueet, CORINE | Suomen ympäristökeskus (Syke) | CC BY 4.0 | Syke |
| Ryhti: kaavat, rakennukset, luvat | Syke / Rakennetun ympäristön tietojärjestelmä | Avoin, ei avainta. Ehdot: Syken "Käyttölupa ja vastuut" **[tarkista]** | Syke, Ryhti |
| Ortokuvat, kiinteistörajat | Maanmittauslaitos | CC BY 4.0, API-avain | Maanmittauslaitos |
| Datakeskushankkeet (hankelista) | [Datakeskushankkeiden kansallinen rekisteri](https://www.datakeskusrekisteri.fi/), `/data/hankkeet.json` | CC BY 4.0 (robots.txt sallii) | "Datakeskushankkeiden kansallinen rekisteri (www.datakeskusrekisteri.fi)" |
| Kuntanumerot (`config/kunnat.yaml`) | Tilastokeskus, kuntaluokitus 1.1.2026 | CC BY 4.0 | Tilastokeskus |
| Lajihavainnot (`lajit.py`) | Lajitietokeskus, laji.fi, julkinen tietovarasto (`api.laji.fi/warehouse`), henkilökohtainen API-token | Aineistokohtainen (`document.licenseId` tallennetaan; Pyhäjoella CC BY). Vain julkiset, karkeistamattomat havainnot (tarkkuus ≤ 100 m). **[tarkista API-käyttöehdot sovelluskäyttöön]** | Lajitietokeskus / laji.fi + aineiston tuottaja |
| Metsälain 10 §:n kohteet (`lajit.registry`) | Suomen metsäkeskus, erityisen tärkeät elinympäristökuviot (WFS `v1:habitat`) | CC BY 4.0 | Sisältää Suomen metsäkeskuksen erityisen tärkeät elinympäristökuviot -aineistoa |
| Lähteet, 2–5 m:n virtavedet (`pienvedet.py`) | Maanmittauslaitos, maastotietokanta (OGC API Features, `maastotiedot/features/v1`, kokoelmat `lahde` ja `virtavesikapea` kohdeluokka 36312), API-avain | CC BY 4.0 | Maanmittauslaitos, maastotietokanta |
| Purojen ennustettu luonnontila (`pienvedet.py`) | SYKE, PUROHELMI-hanke (WFS `syke_purohelmi`, habitaatin muuttuneisuus tarkka/keskitarkka/epätarkka) | CC BY 4.0 | Suomen ympäristökeskus (Syke), PUROHELMI |
| YVA-hankkeet | ymparisto.fi | **[tarkista käyttöehdot ja robots.txt ennen raavintaa]** | |

## Rajapintojen huomioita (tarkistettu 2026-10-12)

- Metsäkeskuksen metsämaski ja latvusmalli ovat WMS-palveluja, ja niiden WCS on tyhjä. Metsämaski
  saadaan myös WFS-vektorina. Maski on **tilannekuva** (päivitetty 10/2025), ja ensimmäinen haettu
  versio säilytetään, koska raivatut alueet katoavat päivitetystä maskista.
- Metsänkäyttöilmoitusten koodisto (myös elinympäristökentät): Metsäkeskuksen `mki-koodisto-ja-tietokantakuvaus.xlsx`
  Paikkatietoaineistot-sivulla; elinympäristökoodit kopioitu tiedostoon `config/mki_koodisto.yaml` (2026-10-21).
- Metsänkäyttöilmoituksen `CUTTINGPURPOSE=5` esiintyy Muhoksen datakeskusalueen ilmoituksissa, mutta myös
  pienissä kohteissa, kuten teissä ja tonteissa. Koodiston merkitys **[tarkista Metsäkeskukselta]**.
- Ryhdin kaavakokoelmista ei löytynyt Muhoksen kaavoja. Puuttuminen ei todista mitään (PLAN #9).
- Syken WFS toimii ilman tunnusta. Sovelluskäyttöön suositellaan `sykeuserid`-tunnusta (gistuki@syke.fi).
- Datakeskusrekisteri on yksityishenkilön ylläpitämä esiversio (2026-10). Osa sijainneista on arvioita
  (`sijainti_tyyppi = arvio`), ja 25 seurattavalta hankkeelta sijainti puuttuu. Kopio tallennetaan
  päivämäärällä `data/hankkeet/`-hakemistoon, jotta tulokset ovat toistettavissa.
- YVA-menettelyn tila (`yva.py`) päätellään rekisterin päätöskirjauksista (`paatokset`, `viimeisin_paatos`):
  perusteltu päätelmä = päättynyt, päätös ettei YVA:ta sovelleta = ei tarvita, ohjelma tai lausunto YVA:ta
  edeltävässä vaiheessa = kesken. Tulkinta on tekstihaku, joten se voi erehtyä (esim. voimajohdon YVA kirjautuu
  datakeskushankkeelle). Tila näytetään aina lähteen kanssa, eikä siitä päätellä laillisuutta.
