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
    r = sub.add_parser("ref", help="hae viranomaisaineistot alueelle")
    r.add_argument("area")
    c = sub.add_parser("change", help="pohjataso + muutostunnistus")
    c.add_argument("area")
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
    if args.cmd == "change":
        from . import change

        change.run(args.area)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
