# Home Value Estimator (Winnipeg and Edmonton)

**Live site: https://myproject-ashy-eight-51.vercel.app**

Estimates what a Winnipeg home (postal codes starting R2 or R3) or an Edmonton home (T5 or T6) is worth. It finds the most similar nearby homes in the city's assessment records, then adjusts for differences in size, age, basement, garage and other features using values measured for each neighbourhood. Other postal codes are turned away because there's no free property-level data for them: Calgary's open data has no living area, and Ontario's and BC's assessment data is sold, not published.

Edmonton publishes less than Winnipeg: no rooms, basement, air conditioning, fireplace, pool or dwelling type. There, comparables are matched on size, age, lot, garage and distance only; the type comes from the legal description (lot = house, condo unit with a suite = apartment, without = townhouse), and semi-detached homes are compared with all houses. Edmonton's floor area is gross area from the outside walls, slightly more than living area.

## How the project is laid out

| Path | What it is |
| --- | --- |
| `site/home-value.html` | The page you edit |
| `site/data/` | Data the page reads: `ca.json` (CREA price index, postal-area centroids and Census facts for the cities' postal areas), `wpg/` and `edm/` (each city's homes and feature values) |
| `deploy/` | The published copy of the site. Vercel serves this folder. |
| `build_canada.py` | Builds `site/data/ca.json` |
| `build_winnipeg.py` | Builds `site/data/wpg/`, and holds the shared code that fits area rates and writes a city's files |
| `build_edmonton.py` | Builds `site/data/edm/` |
| `Open Home Value Estimator.command` | Runs the site on your own computer |

## Running it locally

Double-click `Open Home Value Estimator.command`. It opens http://localhost:8765/home-value.html in your browser. Close the Terminal window to stop it.

Opening `home-value.html` directly won't work, because browsers block a page opened from a file from reading its data files.

## Deploying to Vercel

The site is hosted on Vercel and connected to this GitHub repo. **Every push to `main` redeploys the site automatically.**

Vercel project settings (Settings → Build & Deployment):
- Root Directory: `deploy`
- Framework Preset: `Other`
- Build, Output and Install commands: no overrides (it's plain HTML with no build step)

To publish a change:

1. Edit `site/home-value.html` or rebuild the data (see below).
2. Copy the site into `deploy/`:

   ```sh
   rm -rf deploy && mkdir -p deploy/data && cp site/home-value.html deploy/index.html && cp -R site/data/ca.json site/data/wpg site/data/edm deploy/data/ && touch deploy/.nojekyll
   ```

3. Commit and push to `main`. Vercel shows the new version within a minute.

If the site shows `404 NOT_FOUND`, check that Root Directory is still `deploy`, then redeploy: Deployments → "…" on the newest deployment → Redeploy.

## Refreshing the data

CREA updates its price index monthly, and the City of Winnipeg reassesses every 2 years. The Census data is fixed at 2021.

### Postal-area data (`ca.json`)

`build_canada.py` reads the Canada-wide downloads but writes only Winnipeg's R2/R3 postal areas, the only ones the page serves.

```sh
RAW=~/valuation-raw; mkdir -p $RAW/crea $RAW/wiki && cd $RAW
# Census 2021 by postal area (FSA): median dwelling value, period of construction, bedrooms
C=1474+1426+1427+1428+1429+1430+1431+1432+1433+1434+1407+1408+1409+1410+1411+1412
curl -H "Accept: application/vnd.sdmx.data+csv;version=1.0.0" -o fsa.csv \
  "https://api.statcan.gc.ca/census-recensement/profile/sdmx/rest/data/STC_CP,DF_FSA/A5..1.$C.1"
# CREA MLS HPI: find the current zip link on https://www.crea.ca/housing-market-stats/mls-home-price-index/hpi-tool/
curl -A "Mozilla/5.0" -o crea/hpi.zip "https://www.crea.ca/files/mls-hpi-data/MLS_HPI-<Mon>-<YYYY>.zip" && (cd crea && unzip -o hpi.zip)
# Place names (only needed once)
for L in A B C E G H J K L M N P R S T V X Y; do
  curl -A "home-value-estimator-build/1.0" -o wiki/$L.html "https://en.wikipedia.org/w/index.php?title=List_of_postal_codes_of_Canada:_${L}&action=raw"; done
# FSA centroids (GeoNames, CC BY 4.0)
mkdir -p geo && curl -o geo/CA.zip https://download.geonames.org/export/zip/CA.zip && (cd geo && unzip -o CA.zip)
cd "<path to this project>"
python3 build_canada.py $RAW site/data
mv site/data/crea_typed.json $RAW/   # input for the Winnipeg build, not published
```

### Winnipeg homes (`wpg/`)

```sh
mkdir -p $RAW/wpg
curl -G "https://data.winnipeg.ca/resource/d4mq-wa44.csv" \
  --data-urlencode "\$select=full_address,neighbourhood_area,market_region,air_conditioning,fire_place,pool,property_use_code,building_type,total_living_area,basement,basement_finish,rooms,attached_garage,detached_garage,assessed_land_area,total_assessed_value,year_built,centroid_lat,centroid_lon,dwelling_units,assessment_date" \
  --data-urlencode "\$where=property_use_code in ('RESSD - DETACHED SINGLE DWELLING','RESSS - SIDE BY SIDE','RESRH - ROW HOUSING','CNRES - CONDO RESIDENTIAL','CNAPT - CONDO APARTMENT')" \
  --data-urlencode "\$limit=400000" -o $RAW/wpg/res.csv
python3 build_winnipeg.py $RAW site/data
```

`build_winnipeg.py` also measures what each feature adds to a home's value, for every property type. It fits a regression of log assessed value on size, rooms, age, basement, garage, lot, air conditioning, fireplace and pool for the whole city, each of the 10 market regions and each of the 214 neighbourhoods. Each smaller area's values are pulled toward the larger area's by a prior worth 60 homes (`PRIOR_HOMES`). The results are stored in `site/data/wpg/meta.json` under `rates`.

### Edmonton homes (`edm/`)

```sh
mkdir -p $RAW/edm
curl -G "https://data.edmonton.ca/resource/q7d6-ambg.csv" --data-urlencode "\$select=account_number,assessed_value,tax_class,mill_class_1,tax_class_pct_1" \
  --data-urlencode "\$where=tax_class='Residential'" --data-urlencode "\$limit=600000" -o $RAW/edm/assess.csv
curl -G "https://data.edmonton.ca/resource/dkk9-cj3x.csv" \
  --data-urlencode "\$select=account_number,suite,house_number,street_name,legal_description,zoning,lot_size,total_gross_area,year_built,garage,neighbourhood,ward,latitude,longitude" \
  --data-urlencode "\$limit=600000" -o $RAW/edm/info.csv
python3 build_edmonton.py $RAW site/data
```

Edmonton's rates are pulled toward the home's ward instead of a market region. When the assessment roll moves to a new year, update `VALUATION` in `build_edmonton.py` (Alberta values each roll as of July 1 of the year before) and the Edmonton text in the page.

### Adding another city

The city needs open, republishable records with address, coordinates, value, living area and year built at minimum. Write a `build_<city>.py` like `build_edmonton.py` that maps its columns to the same record and calls `write_city`, add its postal prefixes to `CITY_FSAS` in `build_canada.py`, and add it to `CITIES` in the page.

After rebuilding any data set, copy it into `deploy/` and push (see **Deploying to Vercel**).

## Sources
- Statistics Canada, 2021 Census Profile by forward sortation area
- CREA MLS® Home Price Index, seasonally adjusted, monthly
- Wikipedia lists of Canadian postal codes (place names, CC BY-SA)
- City of Winnipeg Assessment Parcels (open data)
- GeoNames postal code centroids (CC BY 4.0)
