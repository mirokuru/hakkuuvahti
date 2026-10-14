# Siirtymä omaan palveluun (suunnitelma 14.10.2026)

Tavoite: Hakkuuvahti toimii ilman claude.ai-tiliä ja päivittyy itsestään kerran viikossa. Hälytyslistasivu
(claude.ai-artifact) on toiminut pilottina; sen tilalle tulee julkinen verkkosivu ja palvelin, joka ajaa
analyysin ajastetusti.

## Miksi
- **Tavoitettavuus:** artifactin näkeminen vaatii claude.ai-kirjautumisen tai jakolinkin, eikä sivu näy hakukoneissa.
  Järjestöjen, toimittajien ja aktiivien pitää päästä sivulle suoraan.
- **Automaatio:** sivun tietokantaan voi nyt kirjoittaa vain Claude-istunnosta (ArtifactData), ja haku pyörii
  läppärillä, joka käynnistyy välillä uudelleen (14.10.). Viikoittainen päivitys vaatisi joka kerta käyttäjän ja Clauden.

## Nykytila, josta lähdetään
- Putki: `hakkuuvahti ref|fetch|change|alerts|kohde|keskeytys|export` (Python, uv, `src/hakkuuvahti/`).
- Aineisto: Sentinel-1/2 Planetary Computerin STAC:sta (ilmainen, allekirjoitetut URLit), Metsäkeskus, Ryhti (Syke),
  MML (API-avain), datakeskusrekisteri. Salaisuudet: `HAKKUUVAHTI_SECRETS` / `.env`, ei repossa.
- Resurssit: `data/cache` 17 Gt (kuukausittainen satelliittivälimuisti 26 alueelle), `out/` 82 Mt, `data/state.sqlite` < 1 Mt.
  Analyysi ajetaan yksi alue kerrallaan muistin takia (läppärissä 15 Gt RAM, 8 ydintä). Ensihaku 30–70 min/alue.
- Sivu: `web/halytyslista.src.html` (yksi tiedosto, vanilla JS) + `web/build.py`. Tietokannan kokoelmat `halytykset`,
  `kohteet`, `kuvat` (data-URI-JPEG:t), `meta/kattavuus` ja käyttäjien `tilat`; palaute artifactin kommentteina.
- Etärepo: `git@github.com:mirokuru/hakkuuvahti.git` (yksityinen, haara `main`, 14.10.2026).

## Arkkitehtuuri (ehdotus)

```
 [ajopalvelin, VPS]                         [Vercel]
  systemd-ajastin ma 03:00                   Next.js-sivu (julkinen, staattisesti generoitu)
  hakkuuvahti päivitys (viim. kk) ──JSON+JPEG──▶ Vercel Blob (hälytykset, kohteet, kuvat)
  data/cache (paikallinen levy)              Neon Postgres: käyttäjien tilat, palaute, tilaajat
                                             Auth.js + Google-kirjautuminen (valinnainen)
                                             Sähköposti-ilmoitus uusista korkeista hälytyksistä
```

1. **Ajopalvelin** (esim. Hetzner CX32: 4 vCPU, 8 Gt, n. 7 €/kk + 40–80 Gt levy; tai CX42 16 Gt, jos muisti ei riitä).
   - Ajaa saman Python-putken; ei uudelleenkirjoitusta.
   - Uusi komento `hakkuuvahti paivitys`: kaikille alueille vain uusin kuukausi (S2 + S1 + Metsäkeskus + Ryhti),
     sitten change → alerts → kohde → keskeytys → export. **Toteutettu 14.10.** Haku ja muutosanalyysi ovat
     inkrementaalisia, samoin kohdenäkymän aikajana (tulos sama kuin täydessä ajossa). Muhos (suurin alue)
     31 min → 2,5 min: viranomaisaineistot ~1 min (WFS-haut), haku 4 s, analyysi ja hälytykset ~1 min, kohde 23 s.
   - Export kirjoittaa tiedostot Vercel Blobiin (tai julkaisee uuden Vercel-deployn), ei ArtifactDataan.
   - Lokit ja virheilmoitus sähköpostiin, jos ajo epäonnistuu.
   - Vaihtoehto: GitHub Actions ei sovi (6 h raja, ei pysyvää välimuistia 17 Gt).
2. **Verkkosivu (Vercel, Next.js)**:
   - Listanäkymä, kartta, kohdenäkymä, tilanteet ja viestipohjat siirretään nykyisestä sivusta komponenteiksi;
     logiikka (aikajana, kaaviot, viestipohjat) säilyy lähes sellaisenaan.
   - Julkinen lukunäkymä ilman kirjautumista. Sivut generoidaan staattisesti jokaisen ajon jälkeen → nopea ja halpa.
   - Kuvat tiedostoina (Blob/CDN) data-URI:en sijaan.
3. **Kirjautuminen (valinnainen, Google)**: tarvitaan vain
   - käsittelytilan merkintään (rooli: ylläpitäjä/muokkaaja, kuten nyt),
   - palautteeseen (vai riittääkö palautelomake ilman kirjautumista?),
   - sähköposti-ilmoitusten tilaamiseen.
4. **Tietokanta (Neon Postgres)**: `tilat`, `palaute`, `kayttajat` (rooli), `tilaukset`. Hälytykset pysyvät tiedostoina.
5. **Ilmoitukset**: viikkoajon jälkeen sähköposti tilaajille uusista korkean prioriteetin hälytyksistä ja tilanteista
   (esim. Resend). Myöhemmin aluekohtaiset tilaukset.

## Vaiheet
1. **Etärepo** (GitHub, yksityinen) ja Vercel-projekti. Salaisuudet Vercelin ja palvelimen ympäristömuuttujiin.
2. **`hakkuuvahti paivitys`** -komento ja inkrementaalinen haku läppärillä; testi 3 alueella (Muhos, Kajaani, Vaala).
3. **Palvelin**: asennus (uv, GDAL-riippuvuudet), välimuistin siirto tai uudelleenhaku, systemd-ajastin, lokit.
   Hankelistan ensihaku voidaan siirtää palvelimelle, jos se on vielä kesken.
4. **Sivu**: Next.js-pohja, datan luku Blobista, nykyisen sivun näkymät, staattinen generointi, tumma tila, mobiili.
   **Tehty 14.10.** (`site/`): https://hakkuuvahti.vercel.app (Vercel-projekti `hakkuuvahti`, root `site`, GitHubista).
   Aineisto Vercel Blobissa (`hakkuuvahti-sivu`, arn1, polku `sivu/`), julkaisu `hakkuuvahti paivitys --julkaise`
   tai `node site/scripts/julkaise.mjs`. Avaimet: `site/.env.local` (`vercel env pull`), `~/.config/hakkuuvahti/secrets.env`
   (`REVALIDATE_SECRET`, `SITE_URL`).
5. **Kirjautuminen ja tilat**: Auth.js + Google, roolit, tilojen siirto artifactin `tilat`-kokoelmasta.
   **Tehty 14.10.**: Better Auth (Auth.js:n jatkaja) + Google, Neon Postgres (`hakkuuvahti-db`, fra1, Vercel Marketplace).
   Taulut `site/scripts/kanta.mjs` (Better Auth + `tila`, `tila_historia`, `palaute`). Roolit `kayttaja` (palaute),
   `muokkaaja` (käsittelytilat), `yllapitaja` (lisäksi `/yllapito`: palaute ja roolit); rooli komentoriviltä
   `node site/scripts/rooli.mjs <email> <rooli>`. Tilat näkyvät kaikille ilman muokkaajan nimeä, palaute vain ylläpitäjille.
   Artifactin ainoa tila (Petäjävesi) siirretty. Google OAuth -asiakas käyttäjän Google Cloud -projektissa;
   avaimet `~/.config/hakkuuvahti/secrets.env` ja Vercelin ympäristömuuttujat. Funktiot fra1:ssä (`site/vercel.json`).
6. **Ilmoitukset** sähköpostilla.
7. **Julkaisu**: domain, tietosuojaseloste (Google-kirjautuminen, sähköpostit), käyttöehdot ja vastuuvapaus
   ("vihjeitä, ei todisteita"), aineistojen lisenssimaininnat (CC BY 4.0, Copernicus). Artifact-sivulle linkki uuteen osoitteeseen.

## Kustannusarvio
- Palvelin 7–15 €/kk, Vercel Hobby 0 € (kaupallinen käyttö vaatii Pro 20 $/kk; järjestökäyttö ei-kaupallista?),
  Neon ilmainen taso, Blob muutamia senttejä, domain ~15 €/v, sähköposti ilmaistasolla.

## Päätetty 14.10.2026
- **Ajo:** läppärillä toistaiseksi (ajastettu ajo WSL:ssä, tulokset Verceliin). VPS myöhemmin, jos läppäri ei riitä.
- **Näkyvyys:** julkinen linkillä, `noindex` (ei hakukoneisiin pilottivaiheessa).
- **Palaute:** vaatii Google-kirjautumisen.
- **Ensihaku:** läppäri ajaa hankelistan loppuun; sillä välin rakennetaan `paivitys`-komento ja sivu.

## Avoimet päätökset (käyttäjä)
1. ~~Palvelin~~ → läppäri toistaiseksi. Myöhemmin: Hetzner vai muu, kuka maksaa?
2. Domain ja nimi (hakkuuvahti.fi?).
3. ~~Näkyvyys~~ → julkinen linkillä, noindex.
4. ~~Palaute~~ → Google-kirjautuminen.
5. Kuka ylläpitää ja vastaa tietosuojasta (rekisterinpitäjä)?
6. ~~Ensihaku~~ → läppäri ajaa loppuun.

## Riskit
- Planetary Computerin saatavuus ja käyttöehdot jatkuvassa ajossa (vaihtoehto: Copernicus Data Space).
- Muistin riittävyys palvelimella; tarvittaessa alueiden pilkkominen tai suurempi kone.
- Julkinen sivu lisää vastuuta sanamuodoista: neutraalit tekstit ja "laillisuuden arvioi viranomainen" säilyvät.
