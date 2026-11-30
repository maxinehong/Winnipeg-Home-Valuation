# Home Value Estimator (Winnipeg)

`site/home-value.html` estimates a Winnipeg home's value (postal codes R2*, R3*) from the most similar nearby homes in the City of Winnipeg assessment records, adjusted with feature values measured by a local regression. Other postal codes are turned away, because no property-level data is available for them. It reads `site/data/wpg/` (built by `build_winnipeg.py`) and `site/data/ca.json` (built by `build_canada.py`; used for the Winnipeg CREA price index, postal-area centroids and Census facts).

Live page: https://claude.ai/artifact/Bt2Cd2C37qwDMk9gFwMg22

To run it locally, double-click `Open Home Value Estimator.command`. It serves `site/` at http://localhost:8765/home-value.html; close the Terminal window to stop it. Opening `home-value.html` directly won't work because browsers block a file-opened page from reading its data files.

## Deploying

`deploy/` is a copy of the site ready to upload to any static host: `index.html` (= `site/home-value.html`), `data/ca.json` and `data/wpg/`. After changing the page or data, refresh it:

```sh
rm -rf deploy && mkdir -p deploy/data/wpg && cp site/home-value.html deploy/index.html && cp site/data/ca.json deploy/data/ && cp site/data/wpg/*.json deploy/data/wpg/ && touch deploy/.nojekyll
```

## Refreshing the data (CREA updates monthly; Census is fixed at 2021)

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
  curl -o wiki/$L.html "https://en.wikipedia.org/w/index.php?title=List_of_postal_codes_of_Canada:_${L}&action=raw"; done
# FSA centroids (GeoNames, CC BY 4.0)
mkdir -p geo && curl -o geo/CA.zip https://download.geonames.org/export/zip/CA.zip && (cd geo && unzip -o CA.zip)
cd "/Users/maxinehong/Desktop/Valuation Project"
python3 build_canada.py $RAW site/data
mv site/data/crea_typed.json $RAW/   # input for the Winnipeg build, not published
```

## Winnipeg comparable homes (city reassesses every 2 years; CREA factor updates monthly)

```sh
mkdir -p $RAW/wpg
curl -G "https://data.winnipeg.ca/resource/d4mq-wa44.csv" \
  --data-urlencode "\$select=full_address,neighbourhood_area,market_region,air_conditioning,fire_place,pool,property_use_code,building_type,total_living_area,basement,basement_finish,rooms,attached_garage,detached_garage,assessed_land_area,total_assessed_value,year_built,centroid_lat,centroid_lon,dwelling_units,assessment_date" \
  --data-urlencode "\$where=property_use_code in ('RESSD - DETACHED SINGLE DWELLING','RESSS - SIDE BY SIDE','RESRH - ROW HOUSING','CNRES - CONDO RESIDENTIAL','CNAPT - CONDO APARTMENT')" \
  --data-urlencode "\$limit=400000" -o $RAW/wpg/res.csv
python3 build_winnipeg.py $RAW site/data
```

`build_winnipeg.py` also measures area rates (what each feature adds to value) for every property type: a regression of log assessed value on size, rooms, age, basement, garage, lot, air conditioning, fireplace and pool, fitted for the whole city, each of the 10 market regions and each of the 214 neighbourhoods. Each smaller area's rates are pulled toward the larger area's by a prior worth 60 homes (`PRIOR_HOMES`). The rates are stored in `site/data/wpg/meta.json` under `rates`.

Then republish the page with `site/data/ca.json` and everything in `site/data/wpg/`.

## Sources
- Statistics Canada, 2021 Census Profile by forward sortation area
- CREA MLS® Home Price Index, seasonally adjusted, monthly
- Wikipedia lists of Canadian postal codes (place names, CC BY-SA)
- City of Winnipeg Assessment Parcels (open data)
- GeoNames postal code centroids (CC BY 4.0)
