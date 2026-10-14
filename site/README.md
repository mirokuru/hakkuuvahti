# Hakkuuvahdin verkkosivu (Next.js)

Julkinen lukunäkymä Hakkuuvahdin hälytyksiin (docs/migraatio.md, vaihe 4). Korvaa claude.ai-artifactina toimineen
hälytyslistasivun (`web/halytyslista.src.html`).

- `/` hälytyslista, Suomen kartta, kattavuus ja tilanteet
- `/kohde/<alue>` kohdenäkymä: aikajana, kertymä, kuvat, keskeytykset, tilanteet ja viestipohjat
- `noindex` ja `robots.txt`: pilottivaiheessa ei hakukoneisiin

## Aineisto

`hakkuuvahti export` kirjoittaa sivun aineiston hakemistoon `out/sivu/` (`halytykset.json`, `kohteet.json`,
`kohteet/<alue>.json`, `kattavuus.json`, `kuvat/`). Sivu lukee sen

- kehityksessä levyltä (`../out/sivu`, tai `DATA_DIR`), kuvat reitin `/data/...` kautta
- tuotannossa osoitteesta `DATA_URL` (Vercel Blob, sama hakemistorakenne).

Data on välimuistissa (`'use cache'`, tagi `data`). Aineiston julkaisun jälkeen:
`curl -X POST -H "Authorization: Bearer $REVALIDATE_SECRET" https://<osoite>/api/revalidate`.

## Kehitys

```
cd site && npm install && npm run dev
```
