#!/usr/bin/env bash
# Download raw open data from Berlin's GDI (Geodateninfrastruktur) WFS services. Re-runnable.
set -euo pipefail
cd "$(dirname "$0")/../data_raw"
W=https://gdi.berlin.de/services/wfs
# Street trees (Baumbestand Berlin - Strassenbaeume), only the fields we use, in pages of 50,000
for start in 0 50000 100000 150000 200000 250000 300000 350000 400000; do
  f=strassenbaeume_$start.json
  [ -s "$f" ] || curl -sf --retry 3 -o "$f" "$W/baumbestand?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=baumbestand:strassenbaeume&OUTPUTFORMAT=application/json&COUNT=50000&STARTINDEX=$start&SORTBY=gisid&PROPERTYNAME=gisid,pflanzjahr,standalter,gattung,bezirk,geom"
done
# LOR Planungsraeume 2021 (542 planning areas)
[ -s lor_plr_2021.json ] || curl -sf -o lor_plr_2021.json "$W/lor_2021?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=lor_2021:a_lor_plr_2021&OUTPUTFORMAT=application/json"
# Umweltatlas: bioclimatic overall rating (day+night) of settlement blocks and of traffic areas, 2022
for t in bj_ua_phk_biokl_siedl_2022 bi_ua_phk_biokl_str_2022; do
  [ -s $t.json ] || curl -sf -o $t.json "$W/ua_klimabewertung_2022?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=ua_klimabewertung_2022:$t&OUTPUTFORMAT=application/json"
done
# Umweltatlas: residents per block with age bands (Einwohnerdichte 2025)
[ -s ua_einwohnerdichte_2025.json ] || curl -sf -o ua_einwohnerdichte_2025.json "$W/ua_einwohnerdichte_2025?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=ua_einwohnerdichte_2025:ua_einwohnerdichte_2025&OUTPUTFORMAT=application/json"
echo done
