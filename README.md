# Home Value Estimator

Estimates the current market value of a home in Winnipeg or Edmonton from the most similar homes nearby, using each city's public property assessment records.

**Live site:** https://myproject-ashy-eight-51.vercel.app

> **Status:** Winnipeg is live. Edmonton support is on the `add-edmonton` branch and goes live when that branch is merged into `main`. See [Before Edmonton goes live](IMPROVEMENTS.md#1-before-edmonton-goes-live).

## Contents

- [How it works](#how-it-works)
- [Coverage](#coverage)
- [Project structure](#project-structure)
- [Running locally](#running-locally)
- [Deployment](#deployment)
- [Refreshing the data](#refreshing-the-data)
- [Adding a city](#adding-a-city)
- [Limitations](#limitations)
- [Data sources](#data-sources)

## How it works

The visitor enters a postal code, an optional street address and the home's details. The page then:

1. **Places the home.** A matched street address gives its exact location. Without one, the centre of the postal area is used, provided at least 300 homes lie within 1 km of it. Otherwise the page asks for the street address.
2. **Finds comparables.** It checks every home of the same type within 3 km and keeps those that differ from the subject in at most two ways (size, bedrooms, age, basement, garage, lot). The search starts a few hundred metres out and widens until 6 matches are found. It allows up to four differences when matches are scarce.
3. **Brings values to today.** Each comparable's assessed value is moved from the assessment's valuation date to today with the CREA MLS® Home Price Index for the city and property type.
4. **Adjusts for differences.** Each difference is priced with rates measured for the home's neighbourhood. For each property type, a regression of log assessed value on the recorded features is fitted at three levels: the city, its larger areas (Winnipeg's 10 market regions, Edmonton's 14 wards) and each neighbourhood. Each smaller area's rates are pulled toward the larger area's by a prior worth 60 homes (`PRIOR_HOMES`). Condition, bathrooms and extra garage spaces aren't in city records, so they use fixed assumed rates.
5. **Blends the results.** Closer comparables with fewer differences and smaller adjustments get more weight. The likely range reflects how much the adjusted comparables disagree.

The page also shows a 10-year value history, which follows the CREA index, and 2021 Census facts for the postal area. Every step of the calculation is shown on the page.

## Coverage

| City | Postal codes | Homes | Assessment | Features compared |
| --- | --- | --- | --- | --- |
| Winnipeg | R2, R3 | 216,913 | 2025 roll, valued April 1, 2025 | Size, rooms, age, basement, garage, lot, air conditioning, fireplace, pool |
| Edmonton | T5, T6 | 355,061 | 2026 roll, valued July 1, 2025 | Size, age, garage, lot |

Other postal codes are declined because no open property-level data exists for them. Calgary's open data has no living area, and Ontario's and British Columbia's assessment data is sold rather than published. See [More cities](IMPROVEMENTS.md#7-more-cities) for the full list.

**Edmonton differences.** Edmonton doesn't publish rooms, basement, air conditioning, fireplace, pool or dwelling type, so those fields and bathrooms are hidden for Edmonton postal codes and aren't compared there. The property type is read from the legal description:

| Legal description | Treated as |
| --- | --- |
| Lot | House (detached and semi-detached together) |
| Condo unit with a suite number | Apartment |
| Condo unit without a suite number | Townhouse |

## Project structure

```
.
├── site/                            Source of the website
│   ├── home-value.html              The page: form, model and rendering in one file
│   └── data/
│       ├── ca.json                  Postal-area centres, Census facts and CREA index for both cities
│       ├── wpg/                     Winnipeg homes
│       └── edm/                     Edmonton homes
├── deploy/                          Published copy of site/ (served by Vercel)
├── build_canada.py                  Builds data/ca.json
├── build_winnipeg.py                Builds data/wpg/; holds the shared code for fitting rates and writing a city's files
├── build_edmonton.py                Builds data/edm/
├── Open Home Value Estimator.command  Runs the site locally (macOS)
└── IMPROVEMENTS.md                  Planned improvements
```

Each city folder holds the same three kinds of file:

| File | Contents |
| --- | --- |
| `meta.json` | Tile grid, neighbourhoods, larger areas, measured rates, CREA index and time-adjustment factors |
| `t_<row>_<col>.json` | The homes in one map tile, about 2 km square |
| `a_<key>.json` | Address → location index, filed by the street's first letter, or its first two digits for numbered streets |

## Running locally

Requirements: Python 3 and a web browser. The site has no dependencies and no build step.

On macOS, double-click `Open Home Value Estimator.command`. It serves `site/` at http://localhost:8765/home-value.html and opens it in the browser. Close the Terminal window to stop it.

On any system:

```sh
cd site
python3 -m http.server 8765 --bind 127.0.0.1
```

Opening `home-value.html` directly as a file doesn't work, because browsers block a page opened from disk from reading its data files.

## Deployment

The site is hosted on Vercel and connected to this repository. **Every push to `main` redeploys the live site within a minute.** Make changes on a branch and merge through a pull request.

Vercel settings (Settings → Build & Deployment):

| Setting | Value |
| --- | --- |
| Root Directory | `deploy` |
| Framework Preset | Other |
| Build, Output and Install commands | No overrides |

To publish a change:

1. Edit `site/home-value.html`, or rebuild the data (see below).
2. Copy the site into `deploy/`:

   ```sh
   rm -rf deploy && mkdir -p deploy/data && cp site/home-value.html deploy/index.html \
     && cp -R site/data/ca.json site/data/wpg site/data/edm deploy/data/ && touch deploy/.nojekyll
   ```

3. Commit, push the branch and merge it into `main`.

If the site shows `404 NOT_FOUND`, check that Root Directory is still `deploy`, then redeploy from Deployments → "…" on the newest deployment → Redeploy.

## Refreshing the data

| Source | Updated |
| --- | --- |
| CREA MLS® Home Price Index | Monthly |
| City of Winnipeg assessments | Every 2 years |
| City of Edmonton assessments | Yearly |
| 2021 Census | Fixed |

The build scripts use only the Python standard library. Download the inputs into a working folder outside the project (`$RAW` below), then run the builds in order: `build_canada.py` writes `crea_typed.json`, which both city builds read.

### 1. Postal areas and price index

```sh
RAW=~/valuation-raw; mkdir -p $RAW/crea $RAW/wiki $RAW/geo && cd $RAW

# 2021 Census by postal area: median dwelling value, period of construction, bedrooms
C=1474+1426+1427+1428+1429+1430+1431+1432+1433+1434+1407+1408+1409+1410+1411+1412
curl -H "Accept: application/vnd.sdmx.data+csv;version=1.0.0" -o fsa.csv \
  "https://api.statcan.gc.ca/census-recensement/profile/sdmx/rest/data/STC_CP,DF_FSA/A5..1.$C.1"

# CREA MLS® HPI: the file name changes monthly; copy the current link from
# https://www.crea.ca/housing-market-stats/mls-home-price-index/hpi-tool/
curl -A "Mozilla/5.0" -o crea/hpi.zip "https://www.crea.ca/files/mls-hpi-data/MLS_HPI-<Mon>-<YYYY>.zip" \
  && (cd crea && unzip -o hpi.zip)

# Place names (Wikipedia returns an error page to requests without a client name)
for L in A B C E G H J K L M N P R S T V X Y; do
  curl -A "home-value-estimator-build/1.0" -o wiki/$L.html \
    "https://en.wikipedia.org/w/index.php?title=List_of_postal_codes_of_Canada:_${L}&action=raw"
done

# Postal-area centres (GeoNames)
curl -o geo/CA.zip https://download.geonames.org/export/zip/CA.zip && (cd geo && unzip -o CA.zip)

cd "<path to this project>"
python3 build_canada.py $RAW site/data
mv site/data/crea_typed.json $RAW/    # input for the city builds, not published
```

`build_canada.py` reads the Canada-wide files but writes only the postal areas listed in `CITY_FSAS`.

### 2. Winnipeg

```sh
mkdir -p $RAW/wpg
curl -G "https://data.winnipeg.ca/resource/d4mq-wa44.csv" \
  --data-urlencode "\$select=full_address,neighbourhood_area,market_region,air_conditioning,fire_place,pool,property_use_code,building_type,total_living_area,basement,basement_finish,rooms,attached_garage,detached_garage,assessed_land_area,total_assessed_value,year_built,centroid_lat,centroid_lon,dwelling_units,assessment_date" \
  --data-urlencode "\$where=property_use_code in ('RESSD - DETACHED SINGLE DWELLING','RESSS - SIDE BY SIDE','RESRH - ROW HOUSING','CNRES - CONDO RESIDENTIAL','CNAPT - CONDO APARTMENT')" \
  --data-urlencode "\$limit=400000" -o $RAW/wpg/res.csv
python3 build_winnipeg.py $RAW site/data
```

### 3. Edmonton

```sh
mkdir -p $RAW/edm
curl -G "https://data.edmonton.ca/resource/q7d6-ambg.csv" \
  --data-urlencode "\$select=account_number,assessed_value,tax_class,mill_class_1,tax_class_pct_1" \
  --data-urlencode "\$where=tax_class='Residential'" --data-urlencode "\$limit=600000" -o $RAW/edm/assess.csv
curl -G "https://data.edmonton.ca/resource/dkk9-cj3x.csv" \
  --data-urlencode "\$select=account_number,suite,house_number,street_name,legal_description,zoning,lot_size,total_gross_area,year_built,garage,neighbourhood,ward,latitude,longitude" \
  --data-urlencode "\$limit=600000" -o $RAW/edm/info.csv
python3 build_edmonton.py $RAW site/data
```

### After a refresh

- **New assessment roll.** Update the valuation date: `"2025-04-01"` in the `write_city` call in `build_winnipeg.py`, or `VALUATION` in `build_edmonton.py` (Alberta values each roll as of July 1 of the previous year). Then update that city's entry in `CITIES` and the "Values used" text in `home-value.html`.
- **Check the output.** Each build prints the number of homes, neighbourhoods and the city-wide rates. Compare them with the previous run before publishing.
- **Publish.** Copy the result into `deploy/` (see [Deployment](#deployment)).

## Adding a city

A city qualifies only if it publishes, openly and with permission to republish, one record per home with at least address, coordinates, assessed value, living area and year built. To add one:

1. Write `build_<city>.py` modelled on `build_edmonton.py`. Map the city's columns to the shared record layout, choose a grid origin, and call `write_city`.
2. Add the city's postal prefixes to `CITY_FSAS` in `build_canada.py`, and rebuild `ca.json`.
3. Add the city to `CITIES` in `home-value.html`: its name, postal-code pattern, larger-area word, valuation month, footnote and the features it doesn't record.
4. Add its source and licence to the sources paragraph on the page and to [Data sources](#data-sources).

## Limitations

- **Assessments, not sales.** Values come from city assessments brought to today with a price index, not from sale prices.
- **Assumed rates.** Condition, bathroom and extra-garage adjustments are assumptions, not measurements.
- **Estimated bedrooms.** Winnipeg bedrooms are estimated as rooms minus 3.
- **Edmonton floor area.** Edmonton records gross area measured from the outside walls, slightly more than the living area visitors enter, so Edmonton estimates may run slightly low.
- **Untested accuracy.** The model's accuracy hasn't been measured. See [IMPROVEMENTS.md](IMPROVEMENTS.md#2-accuracy).

This is an automated estimate for planning, not an appraisal.

## Data sources

| Source | Used for | Licence |
| --- | --- | --- |
| [City of Winnipeg Assessment Parcels](https://data.winnipeg.ca/d/d4mq-wa44) | Winnipeg homes and values | City of Winnipeg open data |
| [City of Edmonton Property Assessment Data](https://data.edmonton.ca/d/q7d6-ambg) and [Property Information](https://data.edmonton.ca/d/dkk9-cj3x) | Edmonton homes and values | City of Edmonton terms of use (to be confirmed before launch) |
| [CREA MLS® Home Price Index](https://www.crea.ca/housing-market-stats/mls-home-price-index/hpi-tool/) | Time adjustment and value history | CREA |
| [Statistics Canada, 2021 Census Profile by forward sortation area](https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/index.cfm) | Postal-area facts | Statistics Canada Open Licence |
| [GeoNames postal codes](https://download.geonames.org/export/zip/) | Postal-area centres | CC BY 4.0 |
| [Wikipedia lists of Canadian postal codes](https://en.wikipedia.org/wiki/List_of_postal_codes_of_Canada) | Postal-area place names | CC BY-SA |
