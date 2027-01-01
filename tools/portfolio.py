#!/usr/bin/env python3
"""Maakt portfolio.json voor de startpagina uit het PRIVATE data.json van het Vermogen-dashboard.

Gebruik: python3 tools/portfolio.py /pad/naar/prive/data.json [portfolio.json]

portfolio.json is publiek: het bevat geen bedragen of aantallen van posities of rekeningen, enkel
gemiddelde aankoopprijzen per stuk, percentages, een leeftijdsprognose en (op vraag van Michaël, dec 2026)
het doelbedrag: €1 miljoen in koopkracht van vandaag en het overeenkomstige nominale bedrag.
"""
import json, sys, datetime, math

GEBOORTE = datetime.date(1988, 5, 29)
DOEL = 1_000_000            # in koopkracht van vandaag (inflatie meegerekend)
INFLATIE = 0.03             # per jaar (voorzichtig, BE-inflatie eind 2026 ±5%): het doel groeit nominaal mee
INLEG_PER_MAAND = 10_000    # naar de wereld-ETF ...
INLEG_LAATSTE_MAAND = (2028, 7)  # ... t.e.m. juli 2028 (20 maanden vanaf dec 2026)
INLEG_IS_NIEUW_GELD = False # False: komt uit bestaande cash (verschuift enkel, verhoogt vermogen niet)
CASH_RENTE = 0.02           # per jaar
# Nieuwe maandelijkse inleg (nieuw geld, bovenop het beleggen van bestaande cash).
# Komt uit data.json -> "plan" (privé repo), dat bijgewerkt wordt samen met de planning:
#   {"plan": {"inlegMijn": 770.94, "inlegGezin": 1500, "start": "2027-02"}}
# Ontbreekt dat veld, dan rekent het script zonder nieuwe inleg.
SCENARIO = {"voorzichtig": 0.04, "realistisch": 0.06}  # rendement beleggingen per jaar (nominaal)

DOELEN = {"bitcoin": 50, "zilver": 60}  # verkoopdoel in % boven gemiddelde aankoopprijs
NAAM = {"SPYI.DE": "Wereld-ETF", "0GGH.L": "Obligaties", "XS2940466316.SG": "Bitcoin", "IB1T.PA": "Bitcoin", "IMIE.PA": "Wereld-ETF", "PHAG.AS": "Zilver"}


def laad_plan(data, src):
    """Maandelijkse inleg: bij voorkeur rechtstreeks uit planning.json (naast data.json, privé repo),
    zodat elke wijziging in de planning meteen meetelt. Anders data.json -> "plan"."""
    import os
    plan = dict(data.get("plan") or {})
    try:
        pj = json.load(open(os.path.join(os.path.dirname(os.path.abspath(src)), "planning.json")))
        posten = {x["post"]: float(x["maand"]) for x in pj.get("posten", [])}
        if "Wereld-ETF Michaël" in posten: plan["inlegMijn"] = posten["Wereld-ETF Michaël"]
        if "Gezin-ETF" in posten: plan["inlegGezin"] = posten["Gezin-ETF"]
    except Exception:
        pass
    return plan


def prognose(belegd, cash, r, vandaag, plan=None, inflatie=None):
    inflatie = INFLATIE if inflatie is None else inflatie
    plan = plan or {}
    nieuw = float(plan.get("inlegMijn") or 0) + float(plan.get("inlegGezin") or 0)
    sy, sm = (int(x) for x in str(plan.get("start", "2027-02")).split("-")[:2])
    y, m = vandaag.year, vandaag.month
    for i in range(12 * 60):
        doel_nu = DOEL * (1 + inflatie) ** (i / 12)   # nominaal bedrag dat dan €1 miljoen van vandaag waard is
        if belegd + cash >= doel_nu:
            leeftijd = (datetime.date(y, m, 15) - GEBOORTE).days / 365.2425
            return round(leeftijd, 2), f"{y:04d}-{m:02d}", round(doel_nu, -4)
        if (y, m) <= INLEG_LAATSTE_MAAND:
            bedrag = INLEG_PER_MAAND if INLEG_IS_NIEUW_GELD else min(INLEG_PER_MAAND, cash)
            if not INLEG_IS_NIEUW_GELD:
                cash -= bedrag
            belegd += bedrag
        if nieuw and (y, m) >= (sy, sm):
            belegd += nieuw                     # maandelijkse stortingen (Michaël + gezin)
        belegd *= (1 + r) ** (1 / 12)
        cash *= (1 + CASH_RENTE) ** (1 / 12)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return None, None, None


def main():
    data = json.load(open(sys.argv[1]))
    uit = sys.argv[2] if len(sys.argv) > 2 else "portfolio.json"
    pos = [p for p in data["positions"] if (p.get("shares") or 0) > 0]

    per_ticker = {}
    for p in pos:
        t = per_ticker.setdefault(p["ticker"], {"shares": 0.0, "cost": 0.0, "mv": 0.0, "klasse": p.get("assetClass")})
        t["shares"] += p["shares"]
        t["cost"] += p.get("totalCost") or p["shares"] * p["avgCost"]
        t["mv"] += p.get("marketValue") or p["shares"] * p.get("price", 0)

    belegd = sum(t["mv"] for t in per_ticker.values())
    cash = sum(v for pot in data["accounts"].values() for v in pot.values() if isinstance(v, (int, float)))

    assets = {}
    for ticker, t in per_ticker.items():
        naam = NAAM.get(ticker)
        if not naam:
            continue
        a = {"avg": round(t["cost"] / t["shares"], 6)}
        doel = DOELEN.get(t["klasse"])
        if doel:
            a["doel"] = doel
        if naam == "Obligaties" and belegd > 0:
            a["gewicht"] = round(t["mv"] / belegd * 100, 1)
        assets[naam] = a

    vandaag = datetime.date.today()
    prog = {"doel": DOEL, "inflatie": INFLATIE, "scenario": {}}
    plan = laad_plan(data, sys.argv[1])
    for k, r in SCENARIO.items():
        leeftijd, maand, nominaal = prognose(belegd, cash, r, vandaag, plan)
        l0, maand0, _ = prognose(belegd, cash, r, vandaag, plan, inflatie=0.0)
        prog["scenario"][k] = {"rendement": r, "leeftijd": leeftijd, "maand": maand, "doel_nominaal": nominaal,
                               "maand_nominaal": maand0, "leeftijd_nominaal": l0}
    prog["rendementen"] = SCENARIO

    out = {"bijgewerkt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "assets": assets, "prognose": prog}
    json.dump(out, open(uit, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
