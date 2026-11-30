#!/usr/bin/env python3
"""Build Edmonton comparable-property data for home-value.html (site/data/edm/).

Sources: City of Edmonton open data, joined on account_number:
  Property Assessment Data (Current Calendar Year), q7d6-ambg: assessed value, tax class
  Property Information (Current Calendar Year), dkk9-cj3x: address, gross area, year built, lot, garage, location
Alberta assessments estimate market value as of July 1 of the previous year (2026 roll: 2025-07-01).

Edmonton does not publish rooms, basement, air conditioning, fireplace, pool or a dwelling type, so:
  * comparables are matched and adjusted on size, age, lot, garage and distance only;
  * the type is read from the legal description: "Lot:" = house (detached and semi-detached together),
    condo "Unit:" with a suite number = apartment, without one = townhouse;
  * wards stand in for Winnipeg's market regions when pulling neighbourhood rates toward a larger area.
Output has the same format as build_winnipeg.py, so the page reads both cities the same way.

Usage:
  python3 build_edmonton.py RAW_DIR OUT_DIR
RAW_DIR must contain edm/assess.csv, edm/info.csv and crea_typed.json (written by build_canada.py).
"""
import csv
import json
import math
import os
import re
import sys

from build_winnipeg import ADDR_KEY, DLAT, DLON, FEATURES, Moments, norm_address, num, write_city

LAT0, LON0 = 53.30, -113.80
SQFT_PER_M2 = 10.7639
VALUATION = "2025-07"  # July 1, 2025 valuation date of the 2026 assessment roll
TYPE_INDEX = {"D": "d", "T": "t", "A": "a"}
TYPE_FEATURES = {
    "D": ["sqft", "built", "garage", "lot"],
    "T": ["sqft", "built", "garage"],
    "A": ["sqft", "built"],
}
MAX_HOUSE_M2 = 650  # larger "Lot:" records are rental apartment buildings, not single homes


def home_type(r):
    legal = r["legal_description"]
    if "Unit:" in legal:
        return "A" if r["suite"] else "T"
    return "D" if "Lot:" in legal else None


def main(raw, out):
    typed = json.load(open(os.path.join(raw, "crea_typed.json")))
    w = typed["typed"]["EDMONTON"]
    end = typed["end"]
    factors = {t: round(w[i][end] / w[i][VALUATION], 4) for t, i in TYPE_INDEX.items()}
    ey, em = map(int, end.split("-"))
    months = [f"{ey - 10 + (em - 1 + i) // 12}-{(em - 1 + i) % 12 + 1:02d}" for i in range(121)]
    hpi = {"start": months[0], "end": end, **{k: [w[k].get(mo) for mo in months] for k in ("d", "t", "a")}}

    values = {}
    with open(os.path.join(raw, "edm", "assess.csv"), newline="") as f:
        for r in csv.DictReader(f):
            if r["tax_class"] == "Residential":
                values[r["account_number"]] = num(r["assessed_value"])

    tiles, addr, nbhds, nb_idx, regions, rg_idx, nb_region = {}, {}, [], {}, [], {}, {}
    moments = {t: {} for t in TYPE_FEATURES}
    kept = 0
    with open(os.path.join(raw, "edm", "info.csv"), newline="") as f:
        for r in csv.DictReader(f):
            val, t = values.get(r["account_number"]), home_type(r)
            lat, lon = num(r["latitude"]), num(r["longitude"])
            m2 = num(r["total_gross_area"])
            if not t or not val or not lat or not lon or not m2 or not r["house_number"]:
                continue
            area = m2 * SQFT_PER_M2
            if val < 30000 or area < 250 or (t == "D" and m2 > MAX_HOUSE_M2):
                continue  # parking stalls, storage units and whole apartment buildings
            nb = r["neighbourhood"].title()
            if nb not in nb_idx:
                nb_idx[nb] = len(nbhds)
                nbhds.append(nb)
            rg = (r["ward"] or "Unknown").strip()
            if rg not in rg_idx:
                rg_idx[rg] = len(regions)
                regions.append(rg)
            nb_region.setdefault(nb_idx[nb], {}).setdefault(rg_idx[rg], 0)
            nb_region[nb_idx[nb]][rg_idx[rg]] += 1
            gar = 1 if r["garage"] == "true" else 0
            lot_m2, yb = num(r["lot_size"]), num(r["year_built"])
            lot = lot_m2 * SQFT_PER_M2 if lot_m2 and t == "D" else 0
            full = f"{r['house_number']} {r['street_name']}"
            # Same record layout as Winnipeg; rooms, basement and the AC/fireplace/pool flags aren't published (0)
            rec = [full.title(), nb_idx[nb], t, 0, int(area), 0, int(yb) if yb else 0, 0, gar,
                   int(lot), int(round(val / 100)), round(lat, 5), round(lon, 5), 0]
            key = f"{int((lat - LAT0) // DLAT)}_{int((lon - LON0) // DLON)}"
            tiles.setdefault(key, []).append(rec)
            a = norm_address(full)
            m = re.match(ADDR_KEY, a)
            if m:
                addr.setdefault(m.group(1), {}).setdefault(a, [round(lat, 5), round(lon, 5)])
            kept += 1

            h = {"sqft": area, "built": yb or 0, "garage": gar, "lot": lot}
            feats = TYPE_FEATURES[t]
            if not h["built"] or ("lot" in feats and h["lot"] <= 0):
                continue
            mm = moments[t].setdefault(nb_idx[nb], Moments(len(feats)))
            mm.add([FEATURES[k](h) for k in feats], math.log(val))

    write_city(os.path.join(out, "edm"), (LAT0, LON0), TYPE_FEATURES, tiles, addr, moments, nb_region, nbhds, regions,
               factors, VALUATION + "-01", hpi, TYPE_INDEX, kept, region_word="ward")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
