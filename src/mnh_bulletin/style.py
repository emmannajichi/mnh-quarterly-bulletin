"""The bulletin's look: a public-health agency's quarterly report, in a deep government blue.

What I wanted: a front page like the ones WHO and the big agencies use, a title and a
relatable photo with no data on it; a palette that says "Rwandan government agency"; high
contrast, charts that stand out, and clear type. So:

- One lead colour, a deep blue (#0B4A75), for the cover band, headings, section numbers and the
  rules above key figures. White on it is 9.6 to 1, well past the 4.5 that small text needs.
- One chart blue (#0A7DC1) marks this quarter in every chart, grey marks the quarter before, and
  black marks the one thing to look at. At 4.4 to 1 the chart blue passes the 3 to 1 that marks
  need. Status (above or below the lines, counted or not) is said in words, never by colour:
  health readers already read red, amber and green as ratings.
- The flag's three colours appear once, as a stripe under the cover band, and the flag's yellow
  marks the quarter on the cover and the "Before you use these figures" box. No sun, no coat of
  arms, no ministry name and no logo, so the page can't pass for an official publication; the
  prototype line stays on the cover and on every printed page.
- Two typefaces from one family, both inside the page (see assets/README.md), so every reader sees
  the same type. Source Serif 4 sets the running text, as the World Bank's and the IMF's flagship
  reports set theirs in a serif; Source Sans 3 sets headings, tables, charts and notes, because its
  figures stay clear at small sizes. My first version used one sans for
  everything; the pages looked off to me, and the font was part of it.

Four rules hold the pages together, taken from how those reports are laid out:

1. One thing leads. The quarter's verdict and its four figures sit on the cover's blue at the top of
   the first page, and nothing else on the page is as strong.
2. Every section opens with a sentence that says what it shows, larger than the text and in the serif.
3. A note sits beside what it explains: how to read a chart is next to the chart, and a warning about
   some rows of a table is on those rows.
4. White space goes to the margins, not into holes in the middle of a page.

The same page has three layouts. On a desktop it is a web page: the cover is a wide banner, photo on
the right, and the text runs in a 580-pixel main column with a 270-pixel side column, each side cell
level with what it explains. Under 820 pixels it is one column, and each side note drops under what it
belongs to. On paper it is A4: the cover fills the first page edge to edge, and the main and side
columns are 116 and 50 mm wide. Sizes are set per medium, in pixels for screens and in points and
millimetres for paper, so print is never a scaled-down screen.

Charts are drawn twice in bulletin.py, at the print width of their column and at a phone's, so
their labels aren't shrunk below reading size. A chart may grow on a wider screen, but never by
more than 40%, so its labels never outgrow the text.

The @page rules live in bulletin.py, because the running head and footer say which quarter and
which data the page was built from.
"""

from __future__ import annotations

import base64
from importlib.resources import files

ASSETS = files("mnh_bulletin") / "assets"


def embedded(name: str) -> str:
    """One of the package's assets as base64 text, for a data: URL inside the page."""
    return base64.b64encode((ASSETS / name).read_bytes()).decode("ascii")


def photo(name: str) -> str:
    """A JPEG from the package's assets as a data: URL, so the page carries it."""
    return f"data:image/jpeg;base64,{embedded(name)}"


# The fonts go inside the page, so they are there offline and over a weak connection. They cost about
# 106 KB of the page's weight; each file holds every weight I use.
FONT_FACE = "".join(
    f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weights};"
    f"src:url(data:font/woff2;base64,{embedded(name)}) format('woff2')}}"
    for family, weights, name in (
        ("Source Sans 3", "200 900", "source-sans-3-latin.woff2"),
        ("Source Serif 4", "400 700", "source-serif-4-latin.woff2"),
    )
)

# Colours and sizes, set once. The sizes here are the desktop screen's; the phone and print
# blocks below reset them.
ROOT = """
:root{--lead:#0B4A75;--focus:#0A7DC1;--ink:#111111;--g6:#4A535A;--g5:#5C666E;--g4:#8A949C;--g3:#C3CAD0;
--g2:#D5DBDF;--g1:#EEF1F3;--grid:#E4E8EB;--tint:#E6EFF6;--paper:#fff;
--flag-blue:#00A3E0;--flag-yellow:#FAD201;--flag-green:#20603D;
--serif:'Source Serif 4',Georgia,serif;--sans:'Source Sans 3',Arial,sans-serif;
--main:580px;--side:270px;--gap:44px;--row:40px;--stack:14px;--rule:2px;--hair:1px;
--t-body:17px;--t-lead:21px;--t-verdict:25px;--t-small:14.5px;--t-tiny:13px;--t-table:15.5px;--t-h2:36px;
--t-h3:19px;--t-fn:14px;--t-key:40px}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;background:var(--paper)}
body{margin:0;color:var(--ink);font:400 var(--t-body)/1.5 var(--sans);
-webkit-font-smoothing:antialiased}
h1,h2,h3,p,ul,ol,dl,dd,figure{margin:0}
ul,ol{padding:0}
b,strong{font-weight:700}
a{color:var(--lead);text-decoration-thickness:1px;text-underline-offset:2px}
a:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""

# The cover, as a desktop banner: the title band on the left, lined up with the text column
# below it, and the photo on the right. At 1,280 pixels the photo's box has almost the photo's
# own shape, so little is cropped.
COVER = """
.cover{display:grid;grid-template-columns:1fr 1fr;grid-template-areas:"band photo" "stripe stripe" "proto proto"}
.cover .photo{grid-area:photo;height:clamp(360px,38vw,520px);background:#C9CFD3;overflow:hidden}
.cover .photo img{display:block;width:100%;height:100%;object-fit:cover;object-position:50% 45%}
.cover .band{grid-area:band;display:flex;flex-direction:column;background:var(--lead);color:#fff;
padding:48px 40px 36px max(24px,calc(100% - 447px))}
.cover .kick{font-size:18px;font-weight:600;line-height:1.2}
.cover h1{font-size:clamp(40px,4.6vw,60px);line-height:1.02;font-weight:800;letter-spacing:-.01em;margin-top:14px}
.cover .when{margin-top:auto;padding-top:28px}
.cover .qtr{font-size:26px;font-weight:700;line-height:1.2;color:var(--flag-yellow)}
.cover .iss{font-size:16px;line-height:1.3;margin-top:4px}
.cover .stripe{grid-area:stripe}
.cover .stripe i{display:block;height:10px;background:var(--flag-blue)}
.cover .stripe i+i{height:5px;background:var(--flag-yellow)}
.cover .stripe i+i+i{background:var(--flag-green)}
.cover .proto{grid-area:proto;font-size:14px;line-height:1.4;color:var(--g6);padding:14px max(24px,calc(50% - 447px))}
"""

# Each section is a grid of rows. A row is a main cell (.m) with a side cell (.sd) level with it, two
# equal cells (.pair), or anything else, which spans the page.
LAYOUT = """
.doc{padding:0 24px 80px}
.sec{display:grid;grid-template-columns:minmax(0,var(--main)) var(--side);column-gap:var(--gap);row-gap:var(--row);
align-items:start;max-width:calc(var(--main) + var(--gap) + var(--side));margin:0 auto;padding-top:60px}
.sec+.sec{margin-top:20px}
.sec>*{grid-column:1/-1;min-width:0}
.sec>.m{grid-column:1}
.sec>.sd{grid-column:2}
.m>*+*,.sd>*+*,.span>*+*,.pair>div>*+*{margin-top:var(--stack)}
.sd>.toc{margin-top:28px}
.opener{border-bottom:3px solid var(--lead);padding-bottom:12px;display:flex;flex-wrap:wrap;align-items:baseline;
gap:4px 20px}
.opener h2,.sec>h2{font-size:var(--t-h2);line-height:1.05;font-weight:800;color:var(--lead);letter-spacing:-.01em}
.sec>h2{border-bottom:3px solid var(--lead);padding-bottom:12px}
.opener .no{display:inline-block;min-width:1.05em;font-weight:300}
.opener .sub{font-size:var(--t-table);color:var(--g6);margin-left:auto}
.sec>h3{font-size:var(--t-h3);line-height:1.25;font-weight:700;margin-bottom:calc(var(--row) * -.5)}
.lead{font:400 var(--t-lead)/1.42 var(--serif)}
.sec>.lead{max-width:none;margin-top:calc(var(--row) * -.35)}
.glance{background:var(--lead);color:#fff;padding:28px 32px 28px;margin-top:calc(var(--row) * -.35)}
.sec .verdict,.sec .lead{text-wrap:balance}
.verdict{font:600 var(--t-verdict)/1.34 var(--serif)}
.sec .glance .verdict{max-width:none}
.keys{list-style:none;display:grid;grid-template-columns:repeat(4,1fr);column-gap:24px;margin-top:24px}
.keys li{border-top:var(--rule) solid var(--flag-yellow);padding-top:10px}
.keys span{display:block}
.keys .n{font-size:var(--t-key);font-weight:700;line-height:1;letter-spacing:-.015em;font-variant-numeric:tabular-nums}
.keys .l{font-size:var(--t-small);font-weight:600;line-height:1.3;margin-top:7px}
.keys .c{font-size:var(--t-tiny);line-height:1.35;color:#D3E2ED;margin-top:4px}
.pair{display:grid;grid-template-columns:1fr 1fr;column-gap:var(--gap);align-items:start}
.pair>*{min-width:0}
.pair .note{margin-top:8px}
.pair th[scope=row],.bars th[scope=row]{white-space:nowrap}
.sec p,.sec li{max-width:72ch;text-wrap:pretty}
.sec .note,.sec .src{max-width:none}
.sd,.note{font-size:var(--t-small);line-height:1.45;color:var(--g6)}
.sd .nh{font-weight:700;color:var(--ink)}
.reading p+p{margin-top:6px}
.figs{border-top:var(--rule) solid var(--lead);padding-top:8px}
.figs .n{font-size:var(--t-key);font-weight:700;line-height:1.1;color:var(--ink);font-variant-numeric:tabular-nums;
letter-spacing:-.01em}
.figs .l{font-size:var(--t-small);line-height:1.3;color:var(--g6);margin-top:2px}
.findings{list-style:none;display:grid;gap:26px}
.findings li{border-top:var(--hair) solid var(--g4);padding-top:12px}
.findings h3{font-size:var(--t-h3);line-height:1.22;font-weight:700;color:var(--lead)}
.findings p{font:400 var(--t-body)/1.5 var(--serif);margin-top:6px}
.caveats{background:var(--g1);border-top:5px solid var(--flag-yellow);padding:16px 20px 18px;color:var(--ink)}
.caveats h2{font-size:var(--t-h3);font-weight:700;line-height:1.22}
.caveats ul{list-style:none;margin-top:8px}
.caveats li{font-size:var(--t-small);line-height:1.45}
.caveats li+li{margin-top:8px}
.toc{border-top:var(--rule) solid var(--lead);padding-top:12px}
.toc-title{color:var(--ink);font-size:var(--t-h3);font-weight:700;line-height:1.22}
.toc ol{list-style:none;margin-top:10px;display:grid;gap:10px}
.toc li{font-size:var(--t-small);line-height:1.3;font-weight:600}
.toc a{color:var(--ink)}
.toc .state{display:block;font-size:var(--t-tiny);font-weight:400;color:var(--g6);margin-top:2px}
.gaps{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.gap{border-top:var(--rule) dashed var(--g4);padding:10px 0 0}
.gap .gap-title{font-weight:700;line-height:1.3}
.gap p{font-size:var(--t-small);line-height:1.45}
.gap p+p{margin-top:6px}
.gap .state{color:var(--g6)}
.k{font-weight:600}
.notes{columns:2;column-gap:var(--gap);list-style:none;padding:0;font:400 var(--t-body)/1.5 var(--serif)}
.notes li{break-inside:avoid;position:relative;padding-left:1.1em}
.notes li::before{content:'';position:absolute;left:0;top:.58em;width:.34em;height:.34em;border-radius:50%;
background:var(--focus)}
.notes li+li{margin-top:9px}
.colophon{display:grid;grid-template-columns:1fr 1.7fr .9fr;column-gap:var(--gap);
border-top:var(--rule) solid var(--lead);padding-top:12px;font-size:var(--t-small);line-height:1.45;color:var(--g6)}
.colophon .nh{font-weight:700;color:var(--ink)}
.colophon p+p{margin-top:4px}
"""

# Figures and tables share one anatomy: a number in blue, a title in black that names the
# measure, then the chart or table, then notes and the source in grey.
FIGURES = """
figcaption .fn,caption .fn{display:block;font-size:var(--t-fn);font-weight:700;line-height:1.3;color:var(--lead)}
figcaption .t,caption .t{display:block;font-size:var(--t-h3);font-weight:700;line-height:1.3;margin-top:2px;
color:var(--ink)}
.fig>.chart,.fig>.legend,.fig>.panels{margin-top:10px}
.fig>.note,.fig>.src,.src{margin-top:8px}
.src{font-size:var(--t-tiny);line-height:1.35;color:var(--g6)}
.legend{list-style:none;display:flex;flex-wrap:wrap;gap:4px 20px;font-size:var(--t-small);line-height:1.3}
.legend li{display:flex;align-items:center;gap:8px;max-width:none}
.panels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px 24px}
.panel{display:flex;flex-direction:column}
.panel>.chart{margin-top:auto}
.panel-title{font-weight:700;font-size:var(--t-small);line-height:1.3;margin-bottom:6px}
.fig>.explain{margin-top:10px;columns:2;column-gap:32px;font-size:var(--t-small);line-height:1.45;color:var(--g6)}
.explain p{break-inside:avoid;max-width:none}
.explain p+p{margin-top:8px}
.chart{display:block;width:100%;height:auto;overflow:visible}
.chart.key{display:inline-block;width:auto;flex:none}
.wide{display:block}.narrow{display:none}
.chart text{font-family:'Source Sans 3',Arial,sans-serif;fill:var(--ink)}
.chart .tick{font-size:11.5px;fill:var(--g6)}
.chart .lab{font-size:12.5px;font-weight:600}
.chart .strong{font-weight:700}
.chart .val{font-size:13px;font-weight:700}
.chart .lab-small{font-size:11.5px;fill:var(--g6)}
.chart .lab-small.strong{fill:var(--ink)}
.chart .lab-q{font-size:12px;font-weight:600}
.chart .g-minor{stroke:#F1F3F5;stroke-width:1}
.chart .g-major{stroke:var(--grid);stroke-width:1}
.chart .rule-strong{stroke:var(--ink);stroke-width:1.25}
.chart .whisker{stroke:var(--focus);stroke-width:2}
.chart .dot{fill:var(--focus);stroke:var(--paper);stroke-width:1.5}
.chart .prev{fill:var(--paper);stroke:var(--g4);stroke-width:2}
.chart .line{fill:none;stroke:var(--focus);stroke-width:2;stroke-linejoin:round}
.chart .band{fill:var(--focus);fill-opacity:.16}
.chart .alert{fill:none;stroke:var(--g4);stroke-width:1.5;stroke-dasharray:5 4}
.chart .action{fill:none;stroke:var(--g5);stroke-width:1.5}
.chart .centre{stroke:var(--ink);stroke-width:1.25}
.chart .this-q{fill:var(--tint)}
.chart .hatch-line{stroke:var(--g3);stroke-width:1.2}
.chart .missing{fill:none;stroke:var(--g6);stroke-width:1.2;stroke-dasharray:3 3}
.chart .label-bg{fill:var(--paper)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:var(--t-table);line-height:1.35;font-variant-numeric:tabular-nums}
caption{caption-side:top;text-align:left;padding-bottom:8px}
th,td{padding:7px 0 7px 14px;border-bottom:var(--hair) solid var(--g2);text-align:left;vertical-align:top}
th:first-child,td:first-child{padding-left:0}
thead th{font-weight:600;line-height:1.3;border-bottom:var(--rule) solid var(--ink);vertical-align:bottom}
tbody th{font-weight:400}
.num{text-align:right;white-space:nowrap}
thead th.num{white-space:normal}
tr.total th,tr.total td{font-weight:700;border-bottom:var(--rule) solid var(--ink)}
tr.close td{padding:9px 0 6px;font-size:var(--t-tiny);color:var(--g6);border-bottom:0}
tr.tie td:first-child{position:relative}
tr.tie td:first-child::before{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--g3)}
.fname{display:block;font-weight:600}
.fmeta{display:none;font-size:var(--t-tiny);color:var(--g6)}
.barcell{width:30%;vertical-align:middle}
.bar{display:block;height:9px;background:var(--focus);min-width:2px}
td.deliv,th.deliv{width:27%}
.dv-row{display:flex;align-items:center;gap:10px}
.dv{min-width:3.3em;text-align:right}
.track{flex:1}
th.prev-rank{width:6em;white-space:normal}
table.bars .barcell{width:45%}
"""

# Phones and tablets held upright: one column, capped at 640 pixels so lines stay under about
# 75 characters. Under 470 pixels the charts switch to their phone drawings, and the three key
# figures stack.
PHONE = """
@media screen and (max-width:820px){
:root{--t-body:16.5px;--t-lead:18.5px;--t-verdict:20.5px;--t-small:14.5px;--t-tiny:13px;--t-table:14.5px;--t-h2:28px;
--t-h3:18px;--t-fn:13px;--t-key:32px;--row:30px;--stack:12px}
.cover{grid-template-columns:1fr;grid-template-areas:"photo" "band" "stripe" "proto"}
.cover .photo{height:auto;aspect-ratio:1240/947}
.cover .band{padding:22px max(16px,calc(50% - 320px)) 20px}
.cover .kick{font-size:15px}
.cover h1{font-size:clamp(32px,10vw,44px);margin-top:8px}
.cover .when{padding-top:32px}
.cover .qtr{font-size:21px}
.cover .iss{font-size:14px;margin-top:2px}
.cover .proto{font-size:12.5px;padding:12px max(16px,calc(50% - 320px)) 16px}
.doc{padding:0 16px 48px}
.sec{display:block;max-width:640px;padding-top:36px}
.sec>*+*,.sec>.lead,.glance{margin-top:22px}
.sec>*+*.m,.sec>*+*.span,.sec>*+*.pair,.sec>*+*.toc,.sec>h3{margin-top:32px;margin-bottom:0}
.sec+.sec{margin-top:16px}
.opener .sub{margin-left:0;width:100%}
.glance{margin-left:-16px;margin-right:-16px;padding:22px 16px 24px}
.keys{grid-template-columns:1fr 1fr;gap:20px 18px;margin-top:20px}
.findings{gap:20px}
.pair{display:block}
.pair>*+*{margin-top:32px}
.notes{columns:1}
.colophon{display:block}
.colophon>*+*{margin-top:14px}
.col{display:none}
.fmeta{display:block}
.panels{grid-template-columns:repeat(2,minmax(0,1fr))}
.fig>.explain{columns:1}
.explain p{max-width:68ch}
.gaps{grid-template-columns:1fr;gap:20px}
.barcell{display:none}
.barcell.keep{display:table-cell;width:35%}
.track{display:none}
td.deliv,th.deliv{width:auto;text-align:right}
.dv-row{justify-content:flex-end}
.dv{min-width:0}
th,td{padding:6px 0 6px 10px}
#top10 table{font-size:13.5px}
#top10 .fmeta{font-size:12px}
#top10 td:first-child{width:26px}
th.prev-rank{width:62px}
}
@media screen and (max-width:469px){
.wide{display:none}.narrow{display:block}
.pct{display:block}
.panels{grid-template-columns:1fr}
}
"""

# Paper: A4 pages with 18 mm side margins, so the two columns are 116 and 50 mm with 8 mm
# between them. The cover runs to the paper's edge,
# as a printer's cover would; an office printer will leave a thin white border.
PRINT = """
@media print{
:root{--main:116mm;--side:50mm;--gap:8mm;--row:6.5mm;--stack:2.6mm;--rule:.5mm;--hair:.2mm;
--t-body:10pt;--t-lead:12pt;--t-verdict:15pt;--t-small:8.2pt;--t-tiny:7.5pt;--t-table:9pt;--t-h2:25pt;
--t-h3:11pt;--t-fn:8.2pt;--t-key:26pt}
html{background:none}
.cover{page:cover;display:flex;flex-direction:column;width:210mm;height:297mm;break-after:page}
.cover .photo{flex:0 0 160mm;height:auto}
.cover .band{flex:1 1 auto;padding:12mm 18mm 10mm}
.cover .kick{font-size:14pt}
.cover h1{font-size:50pt;margin-top:3.5mm;max-width:170mm}
.cover .when{padding-top:0}
.cover .qtr{font-size:21pt}
.cover .iss{font-size:12pt;margin-top:1mm}
.cover .stripe{flex:none}
.cover .stripe i{height:4mm}
.cover .stripe i+i{height:2mm}
.cover .proto{flex:none;font-size:9pt;line-height:1.35;padding:3.5mm 18mm 4.5mm}
.doc{padding:0}
.sec{max-width:none;padding-top:0}
.sec+.sec{margin-top:9mm}
.sec.new-page{break-before:page;margin-top:0}
.opener,.sec>h2{border-bottom-width:0;padding-bottom:0}
.glance{padding:6mm 7mm 6.5mm}
.keys{column-gap:6mm;margin-top:5mm}
.keys li{padding-top:2mm}
.keys .l{margin-top:1.4mm}
.keys .c{margin-top:.8mm}
.findings{gap:5.5mm}
.findings li{padding-top:2.2mm}
.findings p{margin-top:1mm;line-height:1.45}
.caveats{border-top-width:1.2mm;padding:3mm 3.6mm 3.4mm}
.caveats ul{margin-top:1.6mm}
.caveats li+li{margin-top:1.6mm}
.toc{padding-top:2.2mm}
.toc ol{margin-top:1.8mm;gap:2.2mm}
.sd>.toc{margin-top:7mm}
#notes h2{font-size:17pt;margin-bottom:-3.5mm}
.notes{font-size:9.2pt}
.notes li+li{margin-top:1.7mm}
.colophon{padding-top:2.2mm}
.wide{display:block!important}.narrow{display:none!important}
th,td{padding:1.35mm 0 1.35mm 3mm}
tr.close td{padding:2.2mm 0 1.2mm}
.panels{gap:3mm 5mm}
.panel-title{margin-bottom:1.5mm}
.fig>.explain{column-gap:8mm}
.opener,.lead,.sec>h2,.sec>h3,caption,figcaption{break-after:avoid;break-inside:avoid}
.table-wrap+.note,.table-wrap+.src,.note+.src,.explain+.src{break-before:avoid}
figure,table,.gap,.findings li,.panel,.caveats,.toc,.figs,.glance,.gaps,.colophon{break-inside:avoid}
a{color:inherit;text-decoration:none}
*{print-color-adjust:exact;-webkit-print-color-adjust:exact}
}
"""

CSS = ROOT + COVER + LAYOUT + FIGURES + PHONE + PRINT
