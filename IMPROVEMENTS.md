# Improvements

Ideas for making the Home Value Estimator more accurate, faster and easier to maintain, roughly in order of priority. Written 1 December 2026, after Edmonton was added on the `add-edmonton` branch.

## 1. Before Edmonton goes live

These block merging `add-edmonton`.

- **Confirm Edmonton's licence.** Both Edmonton datasets say "See Terms of Use". The site sends every address and assessed value to visitors' browsers, which counts as republishing. Confirm the terms allow it and add the attribution line they require to the sources paragraph.
- **Confirm Edmonton's valuation date.** `build_edmonton.py` assumes the 2026 roll is valued as of July 1, 2025 (Alberta's usual rule). If that's wrong, every Edmonton value is brought to today from the wrong month. The date is set in `VALUATION` and repeated in the page text.

## 2. Accuracy

- **Measure how accurate the estimates are.** Nothing tests the model today. Take a few thousand homes per city, estimate each from its neighbours (leaving the home itself out), and compare with its own assessment. Report the typical error by city and property type. This would also show whether the likely range and the similarity score mean what they claim.
- **Base the likely range on that measured error.** The range now comes from how much the comparables disagree, with a 5% minimum. Once the typical error is known, size the range from it so that, say, 8 in 10 homes fall inside.
- **Calibrate Edmonton's floor area.** Edmonton records gross area from the outside walls, while people enter living area. Edmonton estimates may run a few percent low. Options: measure the gap on homes where both figures are known, ask for gross area on Edmonton homes, or apply a measured factor.
- **Replace the assumed rates where possible.** Condition (−10% / +8% / +15%), bathrooms (3% each) and extra garage spaces (2.5% each) are assumptions. Sale data or a published study would let these be measured instead.
- **Check the bedroom rule.** Winnipeg bedrooms are estimated as rooms minus 3, which has never been checked against real bedroom counts. A small sample from listings would confirm or correct it.
- **Separate semi-detached homes in Edmonton.** They are compared with all houses now. Two halves often share one original lot (legal descriptions like "Lot: 27A" and "Lot: 27B"), which could be used to identify them.
- **Better postal-area centres.** GeoNames puts some centres in the wrong place or in industrial land. The page now asks for a street address in those areas (8 in Winnipeg, 9 in Edmonton, plus T6Y with no centre), but a reliable centre would let those postal codes work on their own. Statistics Canada's postal code file is paid; look for an open address dataset that includes postal codes.
- **Sale prices instead of assessments.** Assessments estimate market value but aren't sales. Neither city publishes sale prices, and MLS sold data needs a real estate board licence. This is the biggest possible accuracy gain, but it depends on getting access.

## 3. Speed and size

- **Stop storing the site twice.** `deploy/` is a full copy of `site/` (64 MB each since Edmonton). Set Vercel's Root Directory to `site`, rename `home-value.html` to `index.html` (or add a rewrite in `vercel.json`), and delete `deploy/`. That halves the repo and removes the manual copy step from every update.
- **Split tiles by property type.** Each lookup downloads about 12 map tiles holding every property type, roughly 3–4 MB before compression, but only one type is used. Writing one tile per type cuts most of that download.
- **Keep data out of git history.** Every data refresh adds tens of MB to the repo permanently. Options: Git LFS, or building the data in a GitHub Action and deploying it without committing it.
- **Cache data files properly.** Every file is fetched with `cache: 'no-cache'`, so the browser re-checks each one on every visit. Putting a version in the data folder name (for example `data/2026-11/`) would let browsers keep files until the next refresh.

## 4. Keeping the data current

- **Automate the monthly refresh.** CREA updates its index monthly and the cities reassess yearly or every two years. A scheduled GitHub Action could download the inputs, run the three build scripts and open a pull request with the result. The CREA download link changes each month, so the Action has to find the current link on CREA's page first.
- **Move city text into the data.** The Edmonton valuation month, the roll year and the footnotes are typed into the page (`CITIES` in `home-value.html`). If each build wrote them into its `meta.json`, a new roll would need no page edits.

## 5. Code quality

- **Add tests.** There are none. The model in the page (`differences`, `simScore`, `estimateComps`) uses plain functions that a small test file could run against fixed homes. The build scripts could check record counts and that the fitted rates stay within sensible limits.
- **Split the page's script out.** The page is one 870-line file with the model, rendering and form handling together. Moving the model into its own `.js` file would make it testable and easier to read, with no build step needed.
- **Use DuckDB when a third city is added.** Each city has a different layout. With two cities, one Python adapter each is fine. From three on, a small DuckDB step that maps every city into one `homes` table, then the existing Python writing the files, will be easier to maintain. It needs no server, and the site stays static.

## 6. The page

- **Test at phone width.** The page was checked at 1440px and 1280px only. Headless Chrome won't go below 500px, so check on a real phone or with the browser's device mode.
- **Make the chart readable without a mouse.** The 10-year chart shows values on hover only. Keyboard and screen-reader users get nothing beyond the summary figures. A small table of yearly values under the chart, or arrow-key support, would fix that.
- **Address suggestions.** The street field requires an exact match. The address index is already loaded, so the page could suggest matches as you type.
- **Page details.** Add a meta description and a favicon, so links shared in messages show what the page is.
- **A sample home per city.** The example home is in Fort Garry, Winnipeg. An Edmonton visitor sees a Winnipeg example first.

## 7. More cities

A city qualifies only if it publishes, openly and with permission to republish, one record per home with address, coordinates, assessed value, living area and year built (rooms, basement and garage make it much better). Checked so far:

| City | Result |
| --- | --- |
| Winnipeg | In the site |
| Edmonton | Added on `add-edmonton` |
| Calgary | Not usable: no living area, rooms, basement or garage in its open data |
| Ontario cities, BC cities | Not usable: MPAC and BC Assessment sell their data |
| Saskatoon, Regina, Halifax, Montreal | Not checked yet |

To add one, see "Adding another city" in the README.
