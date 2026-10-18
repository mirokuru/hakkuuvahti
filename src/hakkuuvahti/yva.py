"""YVA-menettelyn tila datakeskusrekisterin tietueesta.

Rekisterin `vaihe` kertoo hankkeen yleisen vaiheen (esim. "rakenteilla"), mutta ei sitä, onko YVA tehty.
Tila päätellään lisäksi rekisteriin kirjatuista päätöksistä:

  paattynyt   perusteltu päätelmä on kirjattu (päivä tiedossa), tai vaihe on "yva_paattynyt"
  ei_tarvita  viranomainen on päättänyt, ettei YVA-menettelyä sovelleta (yksittäistapausharkinta)
  kaynnissa   vaihe on "yva_vireilla", tai hanke on YVA:ta edeltävässä vaiheessa ja sille on YVA-merkintöjä
              (diaarinumero, ohjelma, lausunto)
  ei_tietoa   muuten. Myös silloin, kun hanke on luvitus- tai rakennusvaiheessa ja sillä on YVA-diaarinumero,
              mutta päätelmää ei ole kirjattu: menettely on voinut päättyä ilman, että rekisteri tietää sen.

Tulkinta tehdään päätösten kuvausteksteistä, joten se on automaattinen ja voi erehtyä. Tila näytetään aina
lähteen kanssa. Työkalu ei arvioi, oliko jokin toimenpide sallittu."""
from __future__ import annotations

import re

REKISTERI = "https://www.datakeskusrekisteri.fi/hankkeet/{id}"
EARLY = {"esiselvitys", "kaavoitus", "yva_vireilla"}
DONE = {"paattynyt", "ei_tarvita"}

_PAATELMA = re.compile(r"perustel\w*\s+päätelm", re.I)
_EI_TARVITA = re.compile(r"(ettei|ei)\b[^.]{0,60}\b(sovelle\w*|tarvit\w*|edellyt\w*)\b[^.]{0,60}"
                         r"(yva|arviointimenettel)|(yva|arviointimenettel)\w*[^.]{0,40}\bei\b[^.]{0,20}"
                         r"(sovelle\w*|tarvit\w*|edellyt\w*)", re.I)
_KAYNNISSA = re.compile(r"arviointiohjelm|yva-ohjelm|arviointiselostu|yva-selostu|yhteysviranomaisen lausun", re.I)
_YVA = re.compile(r"\byva|ympäristövaikutusten arvioin|arviointimenettel|arviointiohjelm|arviointiselostu", re.I)


def _d(v) -> str | None:
    return str(v)[:10] if v else None


def _org(p: dict) -> str | None:
    o = p.get("paattava_organisaatio")
    return o.get("nimi") if isinstance(o, dict) else None


def _decisions(x: dict) -> list[dict]:
    """Päätökset (uusin ensin). Koko rekisterin aineistossa ne ovat tietueen `paatokset`-listassa; varalla
    hankkeen `viimeisin_paatos`."""
    h = x.get("hanke") or {}
    ds = list(x.get("paatokset") or h.get("paatokset") or [])
    last = h.get("viimeisin_paatos")
    if isinstance(last, dict) and not any(d.get("id") and d.get("id") == last.get("id") for d in ds):
        ds.append(last)
    ds = [d for d in ds if isinstance(d, dict) and (d.get("kuvaus") or d.get("pvm"))]
    return sorted(ds, key=lambda d: _d(d.get("pvm")) or "", reverse=True)


def _source(x: dict, url: str) -> str:
    """YVA-sivu tai -asiakirja ymparisto.fi:ssä, jos rekisteri linkittää sellaiseen; muuten rekisterin hankesivu."""
    for a in x.get("asiakirjat") or []:
        u, t = a.get("url") or "", (a.get("otsikko") or "")
        if "ymparisto.fi" in u and (_YVA.search(t) or "yva" in u.lower() or "arviointi" in u.lower()):
            return u
    return url


def from_record(x: dict) -> dict:
    """YVA-tila yhdelle rekisterin tietueelle ({"hanke": {...}, "paatokset": [...], ...})."""
    h = x.get("hanke") or {}
    vaihe = h.get("vaihe")
    diaari = h.get("yva_diaarinumero")
    url = REKISTERI.format(id=h.get("id")) if h.get("id") else None
    ds = [d for d in _decisions(x) if _YVA.search(d.get("kuvaus") or "")]
    paat = [d for d in ds if _PAATELMA.search(d.get("kuvaus") or "")]
    ei = [d for d in ds if _EI_TARVITA.search(d.get("kuvaus") or "")]
    merkinta = bool(diaari) or any(_KAYNNISSA.search(d.get("kuvaus") or "") for d in ds)
    viranomais = (x.get("kentat_viranomaislahde") or {}).get("vaihe")
    vahvistettu = (x.get("kentat_ihmisen_vahvistama") or {}).get("vaihe")

    paatelma = None
    if paat:
        tila, paatelma = "paattynyt", _d(paat[0].get("pvm"))
        teksti = f"YVA päättynyt: perusteltu päätelmä {_fi(paatelma)}." if paatelma else "YVA päättynyt: perusteltu päätelmä annettu."
    elif ei:
        tila = "ei_tarvita"
        p = _d(ei[0].get("pvm"))
        teksti = "Viranomainen on päättänyt, ettei hankkeeseen sovelleta YVA-menettelyä" + (f" ({_fi(p)})." if p else ".")
    elif vaihe == "yva_paattynyt":
        tila, teksti = "paattynyt", "YVA päättynyt rekisterin vaiheen mukaan. Perustellun päätelmän päivää ei ole kirjattu."
    elif vaihe == "yva_vireilla" or (vaihe in EARLY and merkinta):
        tila, teksti = "kaynnissa", "YVA-menettely on rekisterin mukaan kesken. Perusteltua päätelmää ei ole kirjattu."
    else:
        tila = "ei_tietoa"
        teksti = ("Hankkeella on YVA-diaarinumero, mutta menettelyn päättymistä ei ole kirjattu rekisteriin."
                  if merkinta else "YVA-menettelyn tila ei käy ilmi rekisteristä.")

    last = ds[0] if ds else None
    return {
        "tila": tila, "teksti": teksti, "paatelma_pvm": paatelma, "diaarinumero": diaari,
        "viimeisin": ({"pvm": _d(last.get("pvm")), "kuvaus": last.get("kuvaus"), "viranomainen": _org(last)}
                      if last else None),
        "lahde_url": _source(x, url) if url else None, "rekisteri_url": url,
        "vaihe_viranomaislahteesta": bool(viranomais), "vaihe_vahvistettu": bool(vahvistettu),
    }


def of(project: dict | None) -> dict:
    return (project or {}).get("yva") or {}


def is_open(project: dict, open_phases) -> bool:
    """YVA tai kaava kesken: vaihe on avoin, eikä rekisterissä ole perusteltua päätelmää tai päätöstä, ettei
    YVA:ta tarvita (rekisterin vaihe voi olla jäljessä päätöksistä)."""
    return project.get("vaihe") in open_phases and of(project).get("tila") not in DONE


def is_done(project: dict) -> bool:
    return project.get("vaihe") == "yva_paattynyt" or of(project).get("tila") in DONE


SUMMARY_ORDER = ("kaynnissa", "paattynyt", "ei_tarvita")


def summary(yvat: list[dict]) -> dict:
    """Alueen listariville yksi YVA-tila: tärkein tiedossa oleva (kesken > päättynyt > ei sovelleta), ja
    kuinka monta alueen hankkeista se koskee. Ilman tätä usean hankkeen alueella näkyisi vain ensimmäinen."""
    tilat = [y.get("tila") for y in yvat]
    tila = next((t for t in SUMMARY_ORDER if t in tilat), "ei_tietoa" if tilat else None)
    return {"yva_tila": tila, "yva_hankkeita": tilat.count(tila) if tila else 0, "hankkeita": len(tilat)}


def timing(y: dict, first_change: str | None) -> dict | None:
    """Neutraali ajoitusrivi: milloin ensimmäinen merkittävä muutos havaittiin suhteessa perusteltuun päätelmään.
    Ei arvioi, kuuluiko muutos hankkeen toteuttamiseen."""
    if not first_change or y.get("tila") not in ("paattynyt", "kaynnissa"):
        return None
    alku = f"Ensimmäinen merkittävä metsänpeitteen muutos hankevyöhykkeellä havaittiin {_fi(first_change)}"
    p = y.get("paatelma_pvm")
    if y["tila"] == "kaynnissa":
        return {"suhde": "paatelma_puuttuu", "teksti": f"{alku}. Perusteltua päätelmää ei ole rekisterissä."}
    if not p:
        return None
    suhde = "ennen_paatelmaa" if first_change < p else "paatelman_jalkeen"
    return {"suhde": suhde, "teksti": f"{alku}, ja perusteltu päätelmä on annettu {_fi(p)}."}


def _fi(d: str | None) -> str:
    if not d:
        return ""
    y, m, dd = d[:10].split("-")
    return f"{int(dd)}.{int(m)}.{y}"
