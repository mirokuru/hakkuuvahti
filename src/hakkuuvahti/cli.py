"""Komentorivi: hakkuuvahti <komento> [alue]"""
from __future__ import annotations

import argparse
import logging
import sys
import warnings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="hakkuuvahti")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe", help="tarkista rajapinnat ja avaimet")
    f = sub.add_parser("fetch", help="hae S2- ja/tai S1-aikasarja välimuistiin")
    f.add_argument("area")
    f.add_argument("--sensor", choices=["s2", "s1", "all"], default="all")
    pr = sub.add_parser("projects", help="päivitä hankelista datakeskusrekisteristä -> config/watchlist.yaml")
    pr.add_argument("--force", action="store_true", help="lataa uudelleen, vaikka tämän päivän kopio on jo")
    tg = sub.add_parser("triage", help="esiseula: hankelistan hakujärjestys -> out/watchlist/jarjestys.csv")
    tg.add_argument("--min-forest", type=float, default=0.3, help="vähämetsäinen, jos metsää alle tämän osuuden")
    ko = sub.add_parser("kohde", help="kohdenäkymän aineisto (aikajana, kertymä, kuvat) -> out/<alue>/kohde.json")
    ko.add_argument("areas", nargs="+")
    ti = sub.add_parser("tilanteet", help="havaitut tilanteet (havaintojen yhdistelmät) alueelle")
    ti.add_argument("area")
    ke = sub.add_parser("keskeytys", help="muutos keskeytyskehotuksen jälkeen (config/keskeytykset.yaml), S2 ja S1")
    ke.add_argument("area")
    ke.add_argument("--until", help="vertailujakson loppu (oletus tänään); takautuvaan testaukseen")
    sub.add_parser("export", help="kaikkien alueiden hälytykset hälytyslistasivulle -> out/halytykset_export.json")
    lj = sub.add_parser("lajit", help="hae laji.fi-havainnot välimuistiin (sisältyy ref-hakuun) ja päivitä hälytykset")
    lj.add_argument("areas", nargs="*", help="oletus: kaikki alueet, joiden ensihaku on valmis")
    r = sub.add_parser("ref", help="hae viranomaisaineistot alueelle")
    r.add_argument("area")
    c = sub.add_parser("change", help="pohjataso + muutostunnistus")
    c.add_argument("area")
    c.add_argument("--no-s1", action="store_true", help="vain S2 (esim. kun S1-haku on kesken)")
    c.add_argument("--taysi", action="store_true",
                   help="laske koko aikasarja uudelleen, vaikka tallennettu tila olisi voimassa (data/tila/)")
    up = sub.add_parser("update", help="koko ketju: ref -> fetch -> change -> alerts")
    up.add_argument("areas", nargs="+")
    pv = sub.add_parser("paivitys", help="viikkoajo: uusimmat kuukaudet kaikille haetuille alueille + export")
    pv.add_argument("areas", nargs="*", help="oletus: kaikki alueet, joiden ensihaku on valmis")
    pv.add_argument("--no-fetch", action="store_true", help="vain analyysi välimuistin datalla")
    pv.add_argument("--list", action="store_true", help="näytä alueet, älä aja")
    pv.add_argument("--julkaise", action="store_true", help="lopuksi out/sivu verkkosivulle (Vercel Blob)")
    al = sub.add_parser("alerts", help="hälytystasot 1 (paperisignaali) ja 4 (YVA-kynnys)")
    al.add_argument("area")
    al.add_argument("--asof", help="takautuvasti: mitä olisi tiedetty tänä päivänä (ei tallenna tilaa)")
    al.add_argument("--backtest", nargs=2, metavar=("ALKU", "LOPPU"),
                    help="milloin kukin hälytys olisi syntynyt viikoittaisella ajolla")
    st = sub.add_parser("status", help="aseta hälytyksen tila")
    st.add_argument("id")
    st.add_argument("tila", choices=["uusi", "tarkistettu", "ilmoitettu", "vaara_halytys"])
    st.add_argument("--huomio")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("hakkuuvahti").setLevel(logging.DEBUG if args.verbose else logging.INFO)
    warnings.filterwarnings("ignore", category=UserWarning)

    if args.cmd == "probe":
        from . import probe

        return 0 if probe.run() else 1
    if args.cmd == "fetch":
        if args.sensor in ("s2", "all"):
            from . import fetch_s2

            fetch_s2.run(args.area)
        if args.sensor in ("s1", "all"):
            from . import fetch_s1

            fetch_s1.run(args.area)
        return 0
    if args.cmd == "projects":
        from . import projects

        projects.run(args.force)
        return 0
    if args.cmd == "ref":
        from . import fetch_ref

        fetch_ref.run(args.area)
        return 0
    if args.cmd == "lajit":
        from . import alerts, lajit, paivitys

        failed = []
        for a in args.areas or paivitys.areas():
            try:
                lajit.run(a)
                with paivitys._analysis_lock():
                    alerts.run(a)
            except Exception:  # noqa: BLE001 - yksi alue ei kaada koko ajoa
                logging.getLogger("hakkuuvahti").exception("%s epäonnistui", a)
                failed.append(a)
        if failed:
            print("epäonnistui:", " ".join(failed))
        return 1 if failed else 0
    if args.cmd == "tilanteet":
        import json as _json

        from . import tilanteet

        print(_json.dumps(tilanteet.detect(args.area), ensure_ascii=False, indent=1))
        return 0
    if args.cmd == "keskeytys":
        import json as _json

        from . import keskeytys

        print(_json.dumps(keskeytys.assess(args.area, until=args.until), ensure_ascii=False, indent=1))
        return 0
    if args.cmd == "kohde":
        from . import kohde

        for a in args.areas:
            kohde.run(a)
        return 0
    if args.cmd == "export":
        from . import export

        export.run()
        return 0
    if args.cmd == "triage":
        from . import triage

        df = triage.run(args.min_forest)
        print(df.to_string(index=False))
        return 0
    if args.cmd == "update":
        from . import alerts, change, fetch_ref, fetch_s1, fetch_s2

        for a in args.areas:
            logging.getLogger("hakkuuvahti").info("== %s", a)
            fetch_ref.run(a)
            fetch_s2.run(a)
            fetch_s1.run(a)
            change.run(a)
            alerts.run(a)
        return 0
    if args.cmd == "paivitys":
        from . import paivitys

        if args.list:
            print("\n".join(args.areas or paivitys.areas()))
            return 0
        s = paivitys.run(args.areas or None, fetch=not args.no_fetch, julkaise=args.julkaise)
        return 1 if s["epaonnistuneet"] or s.get("julkaistu") is False else 0
    if args.cmd == "alerts":
        from . import alerts

        if args.backtest:
            df = alerts.backtest(args.area, *args.backtest)
            cols = [c for c in df.columns if c not in ("tyyppi", "lahde")]
            print(df[cols].to_string(index=False) if len(df) else "ei hälytyksiä")
        else:
            alerts.run(args.area, args.asof)
        return 0
    if args.cmd == "status":
        from . import state

        state.set_status(args.id, args.tila, args.huomio)
        return 0
    if args.cmd == "change":
        from . import change

        change.run(args.area, use_s1=not args.no_s1, full=args.taysi)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
