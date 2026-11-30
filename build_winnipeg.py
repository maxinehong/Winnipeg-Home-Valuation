#!/usr/bin/env python3
"""Build Winnipeg comparable-property data for home-value.html (site/data/wpg/).

Source: City of Winnipeg Assessment Parcels open data (data.winnipeg.ca, d4mq-wa44),
residential types only. Values are 2025 assessments (reference date 2025-04-01),
time-adjusted in the page with CREA MLS(R) HPI for Winnipeg by property type.

Also measures what each feature is worth in every neighbourhood ("area rates"):
a hedonic regression of log(assessed value) on the home's features, fitted per
property type for the whole city, then for each of the 10 assessment market
regions, then for each neighbourhood. Each smaller area's fit is pulled toward
the larger area's rates by a prior worth PRIOR_HOMES homes, so neighbourhoods with
many homes get their own rates and ones with few lean on their market region.

Usage:
  python3 build_winnipeg.py RAW_DIR OUT_DIR
RAW_DIR must contain wpg/res.csv and crea_typed.json (written by build_canada.py).

Outputs:
  OUT_DIR/wpg/meta.json      grid definition, time factors, neighbourhoods, area rates
  OUT_DIR/wpg/t_<i>_<j>.json records per ~2.2 km grid tile
  OUT_DIR/wpg/a_<L>.json     address -> [lat, lon] index, by first letter of street name
"""
import csv
import json
import math
import os
import re
import sys

LAT0, LON0, DLAT, DLON = 49.70, -97.40, 0.02, 0.03
TYPES = {"RESSD": "D", "RESSS": "S", "RESRH": "T", "CNRES": "T", "CNAPT": "A"}
TYPE_INDEX = {"D": "d", "S": "d", "T": "t", "A": "a"}  # which CREA HPI series moves each type
STYLE = {"ONE STOREY": 1, "TWO STOREY": 2, "BI-LEVEL": 3, "SPLIT LEVEL": 4, "ONE & 1/2 STOREY": 5,
         "ONE & 3/4 STOREY": 5, "TWO & 1/2 STOREY": 2, "THREE STOREY": 6, "4-LEVEL SPLIT": 4, "3-LEVEL SPLIT": 4}
STREET_TYPES = {
    "ST": "STREET", "AVE": "AVENUE", "AV": "AVENUE", "RD": "ROAD", "DR": "DRIVE", "CRES": "CRESCENT", "CR": "CRESCENT",
    "BLVD": "BOULEVARD", "PL": "PLACE", "CRT": "COURT", "CT": "COURT", "LN": "LANE", "TERR": "TERRACE", "TER": "TERRACE",
    "PKWY": "PARKWAY", "HWY": "HIGHWAY", "CIR": "CIRCLE", "GDNS": "GARDENS", "GATE": "GATE", "GR": "GROVE", "SQ": "SQUARE",
    "TRL": "TRAIL", "PT": "POINT", "HTS": "HEIGHTS", "BND": "BEND", "CV": "COVE", "LNDG": "LANDING", "RDG": "RIDGE",
    "N": "NORTH", "S": "SOUTH", "E": "EAST", "W": "WEST",
}

# Hedonic features (log-value effects). Order matters: the page reads rates by these names.
FEATURES = {
    "sqft": lambda r: r["sqft"] / 1000,
    "rooms": lambda r: r["rooms"],
    "built": lambda r: r["built"] / 10,
    "fin": lambda r: 1.0 if r["bsmt"] == 2 else 0.0,
    "none": lambda r: 1.0 if r["bsmt"] == 0 else 0.0,
    "garage": lambda r: float(r["garage"]),
    "lot": lambda r: math.log(max(r["lot"], 500)),
    "ac": lambda r: float(r["ac"]),
    "fp": lambda r: float(r["fp"]),
    "pool": lambda r: float(r["pool"]),
}
TYPE_FEATURES = {
    "D": ["sqft", "rooms", "built", "fin", "none", "garage", "lot", "ac", "fp", "pool"],
    "S": ["sqft", "rooms", "built", "fin", "none", "garage", "lot", "ac", "fp", "pool"],
    "T": ["sqft", "rooms", "built", "fin", "none", "garage", "ac", "fp"],
    "A": ["sqft", "rooms", "built", "fp"],  # air conditioning, garage and pool are not recorded for condo apartments
}
# Address index file: first letter of the street name, or its first two digits for numbered streets.
# The page (findAddress) uses the same rule.
ADDR_KEY = r"\d+[A-Z]?\s+(\d\d|\S)"
KEY_OK = r"[A-Z0-9]|\d\d"
PRIOR_HOMES = 60    # how many homes' worth of evidence the larger area's rates count for
MIN_REPORT = 15     # areas with fewer homes of a type inherit the larger area's rates unchanged


def norm_address(s):
    s = re.sub(r"[.,#]", " ", s.upper())
    s = re.sub(r"^\s*\d+\s*-\s*", "", s)  # drop leading unit "111-"
    words = [STREET_TYPES.get(w, w) for w in s.split()]
    return " ".join(words)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


class Moments:
    """Running sums for a least-squares fit; additive, so areas can be combined."""

    def __init__(self, k):
        self.n, self.sy, self.sx = 0, 0.0, [0.0] * k
        self.sxx = [[0.0] * k for _ in range(k)]
        self.sxy = [0.0] * k

    def add(self, x, y):
        self.n += 1
        self.sy += y
        for i, xi in enumerate(x):
            self.sx[i] += xi
            self.sxy[i] += xi * y
            row = self.sxx[i]
            for j in range(i, len(x)):
                row[j] += xi * x[j]

    def merge(self, o):
        self.n += o.n
        self.sy += o.sy
        k = len(self.sx)
        for i in range(k):
            self.sx[i] += o.sx[i]
            self.sxy[i] += o.sxy[i]
            for j in range(i, k):
                self.sxx[i][j] += o.sxx[i][j]

    def centered(self):
        k, n = len(self.sx), self.n
        mx = [v / n for v in self.sx]
        my = self.sy / n
        S = [[(self.sxx[min(i, j)][max(i, j)] - n * mx[i] * mx[j]) for j in range(k)] for i in range(k)]
        s = [self.sxy[i] - n * mx[i] * my for i in range(k)]
        return S, s


def fit(m, prior, var):
    """Slopes from centred normal equations, shrunk toward `prior` (None = city level, tiny ridge)."""
    k = len(m.sx)
    S, s = m.centered()
    for j in range(k):
        lam = PRIOR_HOMES * var[j] if prior else 1e-6 * max(S[j][j], 1e-9)
        S[j][j] += lam
        if prior:
            s[j] += lam * prior[j]
    b = solve(S, s)
    return b if b else (prior[:] if prior else [0.0] * k)


def write_city(out_dir, grid, type_features, tiles, addr, moments, nb_region, nbhds, regions, factors, assessed, hpi, hpi_type,
               kept, region_word="market region"):
    """Fit area rates (city, then region, then neighbourhood) and write tiles, address index and meta.json.
    Shared by every city's build script; `moments` is type -> neighbourhood index -> Moments."""
    home_region = {n: max(c, key=c.get) for n, c in nb_region.items()}
    rates = {}
    for t, feats in type_features.items():
        k = len(feats)
        city = Moments(k)
        by_region = {}
        for n, mm in moments[t].items():
            city.merge(mm)
            by_region.setdefault(home_region[n], Moments(k)).merge(mm)
        S, _ = city.centered()
        var = [S[j][j] / city.n for j in range(k)]
        assert all(v > 1e-9 for v in var), f"{t}: a feature has no variation: {dict(zip(feats, var))}"
        b_city = fit(city, None, var)
        out_t = {"feats": feats, "n": city.n, "city": [round(v, 5) for v in b_city], "region": {}, "nbhd": {}}
        b_region = {}
        for g, mm in by_region.items():
            b_region[g] = fit(mm, b_city, var) if mm.n >= MIN_REPORT else b_city
            out_t["region"][str(g)] = [[round(v, 5) for v in b_region[g]], mm.n]
        for n, mm in moments[t].items():
            prior = b_region.get(home_region[n], b_city)
            b = fit(mm, prior, var) if mm.n >= MIN_REPORT else prior
            out_t["nbhd"][str(n)] = [[round(v, 5) for v in b], mm.n]
        rates[t] = out_t
        print(f"{t}: {city.n} homes; city rates " + ", ".join(f"{f}={v:+.4f}" for f, v in zip(feats, b_city)))

    d = out_dir
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if re.fullmatch(r"(t_-?\d+_-?\d+|a_(?:[A-Z0-9]|\d\d)|meta)\.json", f):
            os.remove(os.path.join(d, f))
    for key, recs in tiles.items():
        with open(os.path.join(d, f"t_{key}.json"), "w") as f:
            json.dump(recs, f, separators=(",", ":"))
    for letter, idx in addr.items():
        if not re.fullmatch(KEY_OK, letter):
            continue
        with open(os.path.join(d, f"a_{letter}.json"), "w") as f:
            json.dump(idx, f, separators=(",", ":"))
    meta = {
        "lat0": grid[0], "lon0": grid[1], "dlat": DLAT, "dlon": DLON,
        "tiles": sorted(tiles), "letters": sorted(k for k in addr if re.fullmatch(KEY_OK, k)),
        "factors": factors, "assessed": assessed, "hpiEnd": hpi["end"], "nbhd": nbhds,
        "regions": regions, "nbRegion": [home_region.get(i, 0) for i in range(len(nbhds))],
        "rates": rates, "priorHomes": PRIOR_HOMES, "hpi": hpi, "hpiType": hpi_type,
        "fields": ["address", "nbhd", "type", "style", "sqft", "rooms", "built", "bsmt", "garage", "lot", "value100", "lat", "lon",
                   "flags(ac=1,fireplace=2,pool=4)"],
    }
    with open(os.path.join(d, "meta.json"), "w") as f:
        json.dump(meta, f, separators=(",", ":"))
    print(f"kept {kept} homes in {len(tiles)} tiles; {sum(len(v) for v in addr.values())} addresses; "
          f"{len(nbhds)} neighbourhoods in {len(regions)} {region_word}s; factors {factors}")


def main(raw, out):
    typed = json.load(open(os.path.join(raw, "crea_typed.json")))
    w = typed["typed"]["WINNIPEG"]
    end = typed["end"]
    factors = {t: round(w[TYPE_INDEX[t]][end] / w[TYPE_INDEX[t]]["2025-04"], 4) for t in TYPES.values()}
    # Last 10 years (121 months) of the Winnipeg HPI by type, for the page's value-over-time chart
    ey, em = map(int, end.split("-"))
    months = [f"{ey - 10 + (em - 1 + i) // 12}-{(em - 1 + i) % 12 + 1:02d}" for i in range(121)]
    hpi = {"start": months[0], "end": end, **{k: [w[k].get(mo) for mo in months] for k in ("d", "t", "a")}}

    tiles, addr, nbhds, nb_idx, regions, rg_idx = {}, {}, [], {}, [], {}
    nb_region = {}
    moments = {t: {} for t in TYPE_FEATURES}  # type -> nbhd index -> Moments
    kept = 0
    with open(os.path.join(raw, "wpg", "res.csv"), newline="") as f:
        for r in csv.DictReader(f):
            t = TYPES.get(r["property_use_code"][:5])
            lat, lon = num(r["centroid_lat"]), num(r["centroid_lon"])
            val, area = num(r["total_assessed_value"]), num(r["total_living_area"])
            if not t or not lat or not lon or not val or not area or val < 30000 or area < 250:
                continue
            nb = r["neighbourhood_area"].title()
            if nb not in nb_idx:
                nb_idx[nb] = len(nbhds)
                nbhds.append(nb)
            rg = re.sub(r"^\d+,\s*", "", r.get("market_region") or "").title() or "Unknown"
            if rg not in rg_idx:
                rg_idx[rg] = len(regions)
                regions.append(rg)
            nb_region.setdefault(nb_idx[nb], {}).setdefault(rg_idx[rg], 0)
            nb_region[nb_idx[nb]][rg_idx[rg]] += 1
            bsmt = 0 if r["basement"] != "Yes" else (2 if r["basement_finish"] == "Yes" else 1)
            gar = 1 if "Yes" in (r["attached_garage"], r["detached_garage"]) else 0
            ac = 1 if r.get("air_conditioning") == "Yes" else 0
            fp = 1 if r.get("fire_place") == "Yes" else 0
            pool = 1 if r.get("pool") == "Yes" else 0
            lot = num(r["assessed_land_area"])
            yb = num(r["year_built"])
            rooms = num(r["rooms"])
            rec = [
                r["full_address"].title(), nb_idx[nb], t, STYLE.get(r["building_type"], 0),
                int(area), int(rooms) if rooms else 0, int(yb) if yb else 0, bsmt, gar,
                int(lot) if lot and t != "A" else 0, int(round(val / 100)),
                round(lat, 5), round(lon, 5), ac + 2 * fp + 4 * pool,
            ]
            key = f"{int((lat - LAT0) // DLAT)}_{int((lon - LON0) // DLON)}"
            tiles.setdefault(key, []).append(rec)
            a = norm_address(r["full_address"])
            m = re.match(ADDR_KEY, a)
            if m:
                addr.setdefault(m.group(1), {}).setdefault(a, [round(lat, 5), round(lon, 5)])
            kept += 1

            # Training data for area rates
            h = {"sqft": area, "rooms": rooms or 0, "built": yb or 0, "bsmt": bsmt, "garage": gar,
                 "lot": lot or 0, "ac": ac, "fp": fp, "pool": pool}
            feats = TYPE_FEATURES[t]
            if not h["built"] or not h["rooms"] or ("lot" in feats and h["lot"] <= 0):
                continue
            mm = moments[t].setdefault(nb_idx[nb], Moments(len(feats)))
            mm.add([FEATURES[k](h) for k in feats], math.log(val))

    write_city(os.path.join(out, "wpg"), (LAT0, LON0), TYPE_FEATURES, tiles, addr, moments, nb_region, nbhds, regions,
               factors, "2025-04-01", hpi, TYPE_INDEX, kept)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
