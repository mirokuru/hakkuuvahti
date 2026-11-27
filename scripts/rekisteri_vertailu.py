"""Datakeskusrekisterin kahden kopion vertailu nykyistä watchlistiä vasten. Ei kirjoita mitään.

Käyttö:
    .venv/bin/python -c "from hakkuuvahti import projects; projects.download()"   # tämän päivän kopio
    .venv/bin/python scripts/rekisteri_vertailu.py [VANHA.json UUSI.json]

Oletuksena verrataan data/hankkeet/:n kahta uusinta kopiota. Raportti kertoo
  - uudet, poistuneet ja vaihetta vaihtaneet hankkeet sekä kattaako nykyinen watchlist ne,
  - sijainnin, YVA-tilan ja muiden kenttien muutokset,
  - mitä `hakkuuvahti projects` muuttaisi watchlistissä (aluenimet, bboxit), ja
  - mahtuuko kasvaneen bboxin hankealue yhä nykyiseen alueeseen (reunavara).
Aluenimen muutos irrottaisi alueen datan (out/<alue>/, data/tila/<alue>.npz, .fetched-merkit),
ja bboxin muutos vaatii alueelle uuden ensihaun, joten watchlist kannattaa generoida vain harkiten.
"""
import json
import math
import sys
from pathlib import Path

import geopandas as gpd
import yaml
from shapely.geometry import box, shape

from hakkuuvahti import config, projects

W = projects.WATCH_PHASES
FIELDS = ["nimi", "toimija", "teho_mw", "pinta_ala_ha", "kaava_ala_ha", "kaavatunnus", "yva_diaarinumero"]


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def _same(a, b) -> bool:
    return (_missing(a) and _missing(b)) or a == b


def _geom(s, crs):
    return gpd.GeoSeries([shape(json.loads(s))], crs=4326).to_crs(crs).iloc[0] if isinstance(s, str) else None


def main(old_p: Path, new_p: Path) -> None:
    areas_cfg = yaml.safe_load((config.CONFIG_DIR / "areas.yaml").read_text())
    crs = areas_cfg["crs"]
    wl = yaml.safe_load(projects.WATCHLIST.read_text())["areas"]
    boxes = {n: box(*a["bbox"]) for n, a in wl.items()}
    for n, a in (areas_cfg.get("areas") or {}).items():
        if isinstance(a, dict) and "bbox" in a:
            boxes.setdefault(n, box(*a["bbox"]))
    watched = {i: n for n, a in wl.items() for i in a.get("rekisteri_ids", [])}

    og, ng = projects.load(old_p), projects.load(new_p)
    o, n = og.set_index("id"), ng.set_index("id")
    o_xy, n_xy = og.to_crs(crs).set_index("id"), ng.to_crs(crs).set_index("id")
    print(f"{old_p.name} -> {new_p.name}")
    print(f"Rekisteri päivitetty: {og.attrs['paivitetty']} -> {ng.attrs['paivitetty']}")
    print(f"Hankkeita: {len(o)} -> {len(n)}")

    def cover(pid) -> str:
        if _missing(n.loc[pid].lat):
            return "ei sijaintia"
        hits = [k for k, b in boxes.items() if b.contains(n_xy.loc[pid].geometry)]
        return ", ".join(hits) if hits else "EI KATETTU"

    def desc(pid, df=n) -> str:
        r = df.loc[pid]
        ha = "-" if _missing(r.pinta_ala_ha) else f"{r.pinta_ala_ha:g} ha"
        return f"{r.nimi} ({r.kunta}, {r.vaihe}, {'-' if _missing(r.sijainti_tyyppi) else r.sijainti_tyyppi}, {ha})"

    common = sorted(set(n.index) & set(o.index))
    added = sorted(set(n.index) - set(o.index), key=lambda i: n.loc[i].kunta)
    removed = sorted(set(o.index) - set(n.index))

    print(f"\n== UUDET HANKKEET ({len(added)}) ==")
    for i in added:
        where = cover(i) if n.loc[i].vaihe in W else "ei seurattava vaihe"
        print(f"  {desc(i)} -> {where}")

    print(f"\n== POISTUNEET ({len(removed)}) ==")
    for i in removed:
        print(f"  {desc(i, o)}  watchlist: {watched.get(i, '-')}")

    print("\n== VAIHEMUUTOKSET ==")
    for i in common:
        a, b = o.loc[i].vaihe, n.loc[i].vaihe
        if a == b:
            continue
        note = ""
        if b in W and i not in watched:
            note = f"  << tuli seurattavaksi: {cover(i)}"
        elif b not in W and i in watched:
            note = f"  << poistuisi seurannasta ({watched[i]})"
        print(f"  {n.loc[i].nimi} ({n.loc[i].kunta}): {a} -> {b}{note}")

    print("\n== SIJAINTIMUUTOKSET (seurattavat) ==")
    for i in common:
        if n.loc[i].vaihe not in W:
            continue
        a, b = o.loc[i], n.loc[i]
        msgs = []
        if _missing(a.lat) != _missing(b.lat):
            msgs.append("piste lisätty" if _missing(a.lat) else "piste poistettu")
        elif not _missing(b.lat):
            d = o_xy.loc[i].geometry.distance(n_xy.loc[i].geometry)
            if d > 200:
                msgs.append(f"piste siirtyi {d:.0f} m")
        ga, gb = _geom(a.alue_geom, crs), _geom(b.alue_geom, crs)
        if (ga is None) != (gb is None):
            msgs.append("hankealue lisätty" if ga is None else "hankealue poistettu")
        elif ga is not None and ga.symmetric_difference(gb).area > 0.01 * max(ga.area, 1.0):
            msgs.append("hankealue muuttui")
        if not _same(a.sijainti_tyyppi, b.sijainti_tyyppi):
            msgs.append(f"tyyppi {a.sijainti_tyyppi} -> {b.sijainti_tyyppi}")
        if msgs:
            print(f"  {b.nimi} ({b.kunta}): {', '.join(msgs)}; alue {cover(i)}")

    print("\n== YVA-TILAN MUUTOKSET ==")
    for i in common:
        A, B = json.loads(o.loc[i].yva), json.loads(n.loc[i].yva)
        keys = sorted(k for k in set(A) | set(B) if A.get(k) != B.get(k) and k != "vaihe_vahvistettu")
        if keys:
            print(f"  {n.loc[i].nimi} ({n.loc[i].kunta}, {n.loc[i].vaihe}):")
            for k in keys:
                print(f"      {k}: {A.get(k)} -> {B.get(k)}")

    print("\n== MUUT KENTTÄMUUTOKSET (seurattavat) ==")
    for i in common:
        if n.loc[i].vaihe not in W:
            continue
        ch = [f"{c} {o.loc[i][c]} -> {n.loc[i][c]}" for c in FIELDS if not _same(o.loc[i][c], n.loc[i][c])]
        if ch:
            print(f"  {n.loc[i].nimi} ({n.loc[i].kunta}): {'; '.join(ch)}")

    unc = [i for i in n.index if n.loc[i].vaihe in W and cover(i) == "EI KATETTU"]
    print(f"\n== SEURATTAVAT, JOITA WATCHLIST EI KATA ({len(unc)}) ==")
    for i in unc:
        print(f"  {desc(i)}")
    if unc:
        aois = projects.build_aois(ng[ng.id.isin(unc)], crs)
        km2 = aois.km2.sum()
        print(f"  -> uusiksi alueiksi {len(aois)} kpl, {km2:.0f} km², "
              f"välimuistiarvio {projects.storage_estimate_gb(km2):.0f} GB:")
        for _, r in aois.iterrows():
            clash = " (NIMI VARATTU)" if r["name"] in boxes else ""
            print(f"     {r['name']}{clash}: {r['km2']:.1f} km², {'; '.join(r['hankkeet'])}")
    nol = [i for i in n.index if n.loc[i].vaihe in W and _missing(n.loc[i].lat)]
    print(f"\nSeurattavassa vaiheessa ilman sijaintia: {len(nol)}")
    for i in nol:
        print(f"  {desc(i)}")

    # Mitä `hakkuuvahti projects` tekisi watchlistille
    print("\n== WATCHLISTIN UUDELLEENGENEROINTI ==")
    regen = projects.build_aois(ng, crs)
    new = {r["name"]: ([int(v) for v in r["bbox"]], sorted(r["ids"])) for _, r in regen.iterrows()}
    print(f"  alueita {len(wl)} -> {len(new)}")
    same = True
    for name, a in wl.items():
        if name not in new:
            print(f"  NIMI POISTUISI: {name}")
            same = False
            continue
        bb, ids = new[name]
        if ids != sorted(a["rekisteri_ids"]):
            print(f"  HANKKEET MUUTTUISIVAT: {name}")
            same = False
        if bb != a["bbox"]:
            same = False
            old_box = box(*a["bbox"])
            grow = max(abs(x - y) for x, y in zip(bb, a["bbox"]))
            print(f"  bbox muuttuisi: {name} (enintään {grow} m reunaa kohti)")
            # Mahtuuko hankealue yhä nykyiseen bboxiin? Ilman rajausta: kokoinen neliö pisteen ympärillä.
            for i in a["rekisteri_ids"]:
                r = n.loc[i]
                fp = _geom(r.alue_geom, crs)
                how = "hankealue"
                if fp is None and not _missing(r.lat):
                    ha = max(projects._num(r.pinta_ala_ha), projects._num(r.kaava_ala_ha))
                    h = math.sqrt(ha * 1e4) / 2
                    p = n_xy.loc[i].geometry
                    fp, how = box(p.x - h, p.y - h, p.x + h, p.y + h), f"{ha:g} ha:n neliö pisteen ympärillä"
                if fp is None:
                    print(f"      {r.nimi}: ei sijaintia")
                elif old_box.contains(fp):
                    print(f"      {r.nimi}: {how} mahtuu, reunavara {old_box.exterior.distance(fp):.0f} m")
                else:
                    print(f"      {r.nimi}: {how} ULKONEE {fp.difference(old_box).area / 1e4:.2f} ha")
    for name in new:
        if name not in wl:
            print(f"  uusi aluenimi: {name}")
            same = False
    if same:
        print("  ei muutoksia")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        old_p, new_p = Path(sys.argv[1]), Path(sys.argv[2])
    elif len(sys.argv) == 1:
        files = sorted(projects.DIR.glob("datakeskusrekisteri_*.json"))
        if len(files) < 2:
            sys.exit("data/hankkeet/:ssa pitää olla vähintään kaksi rekisterikopiota")
        old_p, new_p = files[-2], files[-1]
    else:
        sys.exit(__doc__)
    main(old_p, new_p)
