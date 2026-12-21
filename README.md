# Shade where it is needed?

Berlin's 434,765 street trees compared, block by block, with the Umweltatlas bioclimatic rating of residential blocks
and with where residents aged 65+ live. Entry to the Berlin Open-Data-Ideenwettbewerb 2026/27.

- Data story: `story/index.html` (one self-contained file, no external scripts, fonts or map tiles; works offline)
- Derived data: `data_out/` (CSV + GeoJSON per heat class, district and LOR planning area)
- Code: `scripts/` - MIT licence; content - CC BY 4.0 (`LICENSE-CONTENT.md`)

## Re-run (about 3 minutes, ~250 MB download)

```bash
pip install geopandas pandas shapely pyproj
scripts/01_download.sh          # raw data from Geoportal Berlin WFS -> data_raw/
python3 scripts/02_analyse.py   # joins + counts -> data_out/
python3 scripts/03_build_story.py  # -> story/index.html
```

## Method

1. Residents and age bands per block (Einwohnerdichte 2025) are joined by the 16-digit block key to the bioclimatic
   overall rating (day + night) of settlement areas from the Klimabewertung 2022 (four classes: favourable, less
   favourable, unfavourable, very unfavourable). "Hot" = unfavourable or very unfavourable.
2. Every street tree (Baumbestand, Strassenbaeume) within 50 m of an inhabited block counts for that block; the count is
   divided by the block perimeter -> street trees per km of block edge. Recent = planting year 2015+; old = age 80+.
3. Blocks are assigned to LOR planning areas (2021) by an interior point. Shade gap of a planning area = residents 65+ in
   its hot blocks, if those hot blocks have fewer street trees per km than the city average (85/km).

Sensitivity: 30 m / 100 m buffers keep the ranking of heat classes (data_out/sensitivity_buffer.csv).

Limits: street trees only (no park/private trees); model-based climate rating; crown size not used; a tree between two
blocks counts for both.

## Data

| Dataset | Link | Licence |
|---|---|---|
| Baumbestand Berlin [WFS] (layer strassenbaeume) | https://daten.berlin.de/datensaetze/baumbestand-berlin-wfs-48ad3a23 | dl-de-zero-2.0 |
| Einwohnerdichte 2025 (Umweltatlas) [WFS] | https://daten.berlin.de/datensaetze/einwohnerdichte-2025-umweltatlas-wfs-b2654f6b | CC BY 3.0 DE - "Amt für Statistik Berlin-Brandenburg / Einwohnerdichte 2025 (Umweltatlas)" |
| Klimabewertungskarten 2022 (Umweltatlas) [WFS] (layer bj_ua_phk_biokl_siedl_2022) | https://www.berlin.de/umweltatlas/klima/klimabewertung/2022/einleitung/ ; WFS https://gdi.berlin.de/services/wfs/ua_klimabewertung_2022 | dl-de-zero-2.0 |
| Lebensweltlich orientierte Raeume (LOR) 2021 [WFS] | https://daten.berlin.de/datensaetze/lebensweltlich-orientierte-raume-lor-01-01-2021-wfs-34c86848 | CC BY 3.0 DE - Amt für Statistik Berlin-Brandenburg |

## Use of AI

Claude (Anthropic) was used to write the code and draft the text. The author chose the question, datasets and method,
spot-checked the results and approved the final text and design.
