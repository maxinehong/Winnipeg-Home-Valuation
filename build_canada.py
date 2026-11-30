#!/usr/bin/env python3
"""Build Canadian market data for home-value.html (site/data/ca.json).

Sources (free, public):
  * Statistics Canada, 2021 Census Profile by forward sortation area (FSA, the
    first 3 characters of a postal code): median value of dwellings, period of
    construction, number of bedrooms. Downloaded from the StatCan SDMX API.
  * CREA MLS(R) Home Price Index, seasonally adjusted, monthly, ~60 markets.
  * Wikipedia "List of postal codes of Canada" pages, for FSA place names.

Usage:
  python3 build_canada.py RAW_DIR OUT_DIR
RAW_DIR must contain fsa.csv, crea/Seasonally Adjusted (M).xlsx and wiki/<letter>.html
(see README.md for download commands).
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

YEARS = 10
PROV_BY_LETTER = {
    "A": "NL", "B": "NS", "C": "PE", "E": "NB", "G": "QC", "H": "QC", "J": "QC",
    "K": "ON", "L": "ON", "M": "ON", "N": "ON", "P": "ON", "R": "MB", "S": "SK",
    "T": "AB", "V": "BC", "X": "NT", "Y": "YT",
}
PROV_SHEET = {
    "NL": "NEWFOUNDLAND_AND_LABRADOR", "NS": "NOVA_SCOTIA", "PE": "PRINCE_EDWARD_ISLAND",
    "NB": "NEW_BRUNSWICK", "QC": "QUEBEC", "ON": "ONTARIO", "MB": "WINNIPEG",
    "SK": "SASKATCHEWAN", "AB": "ALBERTA", "BC": "BRITISH_COLUMBIA",
}
# Place-name keywords -> CREA market sheet. First match wins, so put specific names first.
REGION_KEYWORDS = [
    ("MISSISSAUGA", ["mississauga"]),
    ("OAKVILLE_MILTON", ["oakville", "milton"]),
    ("HAMILTON_BURLINGTON", ["hamilton", "burlington", "stoney creek", "ancaster", "dundas", "waterdown", "binbrook"]),
    ("GREATER_TORONTO", ["toronto", "north york", "scarborough", "etobicoke", "york", "brampton", "vaughan", "woodbridge", "concord", "maple",
                         "markham", "richmond hill", "pickering", "ajax", "whitby", "oshawa", "newmarket", "aurora", "caledon",
                         "bolton", "georgetown", "halton hills", "georgina", "keswick", "east gwillimbury", "uxbridge",
                         "clarington", "bowmanville", "courtice", "stouffville", "king city", "nobleton", "unionville", "thornhill"]),
    ("KITCHENER_WATERLOO", ["kitchener", "waterloo"]),
    ("CAMBRIDGE", ["cambridge"]),
    ("GUELPH_AND_DISTRICT", ["guelph"]),
    ("LONDON_ST_THOMAS", ["london", "st. thomas", "st thomas"]),
    ("NIAGARA_REGION", ["st. catharines", "st catharines", "niagara", "welland", "grimsby", "fort erie", "thorold", "port colborne", "lincoln", "beamsville"]),
    ("WINDSOR_ESSEX", ["windsor", "essex", "lasalle", "tecumseh", "amherstburg", "leamington", "kingsville"]),
    ("OTTAWA", ["ottawa", "kanata", "nepean", "orleans", "orléans", "gloucester", "manotick", "stittsville", "barrhaven", "vanier"]),
    ("KINGSTON_AND_AREA", ["kingston"]),
    ("PETERBOROUGH_AND_KAWARTHAS", ["peterborough"]),
    ("BARRIE_AND_DISTRICT", ["barrie", "innisfil"]),
    ("SUDBURY", ["sudbury"]),
    ("NORTH_BAY", ["north bay"]),
    ("SAULT_STE_MARIE", ["sault ste"]),
    ("BRANTFORD_REGION", ["brantford", "paris"]),
    ("WOODSTOCK_INGERSOLL_TILLSONBURG", ["woodstock", "ingersoll", "tillsonburg"]),
    ("QUINTE_AND_DISTRICT", ["belleville", "trenton", "quinte"]),
    ("KAWARTHA_LAKES", ["lindsay", "kawartha"]),
    ("NORTHUMBERLAND_HILLS", ["cobourg", "port hope"]),
    ("SIMCOE_AND_DISTRICT", ["simcoe", "norfolk"]),
    ("GREY_BRUCE_OWEN_SOUND", ["owen sound"]),
    ("HURON_PERTH", ["stratford", "goderich"]),
    ("LAKELANDS", ["orillia", "gravenhurst", "bracebridge", "huntsville", "collingwood", "wasaga", "midland"]),
    ("RIDEAU_ST_LAWRENCE", ["brockville", "smiths falls", "kemptville", "prescott"]),
    ("BANCROFT_AND_AREA", ["bancroft"]),
    ("GREATER_VANCOUVER", ["vancouver", "burnaby", "richmond", "new westminster", "coquitlam", "port moody", "maple ridge",
                           "pitt meadows", "delta", "tsawwassen", "ladner", "squamish", "whistler", "bowen island", "gibsons", "sechelt"]),
    ("FRASER_VALLEY", ["surrey", "langley", "abbotsford", "mission", "white rock", "aldergrove", "cloverdale"]),
    ("CHILLIWACK_AND_DISTRICT", ["chilliwack", "agassiz", "hope"]),
    ("VICTORIA", ["victoria", "saanich", "esquimalt", "oak bay", "langford", "colwood", "sidney", "view royal", "sooke", "metchosin"]),
    ("VANCOUVER_ISLAND", ["nanaimo", "courtenay", "comox", "campbell river", "duncan", "parksville", "qualicum", "port alberni", "ladysmith"]),
    ("INTERIOR_BC", ["kelowna", "kamloops", "vernon", "penticton", "salmon arm", "summerland", "peachland", "lake country"]),
    ("CALGARY", ["calgary"]),
    ("EDMONTON", ["edmonton", "st. albert", "sherwood park"]),
    ("REGINA", ["regina"]),
    ("SASKATOON", ["saskatoon"]),
    ("WINNIPEG", ["winnipeg"]),
    ("MONTREAL_CMA", ["montreal", "montréal", "laval", "longueuil", "brossard", "terrebonne", "repentigny", "saint-jérôme", "blainville",
                      "boucherville", "dollard", "pointe-claire", "châteauguay", "mirabel", "saint-eustache", "vaudreuil", "verdun",
                      "lasalle", "anjou", "saint-laurent", "outremont", "westmount", "mascouche", "boisbriand", "kirkland", "beaconsfield"]),
    ("QUEBEC_CMA", ["québec", "quebec city", "lévis", "levis", "sainte-foy", "charlesbourg", "beauport"]),
    ("ESTRIE", ["sherbrooke", "magog"]),
    ("MAURICIE", ["trois-rivières", "shawinigan"]),
    ("CENTRE_DU_QUEBEC", ["drummondville", "victoriaville"]),
    ("FREDERICTON", ["fredericton"]),
    ("GREATER_MONCTON", ["moncton", "dieppe", "riverview"]),
    ("SAINT_JOHN_NB", ["saint john", "rothesay", "quispamsis"]),
    ("HALIFAX_DARTMOUTH", ["halifax", "dartmouth", "bedford", "sackville"]),
    ("ST_JOHNS_NL", ["st. john's", "mount pearl", "paradise", "conception bay south"]),
]
REGION_PROV = {}  # filled from keywords below: market must be in the FSA's province
for key, prov in [("MISSISSAUGA", "ON"), ("OAKVILLE_MILTON", "ON"), ("HAMILTON_BURLINGTON", "ON"), ("GREATER_TORONTO", "ON"),
                  ("KITCHENER_WATERLOO", "ON"), ("CAMBRIDGE", "ON"), ("GUELPH_AND_DISTRICT", "ON"), ("LONDON_ST_THOMAS", "ON"),
                  ("NIAGARA_REGION", "ON"), ("WINDSOR_ESSEX", "ON"), ("OTTAWA", "ON"), ("KINGSTON_AND_AREA", "ON"),
                  ("PETERBOROUGH_AND_KAWARTHAS", "ON"), ("BARRIE_AND_DISTRICT", "ON"), ("SUDBURY", "ON"), ("NORTH_BAY", "ON"),
                  ("SAULT_STE_MARIE", "ON"), ("BRANTFORD_REGION", "ON"), ("WOODSTOCK_INGERSOLL_TILLSONBURG", "ON"),
                  ("QUINTE_AND_DISTRICT", "ON"), ("KAWARTHA_LAKES", "ON"), ("NORTHUMBERLAND_HILLS", "ON"), ("SIMCOE_AND_DISTRICT", "ON"),
                  ("GREY_BRUCE_OWEN_SOUND", "ON"), ("HURON_PERTH", "ON"), ("LAKELANDS", "ON"), ("RIDEAU_ST_LAWRENCE", "ON"),
                  ("BANCROFT_AND_AREA", "ON"), ("GREATER_VANCOUVER", "BC"), ("FRASER_VALLEY", "BC"), ("CHILLIWACK_AND_DISTRICT", "BC"),
                  ("VICTORIA", "BC"), ("VANCOUVER_ISLAND", "BC"), ("INTERIOR_BC", "BC"), ("CALGARY", "AB"), ("EDMONTON", "AB"),
                  ("REGINA", "SK"), ("SASKATOON", "SK"), ("WINNIPEG", "MB"), ("MONTREAL_CMA", "QC"), ("QUEBEC_CMA", "QC"),
                  ("ESTRIE", "QC"), ("MAURICIE", "QC"), ("CENTRE_DU_QUEBEC", "QC"), ("FREDERICTON", "NB"), ("GREATER_MONCTON", "NB"),
                  ("SAINT_JOHN_NB", "NB"), ("HALIFAX_DARTMOUTH", "NS"), ("ST_JOHNS_NL", "NL")]:
    REGION_PROV[key] = prov

REGION_NAMES = {"MONTREAL_CMA": "Montréal", "QUEBEC_CMA": "Québec City", "ST_JOHNS_NL": "St. John's", "SAINT_JOHN_NB": "Saint John",
                "AGGREGATE": "Canada", "CENTRE_DU_QUEBEC": "Centre-du-Québec", "SAULT_STE_MARIE": "Sault Ste. Marie",
                "WINNIPEG": "Winnipeg", "INTERIOR_BC": "Interior BC"}


def region_name(key):
    return REGION_NAMES.get(key, key.replace("_", " ").title().replace(" And ", " and ").replace(" Nb", "").replace(" Nl", ""))


# ---------- xlsx reader (stdlib only) ----------
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def read_xlsx(path):
    z = zipfile.ZipFile(path)
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            ss.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in wb.find("m:sheets", NS):
        tgt = rels[s.get("{%s}id" % NS["r"])].lstrip("/")
        tgt = tgt if tgt.startswith("xl/") else "xl/" + tgt
        rows = []
        for row in ET.fromstring(z.read(tgt)).iter("{%s}row" % NS["m"]):
            r = []
            for c in row.findall("m:c", NS):
                col = 0
                for ch in re.match(r"[A-Z]+", c.get("r")).group():
                    col = col * 26 + ord(ch) - 64
                while len(r) < col - 1:
                    r.append(None)
                v = c.find("m:v", NS)
                val = None if v is None else (ss[int(v.text)] if c.get("t") == "s" else v.text)
                r.append(val)
            rows.append(r)
        out[s.get("name")] = rows
    return out


def excel_month(serial):
    d = dt.date(1899, 12, 30) + dt.timedelta(days=int(float(serial)))
    return f"{d.year}-{d.month:02d}"


# ---------- place names ----------
def clean_wiki(s):
    s = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\{\{[^|{}]*\|[^|{}]*\|", "", s).replace("{{", "").replace("}}", "")
    s = re.sub(r"'''|''|<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def read_places(wiki_dir):
    places = {}
    for fn in os.listdir(wiki_dir):
        text = open(os.path.join(wiki_dir, fn), encoding="utf-8").read()
        for m in re.finditer(r"'''([A-Z]\d[A-Z])'''\s*<br\s*/?>(.*?)(?=\n\||\n\|-|\n\|\})", text, re.S):
            fsa, body = m.group(1), m.group(2)
            if "Not assigned" in body:
                continue
            body = re.sub(r"-\s*<br\s*/?>\s*", "-", body)  # names hyphen-wrapped across lines
            first = re.split(r"<br\s*/?>", body, maxsplit=1)
            name = clean_wiki(first[0])
            rest = clean_wiki(first[1]) if len(first) > 1 else ""
            places[fsa] = (name, rest)
    return places


def pick_region(fsa, prov, name, rest):
    if fsa[0] == "M":
        return "GREATER_TORONTO"
    if fsa[0] == "H":
        return "MONTREAL_CMA"
    hay = f" {name} ".lower()
    for key, words in REGION_KEYWORDS:
        if REGION_PROV.get(key) != prov:
            continue
        for w in words:
            if re.search(r"(^|[\s(/,])" + re.escape(w) + r"($|[\s)/,.])", hay):
                return key
    return PROV_SHEET.get(prov, "AGGREGATE")


# ---------- census ----------
PERIODS = {"1427": (1930, 1960), "1428": (1961, 1980), "1429": (1981, 1990), "1430": (1991, 2000),
           "1431": (2001, 2005), "1432": (2006, 2010), "1433": (2011, 2015), "1434": (2016, 2021)}
BEDS = {"1408": 0, "1409": 1, "1410": 2, "1411": 3, "1412": 4}


def read_census(path):
    data = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fsa = row["ALT_GEO_CODE"].strip()
            if not re.fullmatch(r"[A-Z]\d[A-Z]", fsa):
                continue
            try:
                val = float(row["OBS_VALUE"])
            except ValueError:
                continue
            data.setdefault(fsa, {})[row["CHARACTERISTIC"]] = val
    return data


def median_year(d):
    counts = [(PERIODS[k], d.get(k, 0)) for k in PERIODS]
    total = sum(c for _, c in counts)
    if total <= 0:
        return None
    half, run = total / 2, 0
    for (lo, hi), c in counts:
        if run + c >= half and c > 0:
            return round(lo + (hi - lo) * (half - run) / c)
        run += c
    return None


def median_beds(d):
    counts = [(BEDS[k], d.get(k, 0)) for k in BEDS]
    total = sum(c for _, c in counts)
    if total <= 0:
        return None
    run = 0
    for b, c in counts:
        run += c
        if run >= total / 2:
            return b
    return None


def main(raw, out):
    census = read_census(os.path.join(raw, "fsa.csv"))
    places = read_places(os.path.join(raw, "wiki"))
    book = read_xlsx(os.path.join(raw, "crea", "Seasonally Adjusted (M).xlsx"))

    regions = {}
    bench = {}  # latest benchmark price by property type
    typed = {}  # monthly HPI by property type (for time-adjusting assessments)
    end = None
    for sheet, rows in book.items():
        head = rows[0]
        ci = head.index("Composite_HPI_SA")
        series = [(excel_month(r[0]), float(r[ci])) for r in rows[1:] if r and r[0] and len(r) > ci and r[ci]]
        regions[sheet] = dict(series)
        last = series[-1][0]
        end = last if end is None or last > end else end
        live = [r for r in rows[1:] if r and r[0] and len(r) > ci and r[ci]]
        lr = live[-1]
        b = {}
        for code, col in (("c", "Composite_Benchmark_SA"), ("d", "Single_Family_Benchmark_SA"),
                          ("t", "Townhouse_Benchmark_SA"), ("a", "Apartment_Benchmark_SA")):
            j = head.index(col) if col in head else -1
            if j >= 0 and len(lr) > j and lr[j]:
                b[code] = round(float(lr[j]))
        bench[sheet] = b
        t = {}
        for code, col in (("d", "Single_Family_HPI_SA"), ("t", "Townhouse_HPI_SA"), ("a", "Apartment_HPI_SA")):
            j = head.index(col) if col in head else -1
            if j >= 0:
                t[code] = {excel_month(r[0]): float(r[j]) for r in live if len(r) > j and r[j]}
        typed[sheet] = t

    centroids = {}
    geo = os.path.join(raw, "geo", "CA.txt")
    if os.path.exists(geo):
        with open(geo, encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > 10 and re.fullmatch(r"[A-Z]\d[A-Z]", p[1]):
                    centroids[p[1]] = [round(float(p[9]), 4), round(float(p[10]), 4)]
    # GeoNames places some FSAs far from where their homes are; corrected by hand.
    centroids.update({"R3C": [49.8951, -97.1384]})  # downtown Winnipeg (GeoNames had it north of the city)
    y, m = map(int, end.split("-"))
    months = []
    for i in range(YEARS * 12, -1, -1):
        mm = y * 12 + (m - 1) - i
        months.append(f"{mm // 12}-{mm % 12 + 1:02d}")

    fsas = {}
    used = set()
    for fsa, d in census.items():
        v = d.get("1474")
        if not v or v <= 0:
            continue
        prov = PROV_BY_LETTER.get(fsa[0])
        name, rest = places.get(fsa, ("", ""))
        reg = pick_region(fsa, prov, name, rest)
        if reg not in regions:
            reg = "AGGREGATE"
        used.add(reg)
        rec = {"c": name or region_name(reg), "p": prov, "r": reg, "v": round(v / 100)}
        yb = median_year(d)
        if yb:
            rec["y"] = yb
        mb = median_beds(d)
        if mb is not None:
            rec["b"] = mb
        if fsa in centroids:
            rec["g"] = centroids[fsa]
        fsas[fsa] = rec

    reg_out = {}
    for key in sorted(used):
        s = regions[key]
        reg_out[key] = {
            "n": region_name(key),
            "h": [s.get(mo) for mo in months],
            "c": s.get("2021-05"),  # census reference month (May 2021)
            "bm": bench.get(key, {}),  # latest benchmark price by type: c composite, d single-family, t townhouse, a apartment
        }

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "crea_typed.json"), "w") as f:  # used by build_winnipeg.py, not published
        json.dump({"end": end, "typed": typed}, f)
    with open(os.path.join(out, "ca.json"), "w") as f:
        json.dump({"start": months[0], "end": months[-1], "regions": reg_out, "fsa": fsas}, f, separators=(",", ":"), ensure_ascii=False)
    by_reg = {}
    for r in fsas.values():
        by_reg[r["r"]] = by_reg.get(r["r"], 0) + 1
    print(f"FSAs: {len(fsas)}, markets: {len(reg_out)}, months {months[0]}..{months[-1]}")
    print(sorted(by_reg.items(), key=lambda x: -x[1])[:15])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
