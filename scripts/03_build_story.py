"""Build the single-file, dependency-free data story story/index.html from data_out/.

No external scripts, fonts or map tiles: charts and the map are inline SVG generated here, so the page works offline,
can be archived as-is and is readable by screen readers (every chart has a text alternative and a data table).
"""
import csv
import html
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data_out"
# Public repository of this entry (set when the public repo exists; env BERLIN_REPO_URL overrides).
import os
REPO_URL = os.environ.get("BERLIN_REPO_URL", "https://github.com/Aadarsh-T/berlin-shade-story")
STORY = ROOT / "story"
STORY.mkdir(exist_ok=True)

S = json.load(open(OUT / "summary.json"))
heat = {r["phk_gesamt"]: r for r in csv.DictReader(open(OUT / "by_heat_class.csv"))}
inner = {r["phk_gesamt"]: r for r in csv.DictReader(open(OUT / "by_heat_class_inner_city.csv"))}
dist = list(csv.DictReader(open(OUT / "by_district.csv")))
areas = list(csv.DictReader(open(OUT / "by_planning_area.csv")))
years = [(int(r[""] if "" in r else list(r.values())[0]), int(r["trees"])) for r in csv.DictReader(open(OUT / "plantings_per_year.csv"))]
geo = json.load(open(OUT / "planning_areas.geojson"))

f = lambda x, d=0: f"{float(x):,.{d}f}"
esc = html.escape
CLASSES = [("sehr ungünstig", "very unfavourable"), ("ungünstig", "unfavourable"),
           ("weniger günstig", "less favourable"), ("günstig", "favourable")]
CITY = S["city_trees_per_km"]
res_total = S["blocks"]["residents_total"]
hot_res = sum(float(heat[c]["residents"]) for c in ("sehr ungünstig", "ungünstig"))
hot_65 = sum(float(heat[c]["residents_65plus"]) for c in ("sehr ungünstig", "ungünstig"))
hot_tpk = sum(float(heat[c]["trees_per_km"]) * float(heat[c]["perimeter_km"]) for c in ("sehr ungünstig", "ungünstig")) / \
    sum(float(heat[c]["perimeter_km"]) for c in ("sehr ungünstig", "ungünstig"))
gap_areas = [a for a in areas if float(a["shade_gap_65plus"] or 0) > 0]
gap_65 = sum(float(a["shade_gap_65plus"]) for a in gap_areas)


# ---------- chart 1: paired horizontal bars by heat class --------------------
def bars():
    W, row, left = 640, 64, 190
    mx = max(float(heat[c]["trees_per_km"]) for c, _ in CLASSES) * 1.15
    sc = lambda v: (W - left - 70) * v / mx
    out = [f'<svg viewBox="0 0 {W} {row*4+40}" role="img" aria-labelledby="c1t c1d" class="chart">',
           '<title id="c1t">Street trees per km of block edge, by bioclimatic rating</title>',
           '<desc id="c1d">' + "; ".join(
               f'{en}: {f(heat[c]["trees_per_km"])} trees per km, of which {f(heat[c]["recent_trees_per_km"],1)} planted since 2015'
               for c, en in CLASSES) + '</desc>']
    for i, (c, en) in enumerate(CLASSES):
        y = 20 + i * row
        t, r = float(heat[c]["trees_per_km"]), float(heat[c]["recent_trees_per_km"])
        out += [f'<text x="{left-10}" y="{y+18}" text-anchor="end" class="lbl">{esc(en)}</text>',
                f'<text x="{left-10}" y="{y+34}" text-anchor="end" class="sub">{esc(c)}</text>',
                f'<rect x="{left}" y="{y+4}" width="{sc(t):.1f}" height="20" class="b-all"/>',
                f'<text x="{left+sc(t)+6:.1f}" y="{y+19}" class="val">{f(t)} trees/km</text>',
                f'<rect x="{left}" y="{y+28}" width="{sc(r):.1f}" height="14" class="b-new"/>',
                f'<text x="{left+sc(r)+6:.1f}" y="{y+40}" class="val2">{f(r,1)} planted 2015+</text>']
    cx = left + sc(CITY)
    out += [f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="12" y2="{row*4+22}" class="ref"/>',
            f'<text x="{cx+4:.1f}" y="{row*4+36}" class="sub">city average {f(CITY)}</text></svg>']
    return "\n".join(out)


# ---------- chart 2: plantings per year ---------------------------------------
def timeline():
    ys = [(y, n) for y, n in years if 1950 <= y <= 2025]
    W, H, l, b = 640, 220, 50, 30
    mx = max(n for _, n in ys)
    bw = (W - l - 10) / len(ys)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="c2t c2d" class="chart">',
           '<title id="c2t">Surviving street trees by planting year, 1950-2025</title>',
           f'<desc id="c2d">Peak year {max(ys,key=lambda t:t[1])[0]} with {f(mx)} trees. '
           f'Trees planted 2015-2025: {f(sum(n for y,n in ys if y>=2015))}.</desc>']
    for k in range(0, int(mx) + 1, 2000):
        yy = H - b - (H - b - 10) * k / mx
        out.append(f'<line x1="{l}" x2="{W-10}" y1="{yy:.1f}" y2="{yy:.1f}" class="grid"/><text x="{l-6}" y="{yy+4:.1f}" text-anchor="end" class="sub">{f(k)}</text>')
    for i, (y, n) in enumerate(ys):
        h = (H - b - 10) * n / mx
        cls = "b-new" if y >= 2015 else "b-all"
        out.append(f'<rect x="{l+i*bw:.1f}" y="{H-b-h:.1f}" width="{bw*0.85:.1f}" height="{h:.1f}" class="{cls}"><title>{y}: {f(n)} trees</title></rect>')
        if y % 10 == 0:
            out.append(f'<text x="{l+i*bw:.1f}" y="{H-10}" class="sub">{y}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ---------- map: shade gap per planning area -----------------------------------
def svgmap():
    W, H = 640, 520
    xs, ys_ = [], []
    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys_.append(c[1])
        else:
            for k in c: walk(k)
    for ft in geo["features"]:
        walk(ft["geometry"]["coordinates"])
    k = math.cos(math.radians(52.5))
    x0, x1, y0, y1 = min(xs), max(xs), min(ys_), max(ys_)
    s = min((W - 20) / ((x1 - x0) * k), (H - 20) / (y1 - y0))
    P = lambda p: f"{10+(p[0]-x0)*k*s:.1f},{10+(y1-p[1])*s:.1f}"
    bins = [(0, "#f2f0f7", "none"), (1, "#cbc9e2", "1-249"), (250, "#9e9ac8", "250-499"),
            (500, "#756bb1", "500-999"), (1000, "#54278f", "1,000+")]
    def col(v):
        c = bins[0][1]
        for lo, cc, _ in bins:
            if v >= lo: c = cc
        return c
    out = [f'<svg viewBox="0 0 {W} {H+40}" role="img" aria-labelledby="m1t m1d" class="chart map">',
           '<title id="m1t">Map of Berlin planning areas: residents aged 65+ in heat-stressed blocks with below-average street-tree cover</title>',
           f'<desc id="m1d">{len(gap_areas)} of {len(geo["features"])} planning areas have a shade gap. The ten largest are listed in the table below the map.</desc>']
    for ft in geo["features"]:
        p = ft["properties"]
        v = float(p.get("shade_gap_65plus") or 0)
        g = ft["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        d = " ".join("M" + " L".join(P(pt) for pt in ring) + "Z" for poly in polys for ring in poly)
        tip = f'{p.get("plr_name")}: {f(v)} residents 65+ in a shade gap'
        out.append(f'<path d="{d}" fill="{col(v)}" class="area"><title>{esc(tip)}</title></path>')
    for i, (lo, c, lab) in enumerate(bins):
        out.append(f'<rect x="{20+i*110}" y="{H+8}" width="18" height="14" fill="{c}" stroke="#555"/><text x="{42+i*110}" y="{H+20}" class="sub">{lab if lo else "no gap"}</text>')
    out.append("</svg>")
    return "\n".join(out)


def table(rows, cols, cap, cls=""):
    h = [f'<table class="{cls}"><caption>{cap}</caption><thead><tr>' + "".join(f'<th scope="col">{c[0]}</th>' for c in cols) + "</tr></thead><tbody>"]
    for r in rows:
        h.append("<tr>" + "".join(f"<td>{c[1](r)}</td>" for c in cols) + "</tr>")
    return "".join(h) + "</tbody></table>"


top = gap_areas[:10]
dmin = min(dist, key=lambda d: float(d['trees_per_km_hot'])); dmax = max(dist, key=lambda d: float(d['trees_per_km_hot']))
rmin = min(dist, key=lambda d: float(d['recent_per_km_hot'])); rmax = max(dist, key=lambda d: float(d['recent_per_km_hot']))
_y = [(y, n) for y, n in years if 1950 <= y <= 2000]
heap = f(100 * sum(n for y, n in _y if y % 5 == 0) / sum(n for _, n in _y))
t_top = table(top, [("Planning area", lambda r: esc(r["plr_name"])), ("District", lambda r: esc(r.get("bez", ""))),
                    ("Residents 65+ in hot blocks", lambda r: f(r["residents_65plus_hot"])),
                    ("Street trees / km (hot blocks)", lambda r: f(r["trees_per_km_hot"])),
                    ("Planted 2015+ / km", lambda r: f(r["recent_per_km_hot"], 1))],
              "Ten planning areas with the largest shade gap (city average: %s trees/km)" % f(CITY))
t_dist = table(sorted(dist, key=lambda r: -float(r["residents_hot"])),
               [("District", lambda r: esc(r["bez"][5:])), ("Residents in hot blocks", lambda r: f(r["residents_hot"])),
                ("Share", lambda r: f(100 * float(r["share_hot"])) + " %"),
                ("Street trees / km (hot blocks)", lambda r: f(r["trees_per_km_hot"])),
                ("Planted 2015+ / km (hot blocks)", lambda r: f(r["recent_per_km_hot"], 1))],
               "Districts: heat exposure and street trees around heat-stressed blocks")
t_all = table(areas, [("Planning area", lambda r: esc(r["plr_name"])), ("District", lambda r: esc(r["bez"][5:])), ("ID", lambda r: r["plr_id"]),
                      ("Residents", lambda r: f(r["residents"])), ("In hot blocks", lambda r: f(r["residents_hot"])),
                      ("65+ in hot blocks", lambda r: f(r["residents_65plus_hot"])),
                      ("Trees/km hot", lambda r: f(r["trees_per_km_hot"]) if r["trees_per_km_hot"] else "-"),
                      ("2015+/km hot", lambda r: f(r["recent_per_km_hot"], 1) if r["recent_per_km_hot"] else "-")],
              "All planning areas (sorted by shade gap)", "all")

inner_note = (f'Inside the inner city alone (similar dense street grid) the pattern holds: '
              f'{f(inner["ungünstig"]["trees_per_km"])} trees/km around unfavourable blocks vs '
              f'{f(inner["weniger günstig"]["trees_per_km"])} around less favourable ones.')

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shade where it is needed?</title>
<meta name="description" content="Berlin's 434,765 street trees compared with heat-stressed residential blocks and their older residents.">
<style>
:root{{--bg:#fdfdfc;--fg:#1d1d1f;--mut:#555;--line:#ddd;--all:#3b6e8f;--new:#c06c00;--acc:#54278f;--card:#f3f4f6}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#16181b;--fg:#ececec;--mut:#b3b3b3;--line:#3a3d42;--all:#7fb3d5;--new:#ffb347;--acc:#c5b3ff;--card:#22252a}}}}
body{{background:var(--bg);color:var(--fg);font:17px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0}}
main{{max-width:760px;margin:0 auto;padding:24px 16px 64px}}
h1{{font-size:2rem;line-height:1.2;margin:.2em 0}} h2{{margin-top:2.2em;font-size:1.35rem}}
.lead{{font-size:1.15rem;color:var(--mut)}} a{{color:var(--acc)}} a:focus,summary:focus{{outline:3px solid var(--new);outline-offset:2px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:24px 0}}
.kpi{{background:var(--card);border-radius:10px;padding:12px 14px}} .kpi b{{display:block;font-size:1.6rem}} .kpi span{{font-size:.9rem;color:var(--mut)}}
.chart{{width:100%;height:auto;margin:8px 0}} .chart text{{fill:var(--fg);font-size:13px}} .chart .sub{{fill:var(--mut);font-size:11.5px}}
.chart .lbl{{font-weight:600}} .val{{font-weight:600}} .val2{{fill:var(--mut)}}
.b-all{{fill:var(--all)}} .b-new{{fill:var(--new)}} .ref{{stroke:var(--fg);stroke-dasharray:4 3}} .grid{{stroke:var(--line)}}
.map .area{{stroke:#777;stroke-width:.4}} .map .area:hover{{stroke:var(--fg);stroke-width:1.5}}
.legend{{font-size:.9rem;color:var(--mut)}} .sw{{display:inline-block;width:12px;height:12px;vertical-align:-1px;margin:0 4px 0 10px}}
table{{border-collapse:collapse;width:100%;font-size:.9rem;margin:12px 0}} caption{{text-align:left;font-weight:600;padding:6px 0}}
th,td{{border-bottom:1px solid var(--line);padding:6px 4px;text-align:right}} th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){{text-align:left}}
.scroll{{overflow-x:auto}} details{{margin:16px 0}} summary{{cursor:pointer;font-weight:600}} input{{font:inherit;padding:4px 8px;border:1px solid var(--mut);border-radius:6px;background:var(--bg);color:var(--fg)}} input:focus{{outline:3px solid var(--new)}}
.note{{background:var(--card);border-left:4px solid var(--new);padding:10px 14px;border-radius:6px}}
@media print{{svg,tr,.kpis,.kpi,.note{{break-inside:avoid}} h2{{break-after:avoid}} .map{{break-before:page}}}}
footer{{margin-top:48px;font-size:.85rem;color:var(--mut)}}
</style></head><body><main>
<p class="legend">Berlin Open Data story &middot; data as published on daten.berlin.de / Geoportal Berlin, retrieved December 2026</p>
<h1>Shade where it is needed?</h1>
<p class="lead">Berlin's {f(S['trees']['trees_with_geometry'])} street trees, compared block by block with where the city is hottest
and where its older residents live.</p>
<p lang="de" class="lead"><small>Kurzfassung: Wo Berlin am heißesten ist und ältere Menschen wohnen, stehen schon mehr Straßenbäume, und dort wird mehr nachgepflanzt. Aber in {len(gap_areas)} von {len(geo['features'])} Planungsräumen fehlt Schatten: dort leben rund {round(gap_65/1000):,}.000 Ältere (65+) in Hitzeblöcken mit unterdurchschnittlich vielen Straßenbäumen.</small></p>

<div class="kpis">
<div class="kpi"><b>{f(hot_res/1e6,2)} m</b><span>residents ({f(100*hot_res/res_total)} %) live in blocks rated bioclimatically <i>unfavourable</i> or <i>very unfavourable</i></span></div>
<div class="kpi"><b>{f(hot_65)}</b><span>of them are aged 65 or older, the group most at risk in heatwaves</span></div>
<div class="kpi"><b>{f(hot_tpk)}</b><span>street trees per km of block edge around these hot blocks (city: {f(CITY)})</span></div>
<div class="kpi"><b>{f(gap_65)}</b><span>older residents live in hot blocks whose streets have fewer trees than the city average</span></div>
</div>

<h2>1. The good news: new trees already follow the heat</h2>
<p>For every residential block we counted the street trees within {S['params']['buffer_m']} m of its edge and divided by the length of that edge.
The heat rating comes from the Umweltatlas city climate model (Planungshinweise Stadtklima 2022): each residential block is rated <i>favourable</i> to <i>very unfavourable</i> from its modelled felt temperature at 2 pm (PET) and its air temperature at 4 am on a clear summer day, so it captures both hot afternoons and nights that do not cool down.</p>
<p>Blocks rated <i>unfavourable</i> by the Umweltatlas climate model have <b>more</b> street trees per km than cooler blocks, and they received
<b>1.5 to 3 times as many new trees per km since 2015</b>. This is not just new housing estates: leaving out blocks where most
trees are new, hot blocks still received about 1.5 times the new planting of <i>less favourable</i> blocks. Street planting is not ignoring the hot inner city.</p>
<p class="legend"><span class="sw" style="background:var(--all)"></span>all street trees <span class="sw" style="background:var(--new)"></span>planted 2015 or later</p>
{bars()}
<p class="note">{inner_note} Cooler blocks are mostly in the outskirts, where shade comes from gardens and parks that the street-tree
register does not cover; so this chart compares street shade only.</p>

<h2>2. The average hides the gaps</h2>
<p>Around heat-stressed blocks, the density of street trees ranges from {f(dmin['trees_per_km_hot'])} per km ({esc(dmin['bez'][5:])}) to
{f(dmax['trees_per_km_hot'])} ({esc(dmax['bez'][5:])}), and new planting since 2015 from {f(rmin['recent_per_km_hot'],1)} ({esc(rmin['bez'][5:])}) to
{f(rmax['recent_per_km_hot'],1)} trees per km ({esc(rmax['bez'][5:])}).</p>
<div class="scroll">{t_dist}</div>

<h2>3. Where older residents sit in a shade gap</h2>
<p>We define a <b>shade gap</b> as residents aged 65+ who live in a heat-stressed block (<i>unfavourable</i> or <i>very unfavourable</i>)
in a planning area where those hot blocks have fewer street trees per km than the city average ({f(CITY)}). This is where a new street tree
cools the most vulnerable people. {len(gap_areas)} of Berlin's {len(geo['features'])} planning areas have one.</p>
{svgmap()}
<div class="scroll">{t_top}</div>
<details id="alld"><summary>Show all {len(areas)} planning areas with residents</summary><p><label for="q">Find your neighbourhood: </label><input id="q" type="search" placeholder="e.g. Neukölln, Mehringplatz, 0110" autocomplete="off"> <span id="qn" aria-live="polite"></span></p><div class="scroll">{t_all}</div></details>

<h2>4. When were today's trees planted?</h2>
<p>Surviving street trees by planting year. Orange bars are 2015 and later. {f(S['trees']['trees_old'])} street trees are already 80 years or older
and will need replacing in the coming decades, which is a chance to put the replacements where the shade gap is.</p>
<p class="note">Data note: the spikes at round years (1950, 1955, 1960 ...) show that many planting years are estimates: {heap} % of the trees planted 1950-2000 carry a year ending in 0 or 5, where 20 % would be expected. Read year-level trends in 5-year steps.</p>
{timeline()}

<h2>What this means for Berlin</h2>
<ul>
<li>Use the shade-gap list as a short list for the next planting rounds and for the Hitzeaktionsplan: these are hot blocks with many older residents and thin street shade.</li>
<li>Where streets are too narrow for trees, the same list points to where other cooling (shade sails, cool rooms, drinking fountains) matters most.</li>
<li>Repeat this check every year: all inputs are open and the scripts re-run in a few minutes.</li>
</ul>

<h2>Method and sources</h2>
<p>Residents and age groups per block (Einwohnerdichte 2025, Amt f&uuml;r Statistik Berlin-Brandenburg) were joined by block key to the Umweltatlas bioclimatic overall rating of
settlement areas (day and night, 2022). Street trees (Baumbestand, street trees, {f(S['trees']['trees_downloaded'])} records) were counted inside a
{S['params']['buffer_m']} m buffer around each inhabited block ({f(S['blocks']['blocks_with_residents'])} blocks, {f(res_total)} residents) and divided by the block perimeter.
A tree between two blocks counts for both. "Recent" = planting year {S['params']['recent_from']}+; "old" = age {S['params']['old_age']}+ years.
Blocks were assigned to LOR planning areas (2021) by an interior point. Sensitivity: with a 30 m or 100 m buffer instead of 50 m the absolute numbers change but the ranking of the four heat classes stays the same (data_out/sensitivity_buffer.csv). Limits: the tree register covers street trees only (not park or private trees);
the climate rating is a model for a typical summer day; tree crown size is not used.</p>
<p>Data (all via daten.berlin.de / Geoportal Berlin WFS, retrieved 21 Dec 2026):
<a href="https://daten.berlin.de/datensaetze/baumbestand-berlin-wfs-48ad3a23">Baumbestand Berlin [WFS]</a> (street trees; Senatsverwaltung f&uuml;r Mobilit&auml;t, Verkehr, Klimaschutz und Umwelt; dl-de-zero-2.0);
<a href="https://daten.berlin.de/datensaetze/einwohnerdichte-2025-umweltatlas-wfs-b2654f6b">Einwohnerdichte 2025 (Umweltatlas) [WFS]</a> (CC BY 3.0 DE; "Amt f&uuml;r Statistik Berlin-Brandenburg / Einwohnerdichte 2025 (Umweltatlas)");
<a href="https://www.berlin.de/umweltatlas/klima/klimabewertung/2022/einleitung/">Klimabewertungskarten 2022 (Umweltatlas) [WFS]</a> (bioclimatic overall rating of settlement areas, layer bj_ua_phk_biokl_siedl_2022; dl-de-zero-2.0);
<a href="https://daten.berlin.de/datensaetze/lebensweltlich-orientierte-raume-lor-01-01-2021-wfs-34c86848">Lebensweltlich orientierte R&auml;ume (LOR) 2021 [WFS]</a> (CC BY 3.0 DE; Amt f&uuml;r Statistik Berlin-Brandenburg). Tools: Python (geopandas, pandas, shapely), headless Chromium for screenshots.
AI: Claude (Anthropic) was used to write code and draft text; the question, data choice and method were decided by the author, who spot-checked figures against the raw data and approved the final text and design;
all figures are computed by the published scripts.</p>
<footer>Text and graphics: CC BY 4.0. Code: MIT. Source code and re-run instructions: <a href="{REPO_URL}">{REPO_URL}</a></footer>
</main>
<script>
// Filter the planning-area table (name, ID). Works with keyboard and screen readers; the page is fully readable without JS.
(function(){{var q=document.getElementById('q'),n=document.getElementById('qn'),rows=document.querySelectorAll('table.all tbody tr');
q.addEventListener('input',function(){{var v=q.value.trim().toLowerCase(),k=0;rows.forEach(function(r){{var m=!v||r.textContent.toLowerCase().indexOf(v)>=0;r.hidden=!m;if(m)k++;}});n.textContent=v?k+' matching areas':'';}});}})();
</script></body></html>"""
(STORY / "index.html").write_text(page, encoding="utf-8")
print("wrote", STORY / "index.html", len(page) // 1024, "KB")
