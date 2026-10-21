"""Havaitut tilanteet (PLAN §13): havaintojen yhdistelmät, joista on syytä pyytää viranomaisen arvio.

Tilanne ei ole väite rikkomuksesta. Se kokoaa havainnot ja niiden lähteet niin, että käyttäjä voi
pyytää asiakirjoja tai viranomaisen arviota. Viestipohjat muodostetaan hälytyslistasivulla näistä
tiedoista; lähettäjä tarkistaa ja lähettää viestin itse.

Tilanteet:
  raivaus_ennen_yva        havaittu raivaus >= s_clearing_ha, kun YVA tai kaava on rekisterin mukaan kesken
  kynnys_yva_tuntematon    YVA-kynnys ylittyy, eikä rekisteristä käy ilmi, että YVA olisi päättynyt
  kynnys_useilla           useita maankäyttömuodon muutosta koskevia ilmoituksia, jotka kukin alittavat 200 ha
                           mutta yhtenäisenä alueena ylittävät sen
  tavallinen_puuttomaksi   tavallisena hakkuuna ilmoitettu hankkeen sijainti on jäänyt puuttomaksi (taso B)
  raivaus_ilman_lupaa      raivausta hankevyöhykkeellä, mutta Ryhdissä ei ole vyöhykkeelle rakentamislupia
  muutos_ennen_ilmoitusta  vahvistettu muutos alkoi ilmoitusalueella ennen kuin ilmoitus saapui
  lupa_ennen_yva           rakentamislupia metsämaalle, kun YVA tai kaava on kesken (ei lupia, jotka edeltävät
                           hanketta, ks. alerts.first_known)
  muutos_keskeytyksen_jalkeen  metsänpeitteen muutos viranomaisen keskeytyskehotuksen tai -määräyksen
                           jälkeen (keskeytys.py, config/keskeytykset.yaml)"""
from __future__ import annotations

import logging
from datetime import date

import numpy as np
import pandas as pd

from . import alerts, config, yva

log = logging.getLogger(__name__)


def _fmt_list(xs, n=6):
    xs = list(xs)
    return ", ".join(xs[:n]) + (f" ja {len(xs) - n} muuta" if len(xs) > n else "")


def _kesk_perusteet(o: dict) -> list[str]:
    f = alerts._fmt_d
    laji = {"keskeytyskehotus": "keskeytyskehotuksen", "keskeytysmääräys": "keskeytysmääräyksen"}.get(o.get("laji"), "keskeytyksen")
    out = [f"{o['viranomainen']} antoi {f(o['pvm'])} {laji}" + (f", määräaika {f(o['maaraaika'])}." if o.get("maaraaika") else ".")]
    s2, s1 = o["s2"], o["s1"]
    for r in s2["kuvat"]:
        if r["muutosta"]:
            out.append(f"Sentinel-2 {f(r['pvm'])} verrattuna {f(s2['vertailukuva'])}: kasvillisuuden selvää laskua noin "
                       f"{alerts._fmt_ha(r['vyohyke_ha'])} ha hankevyöhykkeellä (ympäröivässä metsässä samaan alaan "
                       f"suhteutettuna {alerts._fmt_ha(r['kontrolli_ha'])} ha).")
    if s1.get("muutosta"):
        out.append(f"Sentinel-1-tutka ({s1['ylilennot_jalkeen']} ylilentoa {f(o['pvm'])}–{f(s1['viimeisin'])}): "
                   f"takaisinsironnan laskua noin {alerts._fmt_ha(s1['vyohyke_ha'])} ha hankevyöhykkeen metsässä "
                   f"(ympäröivässä metsässä {alerts._fmt_ha(s1['kontrolli_ha'])} ha). Tutka näkee yleensä vain osan "
                   "raivatusta alasta.")
    last = max([r["pvm"] for r in s2["kuvat"] if r["muutosta"]] + ([s1["viimeisin"]] if s1.get("muutosta") else []))
    if o.get("maaraaika") and last <= o["maaraaika"]:
        out.append(f"Havainnot ovat ajalta ennen määräaikaa {f(o['maaraaika'])}; kehotuksen mukaan työt piti "
                   "keskeyttää välittömästi.")
    return out


def _yva_perusteet(pr: dict) -> list[str]:
    """Rekisterin YVA-merkinnät perusteiksi: diaarinumero ja viimeisin YVA:a koskeva päätös."""
    y = yva.of(pr)
    out = []
    if y.get("diaarinumero"):
        out.append(f"YVA-diaarinumero rekisterissä: {y['diaarinumero']}.")
    last = y.get("viimeisin")
    if last and last.get("kuvaus"):
        kuvaus = last["kuvaus"].rstrip(".")
        out.append(f"Viimeisin rekisteriin kirjattu YVA-merkintä ({alerts._fmt_d(last['pvm'])}): {kuvaus}."
                   if last.get("pvm") else f"Viimeisin rekisteriin kirjattu YVA-merkintä: {kuvaus}.")
    return out


def _yva_ilmaus(pr: dict) -> tuple[str, str]:
    """Otsikon ja kuvauksen ilmaus YVA:n tilasta. "Ennen YVA:n päättymistä" vain, kun menettely on rekisterin mukaan
    käynnissä; esiselvitys- tai kaavoitusvaiheen hankkeesta, jolla ei ole YVA-merkintöjä, ei tiedetä, onko YVA alkanut
    tai tarvitaanko sitä (Heikinlaakso 10/2026)."""
    if yva.of(pr).get("tila") == "kaynnissa" or pr.get("vaihe") == "yva_vireilla":
        return ("ennen YVA:n päättymistä",
                "vaikka hankkeen ympäristövaikutusten arviointi ei rekisterin mukaan ole päättynyt")
    return ("– YVA:n tila ei tiedossa",
            "eikä rekisteristä käy ilmi, onko hankkeen ympäristövaikutusten arviointi aloitettu tai päättynyt")


def detect(area_name: str, current: list[dict] | None = None, sarja: dict | None = None,
           keskeytykset: list[dict] | None = None) -> list[dict]:
    area = config.area(area_name)
    p = config.params()["alerts"]
    s = config.params().get("tilanteet", {})
    today = str(date.today())
    projects = alerts.projects_for(area)
    decl = alerts.declarations(area)
    perm = alerts.permits(area)
    zone = alerts.project_zone(area, decl, projects, p, today)
    current = current if current is not None else alerts.run(area_name, asof=today)
    open_phase = [pr for pr in projects if yva.is_open(pr, p["yva_open_phases"])]
    vaihe = open_phase[0]["vaihe_teksti"] if open_phase else None
    hanke = projects[0]["nimi"] if projects else area_name
    out = []

    def add(kind, otsikko, kuvaus, perusteet, vastaanottajat, pvm, liittyy=()):
        out.append({"id": f"{area_name}:{kind}", "tyyppi": kind, "otsikko": otsikko, "kuvaus": kuvaus,
                    "perusteet": perusteet, "vastaanottajat": vastaanottajat, "pvm": pvm,
                    "halytykset": [a["id"] for a in liittyy]})

    l4h = [a for a in current if a["taso"] == 4 and a["pinta_alan_lahde"] == "havaittu"]
    observed = max([(a["pinta_ala_vali_ha"] or [None])[0] or 0 for a in l4h] or [0])
    # Vain muutos, jota tavallinen hakkuuilmoitus ei selitä: varovainen alaraja ilmoitusalueilla (taso 4) tai
    # korkean prioriteetin satelliittivihjeet (tasot 2 ja B). Hankevyöhykkeen koko kertymä sisältäisi
    # tavallisia ilmoitettuja avohakkuita.
    sat = [a for a in current if a["taso"] in (2, 5) and a["prioriteetti"] == "korkea"]
    cleared = max(observed, sum(a["pinta_ala_ha"] or 0 for a in sat))
    # 1. Raivaus ennen YVA:n päättymistä
    if vaihe and cleared >= s.get("clearing_ha", 50):
        perusteet = [f"Datakeskusrekisterin mukaan hankkeen vaihe on {vaihe}."] + _yva_perusteet(open_phase[0])
        if l4h:
            a = max(l4h, key=lambda a: a["pinta_ala_ha"])
            lo, hi = a["pinta_ala_vali_ha"]
            perusteet.append(f"Ilmoitusalueilla havaittu metsänpeitteen muutos {alerts._fmt_ha(lo or hi)}–"
                             f"{alerts._fmt_ha(hi)} ha (Sentinel-2, tilanne {alerts._fmt_d(a['tapahtuma_pvm'])}).")
        for a in sat:
            perusteet.append(f"{a['otsikko'].split(' (')[0]} (alkoi {alerts._fmt_d(a['tapahtuma_pvm'])}).")
        ots, kuv = _yva_ilmaus(open_phase[0])
        add("raivaus_ennen_yva", f"Laajaa metsän raivausta {ots} ({hanke})",
            (f"Hankealueella näkyy laaja metsänpeitteen muutos, {kuv} (vaihe: {vaihe}). YVA-lain mukaan arviointi tehdään ennen hankkeen toteuttamista; sen, "
             "kuuluuko raivaus hankkeen toteuttamiseen, arvioi viranomainen."),
            perusteet, ["lvv", "rakennusvalvonta", "vinkki"], today, l4h + sat)

    # 1b. Kynnys ylittyy, eikä YVA:n päättymisestä ole tietoa (vaihe ei kesken, mutta ei myöskään "YVA päättynyt")
    exceeds = [a for a in current if a["taso"] == 4 and "ylittaa_200ha" in a["korotukset"]]
    done = any(yva.is_done(pr) for pr in projects)
    if exceeds and not vaihe and not done:
        perusteet = ([f"Datakeskusrekisterin mukaan hankkeen vaihe on {projects[0]['vaihe_teksti']}."]
                     + _yva_perusteet(projects[0]) if projects else ["Hanketta ei ole datakeskusrekisterissä."])
        perusteet += [a["otsikko"].split(" (")[0] + f" (tilanne {alerts._fmt_d(a['tapahtuma_pvm'])})." for a in exceeds]
        add("kynnys_yva_tuntematon", f"YVA-kynnys ylittyy, YVA-menettelyn tila ei ole tiedossa ({hanke})",
            ("Ilmoitettu tai havaittu maankäyttömuodon muutos ylittää YVA-lain 200 ha:n kynnyksen, mutta "
             "datakeskusrekisteristä ei käy ilmi, onko hankkeelle tehty ympäristövaikutusten arviointi. "
             "Menettelyn tilan voi tarkistaa yhteysviranomaiselta."),
            perusteet, ["lvv", "vinkki"], today, exceeds)

    # 2. Kynnyksen ylitys useilla ilmoituksilla
    win = decl[decl.saapui >= pd.Timestamp(today, tz="UTC") - pd.DateOffset(months=alerts.l4_window_months(projects, p))]
    luc = win[win.apply(lambda r: alerts._is_luc(r, p), axis=1)] if len(win) else win
    for grp in alerts.groups(luc, config.params()["cluster"]["buffer_m"]):
        union_ha = grp.union_all().area / 1e4
        if len(grp) >= 2 and union_ha > p["l4_threshold_ha"] and grp.ha.max() < p["l4_threshold_ha"]:
            rows = grp.sort_values("saapui")
            perusteet = [f"{len(grp)} maankäyttömuodon muutosta koskevaa metsänkäyttöilmoitusta "
                         f"{alerts._fmt_d(rows.saapui.min())}–{alerts._fmt_d(rows.saapui.max())}, suurin "
                         f"{alerts._fmt_ha(grp.ha.max())} ha.",
                         f"Ilmoitukset ovat alle {config.params()['cluster']['buffer_m']} m:n päässä toisistaan; "
                         f"yhteensä noin {alerts._fmt_ha(union_ha)} ha (päällekkäisyydet poistettu).",
                         "Ilmoitusnumerot: " + _fmt_list(rows.FORESTUSEDECLARATIONNUMBER, 12) + "."]
            rel = [a for a in current if a["taso"] == 4 and a["pinta_alan_lahde"] == "ilmoitettu"]
            add("kynnys_useilla", f"200 ha:n kynnys ylittyy usean pienemmän ilmoituksen yhteisalana ({hanke})",
                ("Yksikään ilmoitus ei yksin ylitä YVA-lain 200 ha:n kynnystä, mutta yhtenäisenä alueena ne ylittävät "
                 "sen. YVA-kynnys koskee yhtenäiseksi katsottavaa aluetta; yhtenäisyyden arvioi viranomainen."),
                perusteet, ["lvv", "metsakeskus", "vinkki"], str(rows.saapui.max().date()), rel)

    # 3. Tavallisena hakkuuna ilmoitettu hankealue jää puuttomaksi
    for a in current:
        if a["taso"] == 5 and a.get("selittava_ilmoitus") == "tavallinen":
            add("tavallinen_puuttomaksi", f"Tavallisena hakkuuna ilmoitettu alue on jäänyt puuttomaksi ({hanke})",
                ("Alueelle on tehty tavallinen metsänkäyttöilmoitus, mutta satelliittikuvissa alue ei ole vihertynyt "
                 "kuten avohakkuu tavallisesti, tai se on paljasta maata. Jos alue on otettu hankkeen käyttöön, kyse "
                 "on maankäyttömuodon muutoksesta."),
                [a["kuvaus"].split(" Hidas vihertyminen")[0]], ["metsakeskus", "lvv", "rakennusvalvonta"],
                a["tapahtuma_pvm"], [a])

    # 4. Raivaus ilman näkyvää lupaa
    hits = alerts._permit_hits(perm, zone, p) if zone is not None else perm.iloc[0:0]
    if cleared >= s.get("no_permit_ha", 20) and hits.empty:
        add("raivaus_ilman_lupaa", f"Raivausta hankevyöhykkeellä, Ryhdissä ei lupia ({hanke})",
            ("Hankevyöhykkeellä on vahvistettua metsänpeitteen muutosta, mutta Rakennetun ympäristön tietojärjestelmään "
             "(Ryhti) ei ole kirjattu vyöhykkeelle rakentamislupia. Lupa tai ilmoitus valmistelevista toimenpiteistä voi "
             "silti olla olemassa: kaikki kunnat eivät vielä kirjaa kaikkea Ryhtiin."),
            [f"Vahvistettua muutosta noin {alerts._fmt_ha(cleared)} ha.",
             "Ryhdin rakentamisluvat (luokka 02, uudet rakennukset ja laajennukset; maisemaa muuttavat toimenpiteet): ei yhtään vyöhykkeellä."],
            ["rakennusvalvonta", "lvv"], today, l4h + sat)

    # 5. Muutos ennen ilmoitusta
    tif = area.out_dir / "muutos.tif"
    if tif.exists() and len(decl):
        from rasterio import features

        from .change import read_band

        first, tr = read_band(tif, "ensimmainen_pvm")
        conf, _ = read_band(tif, "vahvistus_pvm")
        e = pd.Timestamp("1970-01-01", tz="UTC")
        px = config.params()["grid"]["resolution"] ** 2 / 1e4
        since = pd.Timestamp(str(p["l1_from"]), tz="UTC")
        cand = decl[(decl.saapui >= since)]
        if zone is not None:
            cand = cand[cand.intersects(zone)]
        early = []
        for r in cand.itertuples():
            m = features.rasterize([(r.geometry, 1)], out_shape=first.shape, transform=tr).astype(bool)
            # Aiempi ilmoitus (3 v) samalla kohdalla selittää muutoksen: esim. tavallinen avohakkuu, jonka
            # alueelle tehdään myöhemmin uusi ilmoitus (Pyhäjärvi: 2023 avohakkuu, 2026 uudet ilmoitukset)
            prev = decl[(decl.saapui < r.saapui) & (decl.saapui >= r.saapui - pd.DateOffset(years=3))
                        & decl.intersects(r.geometry)]
            if len(prev):
                m &= ~features.rasterize([(g, 1) for g in prev.geometry], out_shape=first.shape, transform=tr).astype(bool)
            arrival = (r.saapui - e).days
            with np.errstate(invalid="ignore"):
                hit = m & np.isfinite(conf) & (first < arrival - s.get("before_days", 0))
            ha = float(hit.sum() * px)
            if ha >= s.get("before_ha", 5) and ha >= 0.1 * r.ha:
                # Alkupäivä muutoksen valtaosasta (mediaani), ei yksittäisestä varhaisimmasta pikselistä (talvikohina)
                d0 = e + pd.Timedelta(days=float(np.nanmedian(first[hit])))
                early.append((r, ha, d0))
        if early:
            perusteet = [f"Ilmoitus {r.FORESTUSEDECLARATIONNUMBER} ({alerts._fmt_ha(r.ha)} ha) saapui "
                         f"{alerts._fmt_d(r.saapui)}; ilmoitusalueella noin {alerts._fmt_ha(ha)} ha muutosta, joka "
                         f"alkoi näkyä {alerts._fmt_d(d0)}." for r, ha, d0 in early]
            add("muutos_ennen_ilmoitusta", f"Muutos näkyi ennen metsänkäyttöilmoitusta ({hanke})",
                ("Satelliittiaikasarjassa muutos alkoi ilmoitusalueella ennen kuin ilmoitus saapui Metsäkeskukseen. "
                 "Ilmoitus on tehtävä vähintään 10 päivää ennen hakkuuta. Muutoksen alkupäivä on satelliittidatassa "
                 "epävarma (lumi, pilvet), ja muutos voi olla myös aiempaa, toista toimenpidettä."),
                perusteet, ["metsakeskus"], str(max(r.saapui for r, _, _ in early).date()))

    # 6. Rakentamislupa ennen YVA:n päättymistä. Vain jos alueen kaikki hankkeet ovat YVA:ta edeltävässä vaiheessa:
    # Mikkelin Visulahdessa luvat kuuluivat rakenteilla olevalle hankkeelle, mutta vaihe olisi tullut toisesta hankkeesta.
    all_open = bool(projects) and len(open_phase) == len(projects)
    for a in current:
        if (a.get("tyyppi") == "lupasignaali" and all_open and "metsamaalla" in a["korotukset"] and "hankevyohykkeella" in a["korotukset"]
                and not a.get("ennen_hanketta") and not a.get("toinen_kunta")):
            ots, kuv = _yva_ilmaus(open_phase[0])
            if ots.startswith("–"):
                ots = "hankevyöhykkeellä " + ots
            add("lupa_ennen_yva", f"Rakentamislupia metsämaalle {ots} ({open_phase[0]['nimi']})",
                (f"Hankevyöhykkeelle on kirjattu rakentamislupia kohtiin, jotka olivat ennen päätöstä metsää, {kuv} "
                 f"(vaihe: {vaihe}). Avoimesta luokituksesta ei näe, "
                 "liittyvätkö luvat hankkeeseen."),
                [f"Datakeskusrekisterin mukaan hankkeen vaihe on {vaihe}.", a["kuvaus"].split(" Avoimesta")[0]],
                ["rakennusvalvonta", "lvv"], a["tapahtuma_pvm"], [a])

    # 7. Muutos keskeytyskehotuksen tai -määräyksen jälkeen
    if keskeytykset is None:
        from . import keskeytys

        keskeytykset = keskeytys.assess(area_name, zone) if keskeytys.orders(area_name) else []
    for o in keskeytykset:
        if o["tila"] == "muutosta":
            add("muutos_keskeytyksen_jalkeen", f"Metsänpeitteen muutos keskeytyskehotuksen jälkeen ({hanke})",
                ("Satelliittikuvissa hankevyöhykkeen metsässä näkyy muutosta sen jälkeen, kun viranomainen kehotti tai "
                 "määräsi keskeyttämään työt. Kuvista ei näe, kuka muutoksen teki tai kuuluuko se keskeytyksen piiriin; "
                 "sen arvioi viranomainen."),
                _kesk_perusteet(o), ["lvv", "vinkki"], o["laskettu"])

    log.info("%s: %d tilannetta: %s", area_name, len(out), ", ".join(t["tyyppi"] for t in out) or "-")
    return out
