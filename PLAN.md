# Hakkuuvahti – suunnitelma (v2)

Työkalu, joka tunnistaa satelliittidatasta **laajat ja pysyvät metsänraivaukset** (metsä →
rakennettu maa) ja ristiintarkistaa ne viranomaisaineistoja vasten. Tulos on lista
**poikkeamista**, jotka ihminen tarkistaa ja joista voi tarvittaessa ilmoittaa viranomaiselle.
Laillisuuden arvioi aina viranomainen.

Lähtökohta: Googlen datakeskustyömaa Muhoksella. Siellä hakattiin keväällä 2026 laaja alue
ennen YVA:n valmistumista.

**Rajaus:** työkalu keskittyy suurhankkeiden maankäytön muutoksiin. Tavallinen
metsätalouden avohakkuu ei ole kohde. Tämä pitää väärien hälytysten määrän hallittavana ja
välttää yksityisten metsänomistajien laillisen toiminnan kyttäämisen.

---

## 0. Kriittinen arvio v1:stä ja mitä muutettiin

| # | Ongelma v1:ssä | Korjaus v2:ssa |
|---|---|---|
| 1 | Kesä vs. kesä -vertailu → hälytys jopa vuoden viiveellä. Muhoksen maaliskuun hakkuu olisi löytynyt vasta seuraavana kesänä. | Aikasarjamenetelmä: jokaista uutta havaintoa verrataan **saman vuodenajan** pohjatasoon. Lumikuvat käytetään (avohakkuu on lumella kirkas, metsä tumma). Sentinel-1-tutka on osa ydintä, ei jatkokehitystä. |
| 2 | Metsänkäyttöilmoitus laski prioriteettia (`ilmoitus_ok`). Muhoksen kaltaisessa tapauksessa hakkuulle on voinut olla ilmoitus, ja ongelma oli YVA, ei metsälaki. Työkalu olisi siis piilottanut juuri etsityn tapauksen. | Ilmoitus on vain **lisätieto**, ei suodatin. Prioriteetin ratkaisevat koko, pysyvyys ja klusterin kasvu. |
| 3 | "Yhtenäinen alue" tulkittiin pikselinaapuruutena. Hanke voi edetä erillisinä lohkoina ja kuukausien aikana. | Klusterointi etäisyyspuskurilla (esim. 300–500 m) ja liukuvalla aikaikkunalla (24 kk). Pinta-alat kumuloidaan. |
| 4 | Pysyvyyden ("ei uudelleenkasvua") toteaminen vie kuukausia. | Kaksiportainen hälytys: **A = laaja tuore raivaus** heti ja **B = maankäytön muutos vahvistettu** myöhemmin. |
| 5 | Validoinnissa oli vain yksi positiivinen tapaus → ylisovitus. | Positiiviset tapaukset, negatiiviset kontrollit ja mittarit (ks. kohta 7). |
| 6 | SCL-pilvimaski on heikko, ja pilvenvarjot näkyvät "hakkuina". | Parempi pilvimaski (s2cloudless / OmniCloudMask) ja vaatimus, että muutos näkyy ≥ 2 erillisessä havainnossa tai S1:ssä. |
| 7 | Sentinel-1 oli merkitty requester pays -datana. | Käytetään Microsoft Planetary Computerin `sentinel-1-rtc`-kokoelmaa (ilmainen, maastokorjattu) tai Copernicus Data Spacea. |
| 8 | Tietosuojaa ei käsitelty. Kiinteistötunnuksesta saa omistajan selville. | Omistajatietoja ei haeta eikä tallenneta. Kiinteistötunnusta käytetään vain sisäisesti, eikä sitä julkaista. Kohteet ovat suurhankkeita, eivät yksityishenkilöitä. |
| 9 | Ryhtin ja kaavojen puuttumisesta pääteltiin liikaa. | Ryhti on positiivinen todiste (lupa löytyy). Puuttuminen ei todista mitään, koska vanhoja kaavoja ja lupia puuttuu. |
| 10 | Pyörä keksitään uudelleen. | Verrataan valmiisiin tuotteisiin (GFW / OPERA DIST-ALERT, Metsäkeskuksen omat muutostulkinnat). Ne voivat toimia ilmaisena ensivaiheen ilmaisimena tai vertailukohtana. |
| 11 | Datakeskuskuntien lista oli käsin kerätty. | Menetelmä on hankeagnostinen: se löytää minkä tahansa laajan raivauksen (datakeskus, tuulipuisto, kaivos, logistiikka). Kuntalistaa käytetään vain laskennan rajaamiseen alussa. |
| 12 | Raportoinnin "kenelle ja miten" puuttui. | Ilmoituspaketti ja oikea vastaanottaja (kohta 6). |

---

## 1. Arkkitehtuuri

```
Havaintodata (S2, S1)  →  muutostunnistus pikseleittäin  →  klusterointi ajassa & tilassa
       →  luokittelu (metsätalous vs. maankäytön muutos)  →  ristiintarkistus (Metsäkeskus,
       Ryhti, SYKE, YVA-lista)  →  pisteytys  →  ihmisen tarkistus  →  ilmoituspaketti
```

Tulos tallennetaan GeoPackageen. Hälytysten tila (uusi / tarkistettu / ilmoitettu /
väärä hälytys) säilytetään SQLite-taulussa, jotta samaa kohdetta ei hälytetä joka ajolla.

## 2. Data

### Havaintodata
| Lähde | Kokoelma / osoite | Käyttö |
|---|---|---|
| Sentinel-2 L2A | Earth Search `https://earth-search.aws.element84.com/v1`, `sentinel-2-c1-l2a` | Optinen muutos, kasvillisuus, paljas maa, lumi |
| Sentinel-1 RTC | Planetary Computer STAC `https://planetarycomputer.microsoft.com/api/stac/v1`, `sentinel-1-rtc` (allekirjoitus `planetary-computer`-paketilla) | Pilvetön ja ympärivuotinen. Raivaus näkyy takaisinsironnan muutoksena (VH-kanava). |
| Vaihtoehto | Copernicus Data Space (openEO, ilmainen tunnus) | Laskenta palvelimella, kun skaalataan koko Suomeen |

### Viranomaisaineistot
| Aineisto | Rajapinta | Rooli |
|---|---|---|
| Metsänkäyttöilmoitukset | WFS `https://avoin.metsakeskus.fi/rajapinnat/v1/forestusedeclaration/ows` | Lisätieto: hakkuutapa, saapumisaika. **Ei suodatin.** |
| Metsämaski | `https://avoin.metsakeskus.fi/rajapinnat/v2/forestmask/ows` | Analyysin rajaus metsään |
| Latvusmalli, uusin | `https://avoin.metsakeskus.fi/rajapinnat/v1/CHM_newest/ows` | Varmistus: oliko alueella puustoa ennen |
| Metsävarakuviot | WFS `https://avoin.metsakeskus.fi/rajapinnat/v2/stand/ows` | Lisätieto |
| Suojelu- ja Natura-alueet | SYKE WFS `https://paikkatiedot.ymparisto.fi/geoserver/inspire_ps/wfs` (+ `sykeuserid`) | Herkkyys |
| Pohjavesialueet | SYKE (tarkista taso GetCapabilitiesista) | Herkkyys (vesistövaikutukset, vrt. Muhoksen hulevedet) |
| Kaavat, hankerakennukset | Ryhti, OGC API Features (ryhti.syke.fi) | Positiivinen todiste luvasta tai kaavasta |
| Kiinteistörajat, ortokuvat | MML (API-avain on) | Ihmisen tarkistus |
| YVA-hankkeet | Raavitaan ymparisto.fi/yva-hankkeet (nimi, kunta, vaihe). Tarkista käyttöehdot ja robots.txt. | Kuntatason osuma ja konteksti |

Metsäkeskus uudistaa tietomalliaan, joten kenttänimet ja versiot (`v1`/`v2`) tarkistetaan
GetCapabilitiesista. Rajapintakerros kirjoitetaan niin, että vaihtuva versio on konfiguraatiossa.

## 3. Muutostunnistus (`change.py`)

**Pohjataso:** pikselikohtainen tavallinen arvo kolmelle vuodenajalle (kasvukausi, lumikausi,
siirtymäkausi) edellisten 2–3 vuoden ajalta, mediaani ja hajonta.

**Jokainen uusi havainto** verrataan saman vuodenajan pohjatasoon:
- Kasvukausi: NDVI- ja NBR-pudotus, BSI-nousu (paljas maa).
- Lumikausi: kirkkauden ja NDSI:n nousu metsäpikselissä. Avohakkuu näkyy lumella vaaleana, kun
  ehjä metsä on tumma. Pohjoisen kaamosaika (matala aurinko) jätetään pois.
- Sentinel-1: VH-takaisinsironnan pysyvä lasku verrattuna pohjatasoon, laskettuna useammasta peräkkäisestä kuvasta pilkkukohinan takia.

**Vahvistus:** pikseli merkitään muuttuneeksi vasta, kun muutos näkyy ≥ 2 erillisessä
havainnossa tai yhdessä S2-havainnossa ja S1:ssä. Tämä karsii pilvet, varjot ja yksittäiset häiriöt.

Yksinkertainen versio ensin (z-pistemäärä pohjatasosta). Jos tarvitaan, myöhemmin
kirjallisuuden aikasarjamenetelmä (esim. CCDC- tai BFAST-tyyppinen).

## 4. Klusterointi ja luokittelu (`cluster.py`)

- Muuttuneet pikselit polygoneiksi, minimiala 0,5 ha.
- **Klusterointi:** polygonit, jotka ovat alle 300–500 m päässä toisistaan ja muuttuneet
  24 kk ikkunan sisällä, kuuluvat samaan klusteriin. Klusterille lasketaan kumulatiivinen
  pinta-ala ja kasvunopeus.
- **Luokittelu metsätalous vs. maankäytön muutos** (sääntöpohjainen aluksi):
  - paljas maa (BSI) pysyy korkeana yli kasvukauden → muutos
  - kasvillisuus palaa (NDVI nousee) → metsätalous
  - vettä (NDWI) altaissa tai ojissa, suoraviivaiset rakenteet → muutos
  - Ryhtissä hankerakennuksia → muutos (laillisen hankkeen todiste)
- Luokittelun epävarmuus raportoidaan, ei piiloteta.

## 5. Pisteytys (`score.py`)

Hälytystasot:
- **A – laaja tuore raivaus:** klusteri ≥ 50 ha tai kasvaa > 20 ha/kk. Annetaan heti, pysyvyyttä ei tarvita.
- **B – maankäytön muutos vahvistettu:** A + muutosluokka vahvistunut seuraavalla kasvukaudella.
- **Korotukset:**
  - Klusteri lähestyy tai ylittää 200 ha (YVA-laki 252/2017, liite 1, kohta 2 f, ks. alla).
  - Suojelu-, Natura- tai pohjavesialue alle 1 km päässä.
  - Kunnassa on vireillä oleva YVA-hanke, jonka vaihe on kesken.
  - Ryhtistä ei löydy lupaa tai kaavaa. Heikko signaali, ks. arvio #9.
- Metsänkäyttöilmoituksen olemassaolo **ei laske** pistemäärää. Se näytetään tarkistajalle.

Kynnysarvot (50 ha, 20 ha/kk, 300–500 m) ovat alkuarvauksia ja ne säädetään validoinnissa.

### Oikeudellinen peruste: YVA-laki 252/2017, liite 1, kohta 2 f
ELY-keskuksen lausunnon (POPELY/1470/2025) mukaan kohta koskee hankkeita, joissa **yli 200 ha
yhtenäiseksi katsottavan alueen metsä-, suo- tai kosteikkoluonto muutetaan pysyväisluonteisesti**
jollakin seuraavista tavoista:
1. uudisojitukset tai ojittamattomien soiden ja kosteikkojen kuivattaminen
2. puuston pysyvä poistaminen
3. uudistaminen Suomen luontaiseen lajistoon kuulumattomilla puulajeilla

Seuraukset suunnitelmalle:
- **Ojitus ja kuivatus kuuluvat samaan kynnykseen.** Lisää tunnistus uusille ojille ja ojittamattomien
  soiden kuivumiselle, esim. NDWI- ja kosteusmuutokset sekä Metsäkeskuksen virtausverkko vertailuna. Pinta-alat
  lasketaan yhteen puuston poiston kanssa samassa klusterissa.
- **"Yhtenäiseksi katsottava" on tulkintakysymys.** Klusterointi (300–500 m, 24 kk) on perusteltu, mutta
  raportissa kerrotaan käytetty sääntö.
- **3 § 2 mom., yksittäistapausharkinta:** YVA voi tulla sovellettavaksi myös alle 200 ha:n hankkeessa,
  jos vaikutukset ovat rinnastettavia (herkkä ympäristö, yhteisvaikutukset). Tämä perustelee A-hälytyksen
  50 ha:n rajan ja herkkyyskorotukset.
- Tarkka sanamuoto tarkistetaan vielä Finlexistä ennen julkaisua.

### Seurantakohde: Vaala
Googlea edustavan Tuike Finland Oy:n Vaalan datakeskushanke: hankealue on noin 460 ha, ja puiden kaato
on suunniteltu talvelle 2026–2027. Ilmoitettu kaatoala on enintään noin 170 ha eli alle 200 ha:n rajan
(Kaleva). Hyvä seurantakohde: pysyykö kumulatiivinen muutospinta-ala ilmoitetussa?

## 6. Tuloste, tarkistus ja ilmoittaminen (`report.py`)

- `out/<alue>/hälytykset.gpkg` QGIS:iin: klusterit, ajallinen kehitys ja ristiintarkistuksen tulokset.
- **Tarkistusnäkymä:** HTML-sivu hälytystä kohden, jossa on ennen/jälkeen-kuvat (S2), pinta-alan
  kehitys ajassa, ristiintarkistuksen tulokset ja linkki MML:n ortokuvaan.
- **Ilmoituspaketti** (PDF tai sähköpostiluonnos) tarkistetusta hälytyksestä: sijainti,
  ajankohdat, pinta-ala, kuvat ja neutraali kuvaus ("havaittu n. X ha:n raivaus, emme löytäneet
  tietoa…"). Väitteitä laittomuudesta ei esitetä.
- **Vastaanottajat asiatyypin mukaan:**
  - YVA tai hankkeen laajuus → Lupa- ja valvontavirasto (yleisöilmoitus)
  - hakkuu → Metsäkeskus
  - vesistö- tai maa-ainesvaikutukset → kunnan ympäristönsuojeluviranomainen
- Julkinen kartta vasta, kun väärien hälytysten osuus tunnetaan. Silloin vain tarkistetut tapaukset ja sanamuotona "havainto".

## 7. Validointi

- **Positiiviset:** Muhos (raivaus alkoi maaliskuussa 2026) ja Kajaani. Lisäksi muita tunnettuja laajoja
  raivauksia, kuten tuulipuistojen, kaivosten ja logistiikkakeskusten rakentaminen. Näistä tiedetään, että ne ovat maankäytön muutoksia.
- **Mittari 1, viive:** monenko päivän päästä ensimmäinen A-hälytys tulee raivauksen alusta? Tavoite on alle 30 päivää.
- **Negatiiviset kontrollit:** tavallinen metsätalouskunta ilman suurhankkeita. Kuinka monta A-hälytystä syntyy?
  Jokainen on väärä hälytys tai aidosti kiinnostava havainto.
- **Mittari 2, tarkkuus:** satunnaisotos hälytyksistä tarkistetaan ortokuvista. Tavoitteena on, että tarkistajan työmäärä
  pysyy järkevänä (esim. alle 10 hälytystä/kunta/vuosi).
- **Vertailu:** kattavatko DIST-ALERT tai muut valmiit tuotteet samat tapaukset? Jos kattavat, niitä voi käyttää
  ensivaiheen ilmaisimena, ja oma työ keskittyy luokitteluun, klusterointiin ja ristiintarkistukseen.
- **Kalibrointi:** kaikki kynnysarvot pidetään `config/params.yaml`:ssa, ja validointiajo tallentaa tulokset vertailua varten.

## 8. Skaalaus

1. Muhos, 10 × 10 km (PoC)
2. Datakeskuskunnat ja kontrollikunnat
3. Koko Suomi. Laskenta siirretään openEO:lle tai muulle palvelinpuolen laskennalle, koska S2/S1-aikasarjat
   koko maasta ovat liian raskaita paikallisesti ladattaviksi. Earth Searchin COG-tiedostot ovat
   AWS us-west-2:ssa, joten Euroopasta lukeminen on hidasta isoilla alueilla.

Ajastus: kuukausittain tai S1:n tahdissa, ja sähköposti uusista A- ja B-hälytyksistä.

## 9. Tietosuoja ja vastuu

- Omistajatietoja ei haeta. Kiinteistötunnuksia ei julkaista.
- Tallennetaan vain avointa dataa ja omia johdannaisia. Lähteiden käyttöehdot ja lisenssit kirjataan `SOURCES.md`:hen.
- Jokaisessa raportissa on menetelmäkuvaus ja epävarmuus.

---

## Repon rakenne

```
hakkuuvahti/
  PLAN.md
  SOURCES.md
  pyproject.toml
  config/
    areas.yaml        # tutkimusalueet (PoC, kontrollit)
    params.yaml       # kaikki kynnysarvot
    sources.yaml      # rajapintaosoitteet ja versiot
  src/hakkuuvahti/
    fetch_s2.py  fetch_s1.py  fetch_ref.py   # havainto- ja viranomaisdata
    baseline.py  change.py                   # pohjataso, muutostunnistus
    cluster.py   score.py                    # klusterointi, luokittelu, pisteytys
    report.py    state.py                    # tulosteet, hälytysten tila (SQLite)
    cli.py
  data/cache/
  out/
  tests/
```

Riippuvuudet: `pystac-client odc-stac planetary-computer rioxarray xarray dask geopandas shapely
rasterio owslib pyyaml requests` (+ myöhemmin `s2cloudless` tai `omnicloudmask`)

## Ensimmäiset tehtävät Claude Codelle

1. Luo repo ja `config/sources.yaml`. Hae GetCapabilities / collections kaikista
   viranomaisrajapinnoista, kirjaa tasojen nimet ja kentät, ja testaa että MML- ja SYKE-avaimet toimivat.
2. `fetch_s2.py` + `fetch_s1.py` Muhoksen 10 × 10 km alueelle, 2023-01 → nyt.
3. `baseline.py` + `change.py`: z-pistemäärä vuodenaikaa kohden. Tavoitteena on nähdä, millä päivämäärällä
   Muhoksen raivaus ensimmäisen kerran ilmaantuu. Tallenna aikasarjakuva ja muutos-GeoTIFF QGIS:iin.
4. Vasta tämän jälkeen klusterointi, pisteytys ja raportit.

---

## 10. Päivitys 2026-10-12: käyttäjät, kattavuus ja hankelista

### Käyttäjät ja tarkoitus
Palvelu antaa **järjestöille, toimittajille ja aktiiveille vihjeitä** tilanteista, joita kannattaa
tutkia tarkemmin. Arvo syntyy tarkistusvirrasta (hälytys → perusteltu, neutraali ilmoituspaketti),
ei kartasta. Siksi tarkkuus menee kattavuuden edelle: vähän ja hyviä vihjeitä.

### Käyttöliittymä vaiheittain
1. **Nyt:** QGIS ja `report.py`:n staattiset HTML-sivut hälytystä kohden. Riittää validointiin.
2. **Kun väärien hälytysten osuus tunnetaan:** kevyt tarkistussovellus pienelle luotetulle
   porukalle. Putki tuottaa `alerts.json`-tiedoston ja kuvat, ja sovellus näyttää ne ja tallentaa tilamuutokset
   (*tarkistettu / väärä hälytys / ilmoitettu*). Vaihtoehto: luontokartoittaja-appin pino (Vite, Mapbox, Vercel).
3. **Myöhemmin:** sähköpostitilaus kunnittain ja julkinen kartta, jossa on vain tarkistetut havainnot sanamuodolla "havainto".

Lukitaan jo nyt **hälytyksen tietomalli** JSON-sopimuksena (tunniste, tila, klusterin geometria
ajassa, todisteet, lähteet), jotta käyttöliittymän voi vaihtaa analyysiin koskematta.
Ennen julkista versiota ratkaistaan ylläpitäjä (henkilö tai yhdistys), joka vastaa tarkistuksista.

### Kattavuus: kaksi kerrosta
Mitattu Muhoksesta: 100 km² ja 2023-01 → nyt vievät noin 2,6 GB (S2 noin 40 MB/kk, S1 10 m noin 30 MB/kk).
Ensihaku kestää noin 45 min ja kuukausipäivitys pari minuuttia.

| Kattavuus | Tila | Ensihaku | Kk-päivitys | Paikallisesti? |
|---|---|---|---|---|
| ~100 hankealuetta (2 350 km², S1 20 m) | ~40 GB | ~1 vrk | ~3 h | kyllä |
| Koko Suomen metsät (~2 300 ruutua) | ~6 TB | ~70 vrk | ~3 vrk | ei → openEO tms. |

1. **Hankevahti (nyt):** syvä analyysi tunnetuille hankealueille. Vähän vääriä hälytyksiä ja
   konkreettinen vihje ("hankealueella X on raivattu N ha, YVA kesken").
2. **Valtakunnallinen seula (myöhemmin):** kevyt ensivaiheen ilmaisin koko Suomeen (esim. OPERA
   DIST-ALERT, soveltuvuus tarkistettava), joka etsii vain suuria (> 20–50 ha) uusia raivauksia.
   Ehdokkaat ajetaan syvän analyysin läpi. Näin löytyvät myös listaamattomat hankkeet (tuulipuistot, kaivokset).

### Hankelista
- Lähde: [Datakeskushankkeiden kansallinen rekisteri](https://www.datakeskusrekisteri.fi/), CC BY 4.0,
  `/data/hankkeet.json`. 197 hanketta, joista 150 seurattavassa vaiheessa (esiselvitys, kaavoitus, YVA,
  lupa, rakenteilla). Rekisteri on yksityishenkilön ylläpitämä esiversio, ja osa sijainneista on arvioita.
- `hakkuuvahti projects` → `data/hankkeet/hankkeet.gpkg` + `config/watchlist.yaml`:
  101 tarkastelualuetta. Tarkka sijainti: hankealue + 1 km, vähintään 3 × 3 km. Arvio: 5 × 5 km.
  Päällekkäiset alueet yhdistetään ja kohdistetaan 100 m:n hilaan.
- 25 seurattavalta hankkeelta puuttuu sijainti. Paikannetaan paikannimistä MML:n nimistörajapinnalla.
- Mahdollinen yhteistyö: rekisteri seuraa paperiprosessia ja Hakkuuvahti maastoa. Vihjeet voi linkittää
  rekisterin hankesivuille.

### Levytila (läppäri, WSL)
- Todellinen raja on Windowsin C-asema (366 GB vapaana 2026-10-12). WSL:n `df` näyttää virtuaalilevyn
  ylärajan, ja virtuaalilevy ei pienene itsestään.
- Haku pysähtyy, jos välimuisti ylittää `storage.max_cache_gb` (60) tai vapaata on alle
  `storage.min_free_gb` (100).
- S1 haetaan hankealueille 20 m:n hilaan, mikä vie neljäsosan 10 m:n hilan tilasta.

### Havaintoja toteutuksesta
- Muhoksen raivaus paikannettiin Metsäkeskuksen ilmoituksista: 27.1.–20.4.2026 noin 480 ha,
  `CUTTINGPURPOSE=5`. Koodia käytetään myös pienissä kohteissa (tiet, tontit), joten se ei yksin
  erottele suurhankkeita. Merkitys tarkistetaan Metsäkeskukselta.
- Metsämaski on tilannekuva (10/2025) ja säilytetään, koska raivatut alueet katoavat päivityksissä.
- Ryhdissä ei ole Muhoksen kaavoja, mikä vahvistaa arvion #9.
- Verkkohaut tarvitsevat GDAL-aikakatkaisut, koska muuten yksittäinen luku voi jumittaa koko haun.

### Seuraavat askeleet
1. Muhoksen validointi: millä päivämäärällä raivaus näkyy, ja paljonko liputuksia syntyy kontrollimetsään.
2. Kynnysten säätö (`params.yaml`) ja sitten Kajaani, Vaala ja yksi kontrollialue (negatiivinen).
3. Hankelistan alueiden haku vasta, kun menetelmä toimii muuallakin kuin Muhoksella.
4. Metsäpitoisuuden esiseula alueille (metsämaski WFS:stä on halpa), jotta kaupunkialueita
   (Espoo, Helsinki) ei ladata turhaan.
5. Klusterointi, pisteytys ja hälytyksen tietomalli, sen jälkeen `report.py`.

---

## 11. Varhainen hälytys: hälytystasot (2026-10-12)

**Lähtökohta:** suurhankkeissa toimenpiteitä voidaan aloittaa ennen YVA:n valmistumista. Varhaisin
signaali ei näy satelliittikuvassa vaan paperilla. Muhoksella:

| Mitä | Milloin |
|---|---|
| Kaksi metsänkäyttöilmoitusta hankealueelle, yhteensä 342 ha (> YVA-kynnys 200 ha) | 27.1.2026 |
| Ilmoitukset avoimessa rajapinnassa (UPDATETIME) | ~6.2.2026 |
| Raivaus näkyy S2:ssa ensimmäisen kerran | ~11.4.2026 |
| A-hälytys S2:lla (≥ 50 ha vahvistettu) | 29.5.2026 |

Metsänkäyttöilmoitus on tehtävä vähintään 10 päivää ennen hakkuuta. Avoin data päivittyy kaksi
kertaa päivässä (Metsäkeskuksen tietotuotekuvaus 27.11.2023). Koodit (Metsäkeskuksen koodisto
18.11.2020): `CUTTINGPURPOSE=5` = maankäyttömuodon muutos, `CUTTINGREALIZATIONPRACTICE=9` =
erityishakkuu, joka johtaa maankäyttömuodon muutokseen. Ilmoitus on hakkuuaikomus: se voi jäädä toteutumatta.

Tämä tarkentaa arviota #2. Ilmoitus ei edelleenkään ole **suodatin**: sen puuttuminen ei laske
prioriteettia. Sen olemassaolo hankealueella on kuitenkin oma, varhaisin **hälytyksensä**.

### Tasot
| Taso | Nimi | Ehto |
|---|---|---|
| **1** | Paperisignaali | Hankealueelle uusi metsänkäyttöilmoitus: maankäyttömuodon muutos (5 tai 9) tai ≥ 20 ha. Myöhemmin myös Ryhdin uudet luvat. |
| **2** | Ensimmäiset merkit | Hankealueella vahvistettua muutosta ≥ 2–5 ha. Kynnykset matalammat, koska alue on tunnettu hanke. |
| **3** | Laaja raivaus (A) | ≥ 50 ha tai > 20 ha/kk |
| **4** | YVA-kynnys lähestyy | Hankealueella kumulatiivisesti (24 kk) ≥ 150 ha ilmoitettua tai havaittua; ylittää, jos ≥ 200 ha |
| **B** | Maankäytön muutos vahvistettu | Paljas maa tai rakentaminen jatkuu seuraavalle kasvukaudelle (toteutettu, ks. alla) |

- **Korotus:** hankkeen YVA on rekisterin mukaan kesken (`esiselvitys`, `kaavoitus`, `yva_vireilla`).
- **Lähde erotellaan:** taso 4 kertoo, onko pinta-ala *ilmoitettua* (aikomus) vai *havaittua* (toteutunut).
  Ilmoitetuista pinta-aloista lasketaan geometrioiden yhdiste, jotta päällekkäisyydet eivät kerry kahdesti.
- **Ensimmäinen havaintopäivä:** työkalu kirjaa itse, milloin se näki kohteen ensimmäisen kerran
  (SQLite). Näin julkaisuviive ja hälytysviive saadaan mitattua.
- **Sanamuoto:** tasot 1–2 ovat vihjeitä tutkia asiaa, eivät väitteitä. Jokaisessa on neutraali kuvaus ja ehdotettu jatkotoimi.
- **Takautuva testi:** `--asof PVM` laskee hälytykset sen mukaan, mitä olisi ollut tiedossa kyseisenä päivänä.

### Satelliittihälytyksen aikaistaminen
1. Tunnetuilla hankealueilla matalammat kynnykset. Muhoksella z 2,5 aikaisti A-tasoa 29.5. → 3.5.
   Hankealueita on noin sata, joten väärät hälytykset pysyvät hallittavina. Muualla tiukat kynnykset.
2. S1 pilvisille jaksoille.
3. Hankealueet ajetaan muutaman päivän välein, ja kerralla haetaan vain uusin kuukausi.
4. Myöhemmin: S1-koherenssi (SLC) varhaisimmille pienille merkeille, kuten teille ja puupinoille.

### Toteutus ja Muhoksen tulokset (2026-10-12)
Tasot 1, 2 ja 4 on toteutettu (`alerts.py`, `state.py`). Takautuva viikkoajo Muhokselle 1/2025 → 10/2026:

| Ajo | Taso | Hälytys |
|---|---|---|
| 9.4.2025 | 2 | 5 ha muutos hankevyöhykkeen kaakkoiskulmassa: osuu 12/2024 maankäyttömuodon muutoksiin (2 × 6 ha) |
| 18.6.2025 | 2 | 5 ha muutos: osuu tavalliseen hakkuuilmoitukseen 4/2025 (todellinen muutos, ei hanke) |
| **11.2.2026** | **4** | **342 ha ilmoitettua maankäyttömuodon muutosta > 200 ha, YVA kesken** |
| 11.2.–23.9.2026 | 1 | 10 ilmoitusta (5–208 ha), kaikki maankäyttömuodon muutoksia |
| **15.4.2026** | **2** | **17 ha ensimmäisiä merkkejä** (S2 näkee raivauksen 11.4.) |
| 3.5.2026 | (A) | ≥ 50 ha vahvistettu (taso 3 toteuttamatta hälytyksenä) |
| 10.6. / 17.6.2026 | 4 | havaittu 199 ha / 227 ha |

Tason 2 periaatteet:
- **Herkkä vahvistus:** S2 z 2,5, S1 z 2,0 ja pysyvyysehdot kuten tavallisesti. Sitä käytetään vain hankevyöhykkeellä,
  joka koostuu 24 kk:n maankäyttömuodon muutoksista (≥ 5 ha, +400 m) ja rekisterin sijainnista.
- **Yhtenäisyys:** laikut ≥ 0,5 ha ryhmitellään 400 m:n etäisyydellä, ja hälytys syntyy, kun ryhmä on ≥ 5 ha. Ensimmäinen
  versio ilman laikkusääntöä hälytti hajanaisesta kohinasta (1 % vyöhykkeestä → 21 ha).
- **Vaimennus:** taso 2 vaimennetaan, kun alueella on jo tason 4 havaittu hälytys.
  Myöhempi muutos samalla alueella on uusi hälytys vasta yli 180 päivän päästä.
- **Tarkkuus:** tason 2 hälytykset ovat todellisia muutoksia, mutta kaikki eivät liity hankkeeseen.
  Ne ovat vihjeitä, jotka tarkistetaan kuvasta.
- **Prioriteetti (2026-10-13):** tavallinen hakkuuilmoitus ei poista vihjettä eikä laske sen prioriteettia.
  Hankealueella tavallisena hakkuuna ilmoitettu alue voi jäädä hankkeen vuoksi pysyvästi puuttomaksi, ja silloin
  kyse on maankäyttömuodon muutoksesta, jonka YVA-tarpeen arvioi viranomainen. Säännöt:
  - `korkea`: muutokselle ei ole aiempaa ilmoitusta, se osuu hankkeen kokoiseen (≥ 50 ha) maankäyttömuodon
    muutosten ryhmään, tai se on rekisterin mukaisella hankkeen sijainnilla (korotus `hankkeen_sijainnilla`).
  - `seuranta`: aiemmat (3 v) tavalliset tai pienet erilliset maankäyttömuodon muutosta koskevat ilmoitukset kattavat
    ≥ 50 % muutoksesta. Kohde pidetään listalla, ja **taso B** (paljas maa tai rakentaminen jatkuu seuraavalle
    kasvukaudelle) nostaa sen. Taso B on vielä toteuttamatta, ja se tarvitsee seuraavan kasvukauden dataa.
  - Testialueilla 13 tason 2 vihjeestä 3 sai prioriteetin `seuranta` (Muhos 1/2025, Vaala 1/2025 ja 2/2025). Hankkeiden omat
    vihjeet (Muhos 2/2026, Kajaani 2/2026) ovat `korkea`.


### Taso B toteutettu (2026-10-13)
`pysyvyys.py` + `alerts.level_b` (tietomallissa `taso: 5`, `tyyppi: pysyva_muutos`). Hankevyöhykkeen
vahvistettu muutoslaikku (≥ 2 ha) arvioidaan kesän (6–8) lumettomien havaintojen mediaanista:
- **Paljas:** ≥ 50 % laikusta NDVI < 0,25 ja BSI > 0,10, mikä tahansa kesä muutoksen jälkeen.
- **Ei palautumista:** toisena kesänä laikun NDVI-mediaani < 0,40 ja nousua alle 0,02.
- Vain pikselit, jotka olivat edeltävänä kesänä metsää (NDVI ≥ 0,6). Ilman tätä B hälytti jo
  rakennetuista kentistä, jotka metsämaski luokittelee metsäksi (sähköasema Muhoksella, teollisuuskenttä Vaalassa).
- Seurattava tason 2 vihje nousee korkeaksi (`pysyva_muutos`), kun sama alue saa tason B.

Kalibrointi testialueilla:
- Tavalliset 2025 avohakkuut: NDVI p50 0,58 ensimmäisenä kesänä ja 0,66–0,72 toisena. Yksikään ei ollut paljas.
- Muhoksen ja Kajaanin raivaukset 2026: ensimmäisenä kesänä NDVI 0,45–0,55, paljasta 0–8 %. Niitä ei vielä
  erota avohakkuusta. Ratkaisu tulee kesällä 2027, tai aiemmin, jos alueella aloitetaan maanrakennus.
- Testialueilla tasoa B ei nyt ole. **Positiivinen validointi puuttuu:** se tehdään hankelistan rakenteilla
  olevilla hankkeilla, joissa metsää on raivattu ja rakennettu 2024–2025.
- Tiedossa oleva heikkous: karu hiekkamaa ja maanmuokkaus hidastavat vihertymistä (Vaalassa
  vyöhykkeen ulkopuolella NDVI 0,3 kahtena kesänä). Siksi teksti kehottaa tarkistamaan ortokuvasta.

### Ideoita lainsäädännöstä (Yle 10.10.2026, "Googlen Muhos-hakkuissa on noussut esiin monta eri lakipykälää")
1. **Metsälakia ei sovelleta asemakaava-alueilla** (paitsi maa- ja metsätalousalueilla) eikä alueilla, joilla on
   toimenpiderajoitus asemakaavan laatimiseksi. Siellä metsänkäyttöilmoitusta ei tehdä, joten taso 1 on
   sokea. Puiden kaato on silloin rakentamislain 109 §:n valmisteleva toimenpide, josta ilmoitetaan kunnan
   rakennusvalvontaan. → Lisätään kaavatieto (Ryhti: asemakaavat ja toimenpiderajoitukset). Vahvistettu muutos
   asemakaava-alueella ilman metsänkäyttöilmoitusta saa oman korotuksen ja jatkotoimen ("kysy rakennusvalvonnalta
   valmistelevien toimenpiteiden ilmoitusta").
2. **Rakentamislain 109 § ilmoitukset** (kaivaminen, louhinta, puiden kaato) ovat uusi paperisignaali, jos ne ovat
   saatavilla (Lupapiste / Ryhti / kuntien kuulutukset). Selvitettävä.
3. **LVV:n kanta:** datakeskushankkeessa hakkuita ei käytännössä voi tehdä pelkästään metsälakiin vedoten. Tämä
   tukee periaatetta, ettei tavallinen hakkuuilmoitus laske hankealueen vihjettä (prioriteetti `seuranta`).
4. **Pinta-alan tarkkuus YVA-kynnyksen kohdalla:** Yle kertoo Kajaanissa hieman alle 200 ha ja Muhoksella noin 330 ha.
   Työkalu ilmoitti havaituksi 222 ha ja 434 ha. Havaittu ala lasketaan ilmoitusalueilta + 400 m puskuri, ja se
   sisältää myös muuta muutosta. Kynnyksen kohdalla tarvitaan konservatiivinen arvio (vain ilmoitusalueen sisältä
   ilman puskuria) ja vaihteluväli, jotta "ylittää 200 ha" ei perustu yliarvioon. → Korjattava tasolla 4.
   Tarkistus 2026-10-13: puskurin poisto ei selitä eroa. Ilmoitusalueiden sisältä (puskuri 0 m) löytyy Muhos 451 ha
   (ilmoitettu yhteensä 541 ha) ja Kajaani 223 ha (ilmoitettu 306 ha). Selvitettävä: julkisten lukujen ajankohta,
   10 m pikselien reunavaikutus ja onko mukana lievempiä muutoksia (harvennus, ajourat). Validoidaan ortokuvaa vasten.
   **Ratkaistu 2026-10-13: taso 4 ilmoittaa havaitun alan vaihteluvälinä** (`observed_range`, `pinta_ala_vali_ha`):
   - **Yläraja:** vahvistettu muutos ilmoitusalueilla + 400 m (kuten ennen).
   - **Alaraja:** vahvistettu muutos ilmoitusalueiden sisällä, rajattuna pikseleihin, jotka ovat puuttomia viimeisimmässä
     selkeässä lumettomassa kuvassa. Puuton tarkoittaa, että NDVI on alle muuttumattoman metsän 10. persentiilin samana päivänä.
   - Otsikko on "Ylittää" vain, jos alaraja on ≥ 200 ha. Jos vain yläraja ylittää, otsikko on "Saattaa ylittää" (korotus
     `saattaa_ylittaa_200ha` ja oma tunniste).
   - Erot selittyvät suurelta osin ajoituksella: Muhoksella vahvistettua oli 1.7.2026 mennessä 335 ha (julkisuudessa noin 330 ha),
     ja raivaus jatkui sen jälkeen. Kajaanissa 199 ha vahvistui vasta 1.9. mennessä.
   - Nyt: Kajaani **190–248 ha → "saattaa ylittää"** (Yle: hieman alle 200 ha), Muhos **406–544 ha → "ylittää"**.
     Takautuvasti Muhoksen "ylittää" siirtyy 17.6. → 24.6., ja Kajaanin "saattaa ylittää" on 2.9.2026.
   - Alarajan kuvapäivä kerrotaan hälytyksessä. Talvella alaraja perustuu viimeiseen lumettomaan kuvaan (enintään 8 kk),
     joten se on silloin varovaisempi.
5. Muhoksella ja Kajaanissa on julkisesti sama kysymys kuin työkalun tasoissa 4 ja B: onko kyse yhtenäisestä
   alueesta, ja onko muutos pysyvä. Näistä kahdesta tulee hyvä kuvaus käyttäjille ("miten luet hälytyksen").
6. **Lupatiedot hälytyksen tueksi (2026-10-13).** Työkalu ei voi päätellä, puuttuuko lupa. Se voi kuitenkin kertoa,
   mitä avoimista lähteistä löytyy, ja ehdottaa, mitä kunnalta kysytään. Lähteet tärkeysjärjestyksessä:
   - **MML:n maastotietokanta, rakennukset** (avoin, sama MML-avain): uusi rakennus laikussa vahvistaa tason B.
     Ennen muutosta olemassa olevat rakennukset ja kentät rajataan pois (ks. Muhoksen ja Vaalan väärät B-hälytykset).
   - **YVA-hankkeet** (ymparisto.fi): menettelyn vaihe automaattisesti rekisterin vaiheen rinnalle.
   - **Energiaviraston hankeluvat** (≥ 110 kV voimajohdot): kertovat sähköasemista ja johtokäytävistä.
   - **Ryhti:** kaavat (kuntien velvollisuus vasta 2029) ja rakentamisluvat. Selvitettävä, mitä on avoimesti saatavilla.
   - **Kuntien julkipanot ja kuulutukset** (rakentamis-, maisematyö- ja poikkeamisluvat) sekä LVV:n ympäristöluvat:
     muodot vaihtelevat, myöhemmin.
   - Lupavaatimukset riippuvat myös kunnan rakennusjärjestyksestä (RakL 42 § 2 mom.). Sähköaseman ulkokenttä tai
     muuntamo ei välttämättä tarvitse rakentamislupaa, mutta rakennukset tarvitsevat, ja kaavan vastainen sijainti
     edellyttää poikkeamislupaa.
7. **Ryhti selvitetty (2026-10-13).** Avoimet rajapinnat ovat maksuttomia, ilman avainta, CC BY 4.0 ja päivittyvät kerran vuorokaudessa:
   `https://paikkatiedot.ymparisto.fi/geoserver/{ryhti_plan|ryhti_permit|ryhti_building}/ogc/features/v1`.
   - **Kaavat (`ryhti_plan`):** vain Etelä- ja Pohjois-Savo. Muhos, Kajaani ja Vaala: 0 kaavaa. Toimenpiderajoitukset ovat
     vasta suunnitteilla. Kaavatietoa ei siis saa Ryhdistä ennen kuin kunnat toimittavat sen (velvollisuus 2029).
     Vaihtoehdot selvitettävä myöhemmin (kuntien omat WFS-palvelut).
   - **Rakentamisluvat (`ryhti_permit/open_permit_building`): koko Suomi, rakennuskohtaisesti.** Sisältää pisteen,
     päätöspäivän, karkean luokan (`avoin_rakennusluokitus`: 02 = toimisto-, tuotanto-, yhdyskuntatekniikan tai muut),
     toimenpiteen (01 uusi … 08 maisemaa muuttava toimenpide), tilan (1 suunniteltu … 5 valmistunut), kerrosalan
     ja muokkausaikaleiman. Mukana on kiinteistötunnus, jota **ei julkaista** (PLAN §9).
   - **Kajaani-Otanmäki:** 17 uuden rakennuksen lupaa luokassa 02, päätetty 4.–17.6.2025 (13 × 607 m² ja muita),
     tila "suunniteltu". Kaikki ovat 1/2026 maankäyttömuodon muutosta koskevan ilmoituksen alueella, ja alue on nyt raivattu.
     Ryhdissä viimeistään 5.9.2025. **Paperisignaali olisi tullut noin 5 kk ennen hakkuuilmoitusta ja 9 kk ennen
     A-tasoa.** Avoimesta luokasta ei näe, mitä rakennukset ovat.
   - **Muhos:** hankevyöhykkeellä ei ole luokan 02 lupia, lähin on 1,4 km:n päässä. Raivaus ilman Ryhdissä näkyvää
     rakentamislupaa on myös tieto. Siitä seuraa jatkotoimi "kysy rakennusvalvonnalta valmistelevien toimenpiteiden ilmoitusta".
   - Viive päätöksestä Ryhdin aikaleimaan on Kajaanissa 68–189 pv. Työkalun pitää kirjata itse, milloin lupa näkyi ensimmäisen kerran.
   - → **Ehdotus, taso 1b "lupasignaali":** uusi rakentamislupa (toimenpide 01/02, luokka 02, tai mikä tahansa
     toimenpide 08) hankevyöhykkeellä tai rekisterin sijainnilla. Kerrosalat summataan; kynnys esimerkiksi ≥ 1 000 m².
     Kun raivaus havaitaan, kerrotaan myös, onko vyöhykkeellä lupia.
   - **Lupasignaali toteutettu (2026-10-13):** `alerts.level1b` (`taso: 1`, `tyyppi: lupasignaali`).
     - Rajaus on koko tarkastelualue eikä hankevyöhyke. Rekisterin sijainti oli Kajaanissa 3,5 km:n päässä, ja
       vyöhyke syntyi vasta 1/2026 ilmoituksesta, jolloin signaali olisi tullut vasta 11.2.2026.
     - Kelpaavat luvat: uusi rakennus tai laajennus luokassa 02, tai mikä tahansa luokka toimenpiteellä 08.
     - Ryhmittely 400 m. Ryhmästä syntyy hälytys, jos kerrosalaa on ≥ 1 000 m² tai mukana on maisemaa muuttava toimenpide.
     - Korotukset: `hankevyohykkeella` ja `hankkeen_sijainnilla`.
     - Ensimmäinen havainto: `fetch_ref` kirjaa `nahty_ensin`. Takautuvassa testissä käytetään Ryhdin
       muokkausaikaleimaa, joka on myöhäisin mahdollinen.
     - Tasot 2, 4 (havaittu) ja B kertovat, onko vyöhykkeellä Ryhtiin kirjattuja lupia. Jos ei ole, jatkotoimi on kysyä
       rakennusvalvonnalta.
     - `fetch_ref` poistaa kiinteistötunnukset (`property_identifier`, `sijaintikiinteisto`) ennen tallennusta.
       Myös aiemmat välimuistit on siivottu.

     Takautuva testi:

     | Alue | Lupasignaali | Huomio |
     |---|---|---|
     | Kajaani | **10.9.2025** (16 lupaa, 9 185 m²) | 5 kk ennen hakkuuilmoitusta |
     | Muhos | 13.5.2026 (2 lupaa, 2 725 m², 5 km raivauksesta) | todennäköisesti ei liity hankkeeseen |
     | Vaala | 17.6.2026 (1 lupa, 1 722 m², 1 km rekisterin sijainnista) | ortokuva: heinittynyt avoin kenttä, ei metsää eikä muutosta → seuranta |
     | Puolanka | – | |

     **Maanpeite luvan kohdalla:** luvan kohta katsotaan metsäksi, jos edeltävän kesän mediaani 30 m:n säteellä on
     NDVI ≥ 0,70 ja BSI ≤ −0,15. Jos kaikki kohdat olivat avointa maata, prioriteetti on `seuranta`, ja metsään
     osuneet luvat saavat korotuksen `metsamaalla`. Metsämaski ei riitä, koska Vaalan kenttä on maskissa 100 % metsää.
     Pelkkä NDVI ei myöskään riitä, koska heinikon NDVI on 0,61. Tulokset: Kajaani `korkea`, Vaala ja Muhos `seuranta`.

---

## 12. Idea: hankkeiden löytäminen ennen maastotöitä (2026-10-12)

**Havainto:** maakauppa on usein ensimmäinen konkreettinen merkki suurhankkeesta, jopa vuosia ennen
metsänkäyttöilmoitusta (esim. Google, Vaala n. 900 ha, 2/2026).

**Periaate:** omistajatietoja ei haeta (§9). Lainhuuto- ja kauppahintatiedoissa näkyisi myyjä, joka on
usein yksityinen metsänomistaja. Ne ovat lisäksi tietääkseni maksullisia ja käyttöoikeuden takana.
Signaali hyödynnetään siksi ilman henkilötietoja:

1. **Ostaja eli yritykset:** PRH:n avoin YTJ-data. Uudet hankeyhtiöt, esim. tunnetun emoyhtiön
   tytäryhtiöt tai toimiala datakeskus. Kuntien ja valtion maakaupat ovat julkisia päätöksiä, ja
   datakeskusrekisteri kerää jo kuntien päätöksiä.
2. **Kiinteistöjaotuksen muutokset ilman omistajia:** MML:n kiinteistörekisterikartta
   (rajat). Vertaillaan tilannekuvia ajan yli. Laaja kiinteistöjen yhdistäminen tai uudelleenlohkominen
   metsäalueella kertoo, että joku kokoaa aluetta. Kiinteistötunnuksia ei julkaista.
   **Tarkistettu 2026-10-12:** MML:n avoin OGC API (`kiinteisto-avoin/simple-features/v3`, API-avain)
   antaa palstat polygoneina (`PalstanSijaintitiedot`). Mukana on vain kiinteistötunnus ja sijainti:
   ei omistajia eikä päivämääriä. **Muutoshistoriaa ei siis saa rajapinnasta.** Muutokset havaitaan
   omista tilannekuvista (esim. kuukausittain hankealueilta) vasta tästä eteenpäin, eikä
   takautuvaa testiä voi tehdä. Tunnuksia käytetään vain sisäisesti muutosten tunnistamiseen (§9).

**Rooli:** maakauppa kertoo, että hanke on tulossa, ei että metsää kaadetaan. Signaali ei siksi ole
hälytystaso vaan **hankelistan täydentäjä**. Se löytää hankkeita, joita datakeskusrekisterissä ei vielä ole,
ja lisää niille tarkastelualueen ennen maastotöitä. Seuranta tapahtuu sen jälkeen tasoilla 1–4.

**Varaus:** monesta maakaupasta ei tule hanketta, ja kauppoja tehdään muihinkin tarkoituksiin. Siksi
signaali yhdistetään muuhun tietoon (yhtiön toimiala, kunnan kaavoitusaloite) ennen kuin alue lisätään listaan.

---

## 13. Tilanne ja suunnitelma (2026-10-13)

### Tehty
- **Validointi neljällä alueella:**
  - Muhos ja Kajaani (hankkeet) löytyivät.
  - Vaala (tuleva hanke) ja Puolanka (kontrolli) eivät antaneet tason 4 hälytyksiä.
- **Hälytystasot:**
  - Taso 1: metsänkäyttöilmoitukset ja **lupasignaali** Ryhdin rakentamisluvista. Kajaanissa lupasignaali olisi tullut
    10.9.2025, viisi kuukautta ennen hakkuuilmoitusta.
  - Taso 2: prioriteetti `korkea` tai `seuranta`. Tavallinen hakkuuilmoitus ei laske prioriteettia pois.
  - Taso 4: havaittu ala vaihteluvälinä. "Ylittää" vain, jos alaraja ylittää kynnyksen.
  - Taso B: pysyvä muutos.
- **Tietosuoja:** kiinteistötunnukset poistetaan Ryhti-aineistoista jo haettaessa.
- **Hankelistan 101 alueen haku on käynnissä** (`out/watchlist/`, `progress.log`).

### Käynnissä
1. **Esiseula** (`hakkuuvahti triage` → `out/watchlist/jarjestys.csv`) järjestää hakujonon. Ensin tulevat metsäiset
   alueet, joilla on jo paperisignaali, sitten alueet, joilla YVA tai kaava on kesken. Vähämetsäiset (< 30 % metsää)
   siirtyvät loppuun. Kun viiteaineistot on haettu kaikille alueille, haku käynnistetään uudelleen tässä järjestyksessä
   skriptillä `run2.sh`. Siinä kunkin alueen analyysi ajetaan heti haun jälkeen, yksi kerrallaan.
   **Käynnistetty 2026-10-13 klo 10.05.** Vähämetsäisiä 10, kärjessä Pyhäjoki 2, Toholampi, Keminmaa ja Vaala 3.

### Hälytyslistasivu (2026-10-13)
- https://claude.ai/artifact/MNRdJo5zRLqCe7UhredA4H. Sivu on yksityinen, ja omistaja jakaa sen Share-valikosta.
- Hälytykset ovat sivun tietokannassa, kokoelmassa `halytykset` (vain omistaja kirjoittaa). Käyttäjien merkinnät ovat kokoelmassa
  `tilat` (tila ja huomio; Contributor ja ylöspäin kirjoittavat).
- **Päivitys:** `hakkuuvahti alerts <alue>` → `hakkuuvahti export` → tiedostot `out/halytykset_export/*.json` kirjoitetaan
  kokoelmaan `halytykset` (ArtifactData batch, 50 kerrallaan). Sivua ei tarvitse julkaista uudelleen.
- Kontrollialueet (`role: negative`) jätetään pois. Kiinteistötunnuksia ei viedä.
- **Kohdenäkymä** (`#kohde-<alue>`, 2026-10-13): avainluvut, aikajana (takautuva ajo 14 pv välein), kertymäkaavio
  (vyöhyke vs. skaalattu kontrollimetsä), Sentinel-2 ennen/jälkeen, rajaukset ja muutoskartta sekä alueen hälytykset.
  Aineisto: `hakkuuvahti kohde <alue>` → `out/<alue>/kohde.json` + JPEG:t → `export` → kokoelmat `kohteet` ja `kuvat`.
  Kuvat ovat tietokannassa data-URI:na (alle 256 KiB / dokumentti, koko tietokanta enintään 100 Mt, arvio noin 25 Mt / 100 aluetta),
  koska assets-kykyä käyttävää sivua ei voi jakaa organisaation ulkopuolelle.
- **Havaitut tilanteet ja viestipohjat** (`tilanteet.py`, 2026-10-13). Tilanteet ovat havaintojen yhdistelmiä, joista
  pyydetään viranomaisen arvio. Ne eivät ole väitteitä rikkomuksesta.
  - Tilanteet: `raivaus_ennen_yva`, `kynnys_yva_tuntematon`, `kynnys_useilla`, `tavallinen_puuttomaksi`,
    `raivaus_ilman_lupaa`, `muutos_ennen_ilmoitusta`, `lupa_ennen_yva`.
  - Raivattu ala lasketaan vain muutoksesta, jota tavallinen hakkuuilmoitus ei selitä: tason 4 varovainen alaraja
    tai korkean prioriteetin tasot 2 ja B. Hankevyöhykkeen koko kertymä sisältäisi tavallisia avohakkuita.
  - Nyt tunnistuu:
    - Muhos: raivaus ennen YVA:ta ja raivaus ilman Ryhdissä näkyvää lupaa
    - Kajaani: kynnys ylittyy, YVA:n tila ei tiedossa
    - Vaala, Puolanka ja Pyhäjoki 2: ei tilanteita
  - Viestipohjat sivulla (muokattava luonnos, kopiointi, käsittelytila; palvelu ei lähetä viestejä):
    - Lupa- ja valvontavirasto (kirjaamo@lvv.fi, YVA-yhteysviranomainen 1.1.2026 alkaen): selvityspyyntö
    - kunnan rakennusvalvonta: asiakirjapyyntö julkisuuslain (621/1999) nojalla
    - Metsäkeskus (kirjaamo@metsakeskus.fi): asiakirjapyyntö ilmoitusnumeroineen
    - toimittaja tai järjestö: vinkki
  - **Tarkistettava:** lakiviitteet ja yhdistysten oikeus pyytää valvontatoimia (YVA-laki, ympäristönsuojelulaki),
    rakentamislain valmistelevien toimenpiteiden pykälä sekä kuntakohtaiset kirjaamo-osoitteet.
- Sivun lähde on repossa: `web/halytyslista.src.html` + `web/suomi_3067km.json`, kokoaminen `python3 web/build.py` → `out/web/`.
- Avoimia asioita: sivulta puuttuvat vanhentuneiden hälytysten poisto (hälytys, joka ei enää ole voimassa, jää näkyviin) ja kuvat
  (Sentinel-2-rajaukset assets-kyvyllä).

### Muutos keskeytyskehotuksen jälkeen (2026-10-13)
- `hakkuuvahti keskeytys <alue>` (`keskeytys.py`); kehotukset kirjataan käsin `config/keskeytykset.yaml`:iin
  (LVV 6.10.2026, Muhos ja Kajaani, määräaika 23.10.). Mukana kohde.jsonissa ja tilanteena `muutos_keskeytyksen_jalkeen`.
- S2: viimeisin selkeä kuva ennen vs. jokainen kuva jälkeen; NDVI-lasku vuodenaikakorjattuna, kontrollimetsä
  (> 1 km vyöhykkeestä) skaalattuna. Luotettava kuva = näkyvyys ≥ 95 % ja kontrollissa < 5 ha.
- S1: VH-mediaani ratakohtaisesti 24 pv ennen vs. jälkeen, vuodenaikakorjattuna. Kalibrointi Muhoksella:
  6/2026 kahden viikon jaksot 7–17 ha (kontrolli ≤ 1), viisi raivauksetonta jaksoa ≤ 2 ha. Tutka näkee vain
  5–13 % raivatusta alasta. **Herkkyystesti** aiemmalla varmistetulla raivauksella: Muhos 11 % (riittää),
  Kajaani 1 % (ei riitä; kesän raivaukset eivät näy VH:ssa).
- Tulos 13.10.: Muhos *ei näkyvää muutosta* (S2 11.10. 0 ha, S1 0 ha); Kajaani *epävarma* (11.10. utuinen).

### Viestipohjien lakiviitteet (tarkistettu 2026-10-13, Finlexin avoin data)
- **YVA-laki (252/2017)** 25 §: lupaa hankkeen toteuttamiseen ei saa myöntää ennen arviointiselostusta ja perusteltua
  päätelmää. 35 §: jos toteuttaminen ei edellytä lupaa ja siihen ryhdytään ennen arviointia, toteuttaminen voidaan
  uhkasakon uhalla määrätä keskeytettäväksi. 34 §: valittaja voi vedota arvioinnin puuttumiseen lupapäätöksestä
  valittaessa. Yhdistyksen vireillepano-oikeutta YVA-laissa ei ole; selvityspyyntö on vapaamuotoinen. Finlexin
  ajantasainen teksti (2025-06-27) nimeää vielä ELY-keskuksen; tehtävät siirtyivät LVV:lle 1.1.2026 (819/2025 ym.).
- **Rakentamislaki (751/2023)** 109 §: puiden kaataminen, kaivaminen ja louhinta ennen rakennustyön aloittamista on
  ilmoitettava rakennusvalvontaan etukäteen, ja maisematyölupaa koskevia säännöksiä noudatetaan. 53 §: maisematyölupa
  (toimenpiderajoitus asemakaava-alueella ja tietyin ehdoin yleiskaava-alueella). 146 §: työn keskeyttäminen,
  147 §: uhkasakko ja teettämisuhka.
- **Ympäristönsuojelulaki (527/2014)** 186 §: rekisteröidyllä yhdistyksellä on vireillepano-oikeus, mutta vain
  pilaantumista koskevissa valvonta-asioissa (175, 176, 180, 181 §). Puiden kaataminen ei yleensä ole pilaantumista,
  joten pohjissa ei viitata siihen.
- Kuntien kirjaamo-osoitteita ei ole lisätty pohjiin; ohje on "kunnan kirjaamo, osoite kunnan verkkosivuilta".

### Uutisvertailu ja Syken Tarkka (2026-10-14)
- **Yle 7.10. ja 8.10.2026** (74-20250288, 74-20250418): Googlen mukaan Muhoksella on kaadettu noin 330 ha ja
  Otanmäessä hieman alle 200 ha. Muhokselle istutetaan 130 ha. Muhoksen datakeskuksesta on poliisin esitutkinta.
  Drone-kuvissa työt näyttivät loppuneen heti kehotuksen jälkeen (vrt. oma tulos: Muhos ei näkyvää muutosta).
- **Vertailu omiin lukuihin:**
  - Otanmäki: havaittu 180–226 ha (9.9.) ja yhtiön alle 200 ha sopivat yhteen. Ilmoitettu 307 ha ≠ kaadettu.
  - Muhos: havaittu 406–544 ha vs. yhtiön 330 ha. Selvitetty jo (ks. lainsäädäntöideat, kohta 4): 330 ha on
    pääalue, ja vahvistettua muutosta oli 1.7.2026 mennessä 335 ha; raivaus jatkui sen jälkeen.
- **Syken Tarkka** (tarkka.syke.fi): katselupalvelu Syken avoimille satelliittiaineistoille. Maalle vain
  Sentinel-2/Landsat-todellisvärikuvat (sama Copernicus-data, jota haemme itse); muut tuotteet ovat vesistöjä
  (levä, sameus, klorofylli, SST) ja SAR. Ei maanpeitteen muutostuotetta. Julkinen WMS
  (`geoserver2.ymparisto.fi/geoserver/eo/wms`) sisältää vain vesituotteita; todellisvärikuvat tulevat
  dokumentoimattomasta `tarkkaapi`:sta. Sovellus ei näytä tukevan pysyviä linkkejä (sijainti + päivä).
  - **Hyöty:** riippumaton, viranomaisen ylläpitämä tarkistuspaikka käyttäjille (Yle käytti Tarkan kuvia
    Otanmäestä). Kohdenäkymään voi lisätä ohjeen "tarkista itse Tarkassa: päivä + koordinaatit".
  - Ei tarvita tunnistukseen: oma S2 L2A -ketju pilvimaskeineen on tarkempi ja automatisoitavissa.

### Seuraavaksi
1. **Siirtymä omaan palveluun** (julkinen sivu, viikoittainen automaattinen ajo, valinnainen Google-kirjautuminen):
   suunnitelma ja avoimet päätökset tiedostossa `docs/migraatio.md` (14.10.2026).
2. **Taso B:n positiivinen validointi** rakenteilla olevilla hankkeilla, kun niiden data valmistuu.
3. **Hälytyslista käyttäjille:** sivu, jossa ovat kaikkien alueiden hälytykset prioriteetin mukaan, kartat ja ohje
   "miten luet hälytyksen" (yhtenäisyys, pysyvyys, vaihteluväli, puuttuvat luvat).
4. **Säännöllinen ajo** kahdesti viikossa (vain uusin kuukausi) ja ilmoitus uusista hälytyksistä.
5. **Lisälähteet:**
   - YVA-hankelista (ymparisto.fi; käyttöehdot ensin)
   - MML:n rakennukset tason B tueksi
   - kuntien asemakaavat (Ryhdissä vasta Savo)
   - Energiaviraston hankeluvat
   - 25 sijainnittoman hankkeen paikannus
6. **Myöhemmin:**
   - taso 3 (A) hälytykseksi
   - kiinteistöjaotuksen tilannekuvat (§12)
   - Planetary Computerin vertailu hiljaisella verkolla

## 14. Pyhäjoki (Yle 10/2026) ja hankkeen pilkkominen (2026-10-21)

**Uutinen** (yle.fi/a/74-20252167): Pyhäjoen kunta hakkasi talvella 2024–2025 noin 100 ha Hypercon datakeskusalueelta.
YVA alkoi vasta 7/2025, ja hankealue oli siinä 240 ha. Kunnan mukaan hakkuut "jäivät selvästi alle 200 ha:n rajan".
Juttu ei puhu suoraan pilkkomisesta, mutta asetelma on juuri se: osa hankealueesta raivataan ennen YVA:a, ja
jokainen osa yksinään jää kynnyksen alle.

**Mitä työkalu näkee (alue `pyhajoki`):**

| Ilmoitus | Saapui | ha | Laji |
|---|---|---|---|
| 1-2024-110973 | 11.10.2024 | 62 | maankäyttömuodon muutos (5/9) |
| 1-2024-141469 | 3.12.2024 | 59 | maankäyttömuodon muutos |
| 1-2026-61890, -63001, -76094, -81940 | 29.5.–13.8.2026 | 44 + 19 + 16 + 6,5 | maankäyttömuodon muutos |

- Saman 400 m:n ryhmän ilmoitettu ala (yhdiste, tarkastelualueen ilmoitukset) oli 13.8.–10.10.2026 199,9 ha.
- **Puute 1: liukuva 24 kk:n ikkuna "unohtaa" pilkotut osat.** Taso 4 olisi 13.8.2026 sanonut "Lähestyy 200 ha:n
  YVA-kynnyksen: 199,9 ha ilmoitettu". 11.10.2026 ilmoitus 1-2024-110973 putosi ikkunasta, ja ryhmä laski 140 ha:iin,
  joten nyt ilmoitetusta ei hälytetä lainkaan. Työkalu näki alueen ensimmäisen kerran 18.10., joten hälytystä ei
  koskaan syntynyt. Havaittu ala oli 85–221 ha ("saattaa ylittää").
- Takautuvasti 12/2024 työkalu olisi antanut kaksi tason 1 hälytystä (62 ja 59 ha), mutta ei tasoa 4 (124 ha < 150).
  Kunnan "alle 200 ha" pitää paikkansa yksittäisenä toimena; pilkkominen näkyy vasta, kun summaan otetaan koko hanke.

**Ehdotukset (pilkkominen):**
1. **Hankekohtainen kertymä liukuvan ikkunan tilalle.** Kun alueella on rekisterin hanke, lasketaan kaikki
   hankevyöhykkeen maankäyttömuodon muutokset hankkeen ensimmäisestä tunnetusta päivästä (tai 5 vuoden ajalta) eikä vain 24 kk.
   24 kk jää hankkeettomille alueille.
2. **Hälytys ei saa kadota.** Kerran ylitetty taso 4 pysyy listalla (tila "historiallinen"), vaikka ikkuna siirtyy.
3. **Ryhmittely hankkeen mukaan.** Hankevyöhykkeen sisällä osat kuuluvat samaan hankkeeseen, vaikka väli olisi > 400 m.
   Erittely kertoo osien määrän, aikavälin ja osuuden ennen ja jälkeen YVA:n alkua.
4. **Uusi korotus `pilkottu`:** ≥ 2 ilmoitusta, jotka ovat erikseen < 200 ha mutta yhdessä ≥ 150/200 ha, ja ainakin
   osa on tehty ennen YVA:n alkua tai perusteltua päätelmää. Teksti neutraalisti: "osat ovat yksin kynnyksen alle,
   yhdessä yli; yhtenäisyyden arvioi viranomainen". Taustaksi YVA-laki 3 § 2 mom. (harkinnanvarainen YVA pienemmillekin)
   ja EU-oikeuden periaate, ettei hanketta saa pilkkoa YVA:n kiertämiseksi.
5. **Hankealueen koko vs. jo raivattu.** Jos hankealueen pinta-ala tiedetään (YVA-ohjelma, kaava, rekisteri), kerrotaan
   "raivattu tai ilmoitettu X ha / hankealue Y ha". Pyhäjoella 124 ha / 240 ha jo 12/2024.
6. Huomio: osa vuoden 2026 ilmoituksista on tehty YVA:n päätelmän (17.6.2026) jälkeen, jolloin tilanne on eri.
   YVA-tila on jo kortissa; erittelyssä näytetään, kuinka paljon pinta-alasta on ennen ja jälkeen menettelyn.

**Arvokkaat kohteet pinta-alasta riippumatta:**
Nämä suojat eivät riipu 200 ha:n kynnyksestä:
- LsL 78 § (luontodirektiivin liitteen IV(a) lajit, esim. liito-orava, viitasammakko, lepakot, saukko): lisääntymis- ja levähdyspaikan hävittäminen ja heikentäminen on kielletty.
- Vesilaki 2:11 (luonnontilaiset norot, alle 1 ha:n lähteet, pienet lammet): vaarantava muuttaminen on kielletty.
- Metsälaki 10 §: erityisen tärkeät elinympäristöt metsänkäsittelyssä.
- LsL 64–65 §: suojellut ja uhanalaiset luontotyypit, rajauspäätöksellä.

Kokeillut lähteet (21.10.2026, Pyhäjoki):
- **Laji.fi, VIRVA-rajaus** Luontokartoittajan välityspalvelimen kautta: tarkastelualueelta 137 havaintoa. Hankevyöhykkeellä on
  liitteen IV lajeja: viitasammakko 12.5.2025 (3 havaintoa maankäyttömuodon muutosten ilmoitusalueilla), pohjanlepakko
  2024–2025 (1 ilmoitusalueella), saukko. Lisäksi EN/VU-lintuja ja mehiläishaukka 2018 ilmoitusalueella. Liito-oravaa ei löytynyt.
  Moni havainto on vuodelta 2025, eli luultavasti YVA-selvityksistä.
- **Metsäkeskuksen habitat-WFS** (`avoin.metsakeskus.fi/rajapinnat/v1/habitat/ows`, `v1:habitat`) palauttaa
  bboxista 18 kuviota. Kentät `SPECIALFEATURECODE` ja `CUTTINGRESTRICTION` on vielä tulkittava (Luontokartoittajan
  `ELINYMPARISTOT_REFERENCE.md`).
- Metsänkäyttöilmoituksissa on jo kenttä `HABITATCODE`. Pyhäjoella se on 0 kaikissa ilmoituksissa. Halpa signaali, koska data on jo välimuistissa.

Ehdotus, **luontoarvosignaali** (oma tyyppi, ei uusi taso):
- Vahvistettu muutos tai maankäyttömuodon muutoksen ilmoitus osuu ≤ 50 m:n päähän
  - liitteen IV(a) lajin havainnosta (tarkkuus ≤ 100 m, 2010–)
  - 10 §:n elinympäristöstä, `HABITATCODE` > 0
  - norosta tai lähteestä (MML:n maastotietokannan virtavesi- ja lähdekohteet)
- Teksti: "alueelta on havaintoja / kirjattu elinympäristö", ei "suojelukohde tuhottu". Havainto ei todista lisääntymispaikkaa.
- Rajoitteet:
  - laji.fi karkeistaa sensitiiviset lajit, eikä ELY-keskusten liito-oravarekisteri ole kokonaan avoin, joten havainnon puuttuminen ei kerro mitään
  - hakkuuvahti tarvitsee oman laji.fi-tokenin (ei Luontokartoittajan välityspalvelinta), lisenssit tarkistetaan (SOURCES.md)
- Jatkotoimi: "pyydä YVA-selostuksen luontoselvitys / kysy ELY:ltä tai LVV:ltä, onko lisääntymispaikka rajattu".
- Luontokartoittajasta voi siirtää VIRVA-määrittelyn (`VIRVA` ja `matchesVirva` tiedostossa `speciesObservationsData.js`), laji.fi:n warehouse-parametrit ja
  habitat-WFS:n tulkinnan. Myöhemmin kohdesivulta voisi olla linkki "avaa alue Luontokartoittajassa".

**Toteutettu 2026-10-21 (kohdat 1–2):**
- Taso 4 ja tilanne `kynnys_useilla` laskevat hankealueella 60 kk:n ajalta (`l4_project_window_months`,
  `alerts.l4_window_months`), muualla 24 kk.
- Havaittu ala lasketaan ryhmän varhaisimmasta ilmoituksesta, ei koko 60 kk:n ajalta: yläraja ei kerää vuosien tavallisia hakkuita.
- Kerran ylitetty tai mahdollisesti ylitetty taso 4 säilyy listalla (`_kept_level4`, `state.stored`, kenttä
  `viimeksi_voimassa`), ellei saman lähteen tason 4 hälytys kata samaa aluetta.
- Pyhäjoki nyt:
  - "Lähestyy 200 ha:n YVA-kynnyksen: 199,9 ha ilmoitettu" (6 ilmoitusta 10/2024–8/2026)
  - "Saattaa ylittää: 145–222 ha havaittu" (aiemmin 85–221 ha)

**Toteutettu 2026-10-21 (luontoarvosignaali, lajihavaintojen esilaskenta):**
- `lajit.py`: laji.fi:n **julkinen** tietovarasto (`api.laji.fi/warehouse/query/unit/list`, `API-Version: 1`), ei
  Luontokartoittajan välityspalvelinta eikä OGC-kokoelmaa. Token `LAJI_API_TOKEN` luetaan Luontokartoittajan
  secrets.env:stä (config.load_secrets). Rajaus: VIRVA-listat TAI CR/EN/VU, 2010–, tarkkuus ≤ 100 m, laatu ei virheellinen.
  Tallennus `ref.gpkg`-tasoon `lajihavainnot`; haku kuuluu `fetch_ref.run`iin, joten viikkoajo päivittää sen.
  Erillinen `hakkuuvahti lajit [alueet]` hakee vain havainnot ja ajaa hälytykset.
- Tarkistettu: Pyhäjoen liitteen IV havainnot (LajiGIS-seurantakohteet) ovat julkisessa rajapinnassa
  `secureLevel: NONE`, tarkkuus 1 m. Karkeistetut (sensitiiviset) havainnot putoavat tarkkuusrajaan.
- Esilaskenta `alerts.run`issa (vain nykyhetken ajo, ei takautuva): hälytyksen alueelta tai ≤ 50 m (`lajit.distance_m`)
  havainnot lajeittain kenttään `luontoarvot` (myös valmis teksti) + laji.fi-todisteet; sivulla oma näkymä (kohdesivun osio Luontoarvot, korttien lajilista, etusivun suodatin). Korotus `luontoarvo`, kun lähellä
  on liitteen IV tai erityisesti suojeltava laji. Lupasignaalit ohitetaan. Havaintojen koordinaatteja ei viedä sivulle.
- **Elinympäristökoodit tulkittu 2026-10-21** Metsäkeskuksen MKI-koodistosta (`config/mki_koodisto.yaml`):
  `HABITATCODE` = metsälain 10 §:n erityisen tärkeä elinympäristö (1 pienveden lähiympäristö, 2 rehevä korpi,
  3 lehtolaikku, 4 kangasmetsäsaareke suolla, 5 rotko/kuru, 6 kalliojyrkänteen alusmetsä, 7 hietikko/kivikko),
  `DETAILEDHABITATCODE` sen tarkenne (esim. 614 lähde, 618 puro, 623 noro), `OTHERHABITATCODE` muu luontokohde
  (esim. 22 Natura 2000, 640 liito-oravan esiintymisalue), `HABITATOPERATION` kohteeseen kohdistuva toimenpide.
  Merkinnät ovat yleensä pieniä erillisiä kuvioita ilmoituksen sisällä. Hälytyksiin liitetään kuviot, joilla on
  10 §:n elinympäristö tai muu luontokohde; korotus Natura 2000:sta ja liito-oravan esiintymisalueesta, vesilain
  2:11 §:n maininta lammesta, lähteestä, lähteiköstä, norosta ja tihkupinnasta. Välimuistissa maankäyttömuodon
  muutoksen ilmoituksissa on 3 liito-oravan esiintymisaluetta (Kangasala) ja 1 Natura 2000 -kuvio (Joroinen), mutta
  ne eivät osu hälytysten alueelle; 21.10. osuma vain Loviisa 2 (rehevä korpi ja letto, 4,8 ha, taso B).
- **Kuvion säilyminen (2026-10-21, `lajit.preserved`):** vahvistettu muutos (`muutos.tif`, koko tarkastelujakso)
  kuvion metsäpikseleillä rasterin sisäpuolisesta osasta. Muuttunut ≥ 50 %, osittain ≥ 15 %; ei arvioitavissa, jos
  alle 10 pikseliä rasterissa tai alle puolet metsämaskissa (kallio, avosuo). Lisäksi ensimmäinen vahvistus, osuus ennen
  ilmoituksen saapumista ja kuviolle ilmoitettu hakkuutapa (`cuttingrealizationpractice` koodistoon). Korotus
  `luontokohde_muuttunut` vain tilasta muuttunut (osittainen voi olla naapurikuvion reunaa).
  Koko aineisto 21.10. (kaikki luontokohdekuviot alueiden sisällä, ei vain hälytyksissä): 163 ei muutosta, 42 muuttunut,
  23 osittain, 38 ei arvioitavissa. Muuttuneista suurimmalle osalle on ilmoitettu avo- tai harvennushakkuu itse
  kuviolle, eli muutos vastaa ilmoitusta (10 §:n elinympäristön avohakkuu on silti merkityksellinen tieto); harvennus
  näkyy muutoksena yllättävän usein (13 muuttunut / 87), joten tunnistus ei erota hakkuutapoja. Hälytyksiin osuu vain
  Loviisa 2 (osittain, 26 % 1,7 ha:n osalta, muutos enimmäkseen ennen ilmoitusta).
- **Luontokohdekuvioiden seuranta hälytysten ulkopuolella (2026-10-21, `lajit.habitat_alerts`):** oma hälytys
  (taso 0, tyyppi `luontokohde`, tunniste `<alue>:L:<ilmoitus>`), kun tarkastelualueen kirjattu kuvio on muuttunut
  (≥ 50 %), ensimmäinen vahvistus `kuvio_halytys_alkaen` (2025-01-01) jälkeen eikä kuvio ole (≥ 10 % alastaan) muun
  hälytyksen alueella. Kuviot ryhmitellään ilmoituksittain. Prioriteetti korkea hankevyöhykkeellä tai
  maankäyttömuodon muutoksen ilmoituksessa, muuten seuranta. Teksti: muutos ei kerro luvallisuutta; ominaispiirteet ja
  metsälain 11 §:n poikkeusluvan arvioi Metsäkeskus. Ei takautuvissa ajoissa (aikajana ei näytä näitä).
  21.10.: 35 hälytystä, 7 korkealla (mm. Joroinen 2: Natura 2000 -kuvio maankäyttömuodon muutoksen ilmoituksessa,
  66 % muuttunut; Rovaniemi: 26 ha pienveden lähiympäristöä hankevyöhykkeellä).
- **Puuttomuus kuviolla (2026-10-21, ortokuvatarkistuksen tilalle):** MML:n ortokuvalle ei saa kuvausajankohtaa
  rajapinnasta, ja ortokuvat päivittyvät 3–10 vuoden välein, joten ne näyttävät yleensä tilanteen ennen vuoden
  2025 jälkeistä muutosta (ihmisen tarkistus Karttapaikka-linkistä). Automaattinen tarkistus on
  `pysyvyys.latest_treeless`: muuttuneen tai osittain muuttuneen kuvion metsäpikseleistä puuttomia uusimmassa
  selkeässä S2-kuvassa (`puuton_osuus`, `puuton_pvm`). Kalibrointi 48 muuttuneella kuviolla: ilmoitettu avohakkuu
  0,43–0,99 (yksi 0,0 — Kouvola, ilmoitus 2026, ehkä vielä tekemättä), harvennus ja ensiharvennus yleensä 0–0,04;
  poikkeuksina harvennukset Raumalla, Pornaisissa, Merijärvellä ja Parkanossa (0,40–0,58). Merkintä `kuvio_puuton`
  (≥ `kuvio_puuton` 0,5), teksti mainitsee harvennuksen mahdollisuuden alle 0,15:n osuudella. Prioriteettia
  merkintä ei nosta: korkeita olisi tullut 15 lisää (22/35), enimmäkseen avohakkuita kaukana hankkeista.
- **Pienvedet (2026-10-21, `pienvedet.py`):** MML:n maastotietokannan lähteet (36100) ja 2–5 m:n virtavedet (36312)
  sekä SYKE:n PUROHELMI-mallin purot (ennustettu habitaatin luonnontilaisuusluokka 1–5, tarkka/keskitarkka/epätarkka),
  haku `fetch_ref`:n mukana ref.gpkg:hen. `lajit.annotate` liittää ≤ 50 m:n päässä olevat kenttään
  `luontoarvot.pienvedet`; korotus `pienvesi` lähteestä tai luokan 4–5 purosta, jonka ennuste ei ole epätarkka
  (ei vaikuta prioriteettiin). Kalibrointi 14 alueella (89 kirjattua pienvesikuviota, 50 muuta luontokohdekuviota
  vertailuna, 10 m puskuri): lähde 10 % / 0 %, Purohelmi 30 % / 2 %, 2–5 m virtavesi 8 % / 2 %, yhdessä 35 % / 2 %.
  Alle 2 m:n virtavesiä (36311) ei käytetä: mutkainen uoma 62 % / 38 %, eli mutkaisuus ei erota noroa ojasta. Yhdelläkään
  neljästä kirjatusta norosta ei ollut maastotietokannan viivaa. Purohelmi luokittelee monet kirjatut purot luokkaan 1,
  joten luokka on vain lisätieto. SYKE:n "Virtavesien (alle 5 m) ennustettu puromaisuus" (oja vai puro, 8,2 Gt)
  saatavilla vain pyynnöstä; se ratkaisisi norot ja pienet purot. 21.10.: pienvesiä 28 hälytyksessä 263:sta,
  korotusta ei yhdessäkään (luonnontilaiset ennusteet hälytysten lähellä epätarkkoja). Lähdettä ei ole yhdenkään
  hälytyksen lähellä.
- **Metsäkeskuksen 10 §:n rekisteri (2026-10-21, habitat-WFS, `lajit.registry`):** `v1:habitat` on metsävaratiedon
  vanhan mallin kuvioita. `SPECIALFEATURECODE` = kohteen tyyppi samalla koodistolla kuin ilmoitusten
  `DETAILEDHABITATCODE` (618 puro, 602 vähäpuustoinen suo, 540 kallio, 623 noro, 614 lähde …);
  `SPECIALFEATUREADDITIONALCODE` (43, kemera-koodistossa "erittäin tärkeä elinympäristö") ja rajoituskentät (9) ovat
  vakioita kaikissa 384 tarkistetussa kohteessa, joten niistä ei saa lisätietoa. Uusi tietomalli 2.1.3 (2026):
  `HABITATID`, `HABITATCODE`, rajoituskentät poistuvat; koodi lukee kumman tahansa. Aineisto kerätty pääosin
  1998–2011, uudet kohteet maastossa varmennettuja, suuri osa kohteista puuttuu (tietotuotekuvaus).
  Haku `fetch_ref`:n mukana (`metsalaki_kohteet`): 3 204 kohdetta 104 alueella. Kohde, joka on sama kuin ilmoituksen
  10 §:n kuvio (päällekkäin yli puolet pienemmästä), näytetään ilmoituskuviona (`rekisterissa`). Rekisterikohteelle
  liitetään sen alueen ilmoitukset ja suurimman päällekkäisen ilmoituskuvion hakkuutapa sekä ≤ 20 m:n päässä olevat
  viereiset ilmoitukset (kohde on usein rajattu hakkuukuvion ulkopuolelle). Seuranta kuten ilmoituskuvioilla
  (tunniste `<alue>:L:R<id>`), korotus `ei_ilmoitusta`, kun ilmoitusta ei ole kohteella eikä 20 m:n päässä.
  **Reunavaikutus:** oma luontokohdehälytys nyt vain, jos myös kuvion sisäosa (10 m reuna pois, `kuvio_reuna_m`)
  on muuttunut ≥ 50 % ja siinä on ≥ 10 pikseliä. Ilman tätä 13 rekisterihälytystä, joista monen sisäosassa 1–4
  pikseliä. 21.10.: 39 luontokohdehälytystä (32 ilmoituskuviota, ennen 35; 7 rekisterikohdetta), 10 korkeaa;
  rekisteristä korkeaksi hankevyöhykkeellä Hämeenlinna (rehevä korpi), Nokia (puro, ei ilmoitusta lähellä, puuton 0 %)
  ja Vaala (puro). Pudonneista ilmoituskuvioista Nokian 0,2 ha:n puro (maankäyttömuodon muutos) oli korkea.
- Avoinna: Syken puromaisuusaineiston pyyntö (norot),
  laji.fi-lisenssien kirjaus SOURCES.md:hen (aineistokohtainen, Pyhäjoella CC-BY).
