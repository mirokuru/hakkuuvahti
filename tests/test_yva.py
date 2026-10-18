from hakkuuvahti import yva


def _rec(vaihe, paatokset=(), diaari=None, asiakirjat=(), last=None):
    h = {"id": "abc", "vaihe": vaihe, "yva_diaarinumero": diaari}
    if last:
        h["viimeisin_paatos"] = last
    return {"hanke": h, "paatokset": list(paatokset), "asiakirjat": list(asiakirjat),
            "kentat_viranomaislahde": {"vaihe": True}, "kentat_ihmisen_vahvistama": {"vaihe": True}}


MUHOS_LAUSUNTO = {"id": "p1", "pvm": "2025-11-28", "paattava_organisaatio": {"nimi": "Pohjois-Pohjanmaan ELY-keskus"},
                  "kuvaus": "Pohjois-Pohjanmaan ELY-keskus antoi 28.11.2025 yhteysviranomaisen lausunnon Tuike Finland Oy:n "
                            "Palvelinkeskus Muhos -hankkeen ympäristövaikutusten arviointiohjelmasta (POPELY/2472/2025)."}


def test_muhos_programme_statement_means_ongoing():
    y = yva.from_record(_rec("yva_vireilla", [MUHOS_LAUSUNTO], "POPELY/2472/2025",
                             [{"url": "https://www.ymparisto.fi/fi/yva/palvelinkeskus-muhos", "otsikko": "Palvelinkeskus, Muhos"}]))
    assert y["tila"] == "kaynnissa" and y["paatelma_pvm"] is None
    assert y["viimeisin"]["pvm"] == "2025-11-28" and y["viimeisin"]["viranomainen"] == "Pohjois-Pohjanmaan ELY-keskus"
    assert y["lahde_url"].startswith("https://www.ymparisto.fi/") and y["diaarinumero"] == "POPELY/2472/2025"


def test_reasoned_conclusion_ends_yva_even_when_phase_is_later():
    p = {"pvm": "2024-07-09", "kuvaus": "Uudenmaan ELY-keskus antoi 9.7.2024 YVA-lain mukaisen perustellun päätelmän "
                                       "Microsoft 3465 Finland Oy:n Kirkkonummen datakeskuksen arviointiselostuksesta."}
    y = yva.from_record(_rec("rakenteilla", [p], "UUDELY/8117/2023"))
    assert y["tila"] == "paattynyt" and y["paatelma_pvm"] == "2024-07-09"
    assert yva.is_done({"vaihe": "rakenteilla", "yva": y})


def test_register_phase_lagging_behind_decision_is_not_open():
    p = {"pvm": "2026-06-17", "kuvaus": "Lupa- ja valvontavirasto antoi YVA-lain 23 §:n mukaisen perustellun päätelmän."}
    pr = {"vaihe": "kaavoitus", "yva": yva.from_record(_rec("kaavoitus", [p]))}
    assert not yva.is_open(pr, {"esiselvitys", "kaavoitus", "yva_vireilla"})


def test_no_yva_needed_decision():
    p = {"pvm": "2026-03-01", "kuvaus": "Lupa- ja valvontavirasto päätti, ettei hankkeeseen sovelleta YVA-menettelyä."}
    assert yva.from_record(_rec("kaavoitus", [p]))["tila"] == "ei_tarvita"


def test_diary_number_without_conclusion_in_late_phase_is_unknown():
    y = yva.from_record(_rec("rakenteilla", [], "X/1/2024"))
    assert y["tila"] == "ei_tietoa" and "diaarinumero" in y["teksti"]
    assert yva.from_record(_rec("kaavoitus", []))["tila"] == "ei_tietoa"


def test_unrelated_decisions_are_ignored_and_last_decision_used():
    kaava = {"id": "k", "pvm": "2026-01-22", "kuvaus": "Kunnanvaltuusto päätti käynnistää osayleiskaavoituksen."}
    y = yva.from_record(_rec("kaavoitus", [kaava], last=MUHOS_LAUSUNTO))
    assert y["tila"] == "kaynnissa" and y["viimeisin"]["pvm"] == "2025-11-28"


def test_timing_is_neutral_and_ordered():
    done = {"tila": "paattynyt", "paatelma_pvm": "2024-07-09"}
    assert yva.timing(done, "2024-03-01")["suhde"] == "ennen_paatelmaa"
    assert yva.timing(done, "2024-09-01")["suhde"] == "paatelman_jalkeen"
    t = yva.timing({"tila": "kaynnissa"}, "2026-03-15")
    assert t["suhde"] == "paatelma_puuttuu" and "15.3.2026" in t["teksti"]
    assert yva.timing({"tila": "ei_tietoa"}, "2026-03-15") is None
    assert yva.timing(done, None) is None


def test_summary_prefers_known_status_and_counts_projects():
    s = yva.summary([{"tila": "ei_tietoa"}, {"tila": "ei_tarvita"}, {"tila": "ei_tietoa"}])
    assert s == {"yva_tila": "ei_tarvita", "yva_hankkeita": 1, "hankkeita": 3}
    assert yva.summary([{"tila": "paattynyt"}, {"tila": "kaynnissa"}])["yva_tila"] == "kaynnissa"
    assert yva.summary([{"tila": "ei_tietoa"}])["yva_tila"] == "ei_tietoa"
    assert yva.summary([]) == {"yva_tila": None, "yva_hankkeita": 0, "hankkeita": 0}
