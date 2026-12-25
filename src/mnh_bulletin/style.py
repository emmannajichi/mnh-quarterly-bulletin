"""This module holds the bulletin's look: a public-health agency's quarterly report, in a deep government blue.

I wanted a front page like the ones WHO and the big agencies use, with a title, a relatable
photo and no data on it. I wanted a palette that says "Rwandan government agency", high
contrast, charts that stand out, and clear type. So:

- There is one lead colour, a deep blue (#0B4A75), for the cover and the headings. White on it is 9.3 to 1,
  well past the 4.5 that small text needs.
- One chart blue (#0A7DC1) marks this quarter in every chart, a ring marks the quarter before, and
  black marks the one thing to look at. At 4.4 to 1 the chart blue passes the 3 to 1 that marks
  need. Status (above or below the lines, counted or not) is said in words, never by colour:
  health readers already read red, amber and green as ratings.
- The cover's title is in the yellow of Rwanda's flag (#FAD201), 6.3 to 1 on the blue. It is there and
  nowhere else. The only other colour is a highlighter's yellow, on the one heading nobody should skip:
  "Before you use these figures". No sun, no coat of arms, no ministry name and no logo, so the page
  can't pass for an official publication; the prototype line stays on the cover and on every printed page.
- There are two typefaces, both inside the page (see assets/README.md), so every reader sees the same type.
  Archivo, narrowed a little, sets headings, tables, charts and notes, because it fits a long
  heading or a district's name on one line at a size people can read. Literata sets the sentences: it
  was drawn for reading on phones and holds up on a poor office printer.

Earlier versions opened with four big numbers in a blue panel and put the notes in small grey type.
It looked like any dashboard, and a big number on its own is the kind that gets misquoted. So:

1. The quarter opens with a sentence, and then a table that sets each figure beside the quarter before
   and says whether the change is more than chance makes.
2. Every section opens with a sentence that says what it shows, larger than the text.
3. A note sits beside what it explains: how to read a chart is next to the chart, and a warning about
   some rows of a table is on those rows.
4. All text is black or close to it, and on paper nothing a reader needs is smaller than 8.5 points.

The same page has three layouts. On a desktop it is a web page: the cover is a wide banner, title on the
left and photo on the right, and the text runs in a 600-pixel main column with a 290-pixel side column,
each side cell level with what it explains. Under 820 pixels it is one column, and each side note drops
under what it belongs to; under 560 the cover stands upright, like the paper one. On paper it is A4: the
cover fills the first page edge to edge, and the main and side columns are 116 and 50 mm wide. Sizes are
set per medium, in pixels for screens and in points and millimetres for paper, so print is never a
scaled-down screen.

Charts are drawn twice in bulletin.py, at the print width of their column and at a phone's, so
their labels aren't shrunk below reading size. A chart may grow on a wider screen, but never by
more than 40%, so its labels never outgrow the text.

The @page rules live in bulletin.py, because the running head and footer say which quarter and
which data the page was built from.
"""

from __future__ import annotations

import base64
import json
from importlib.resources import files

ASSETS = files("mnh_bulletin") / "assets"


def embedded(name: str) -> str:
    """Read one of the package's assets as base64 text, for a data: URL inside the page."""
    return base64.b64encode((ASSETS / name).read_bytes()).decode("ascii")


def photo(name: str) -> str:
    """Return a JPEG from the package's assets as a data: URL, so the page carries it."""
    return f"data:image/jpeg;base64,{embedded(name)}"


def around(name: str) -> str:
    """Return everything except the shape drawn in one of the package's outlines, as an SVG path.

    The path is a square far larger than the page with the shape cut out of it. The outline's points are
    shares of the photo's width and height, so the same few hundred bytes fit the photo at any size."""
    points = json.loads((files("mnh_bulletin") / "assets" / name).read_text(encoding="utf-8"))
    return "M-9-9H9V9H-9ZM" + "L".join(f"{x} {y}" for x, y in points) + "Z"


# The fonts go inside the page, so they are there offline and over a weak connection. They cost about
# 112 KB of the page's weight; each file holds every weight, and Archivo's every width, that I use.
FONT_FACE = "".join(
    f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weights};{widths}"
    f"src:url(data:font/woff2;base64,{embedded(name)}) format('woff2')}}"
    for family, weights, widths, name in (
        ("Archivo", "400 850", "font-stretch:75% 100%;", "archivo-latin.woff2"),
        ("Literata", "400 700", "", "literata-latin.woff2"),
    )
)

# I set the colours and sizes once, here. The sizes are the desktop screen's; the phone and print
# blocks below reset them.
ROOT = """
:root{--lead:#0B4A75;--focus:#0A7DC1;--ink:#000;--g6:#2B353C;--g5:#55616A;--g4:#74808A;--g3:#B4BEC6;
--g2:#C6CED5;--g1:#EEF1F3;--grid:#DDE3E8;--tint:#E1EDF7;--paper:#fff;--marker:#FFE23D;
--yellow:#FAD201;
--serif:Literata,Georgia,serif;--sans:Archivo,'Arial Narrow',Arial,sans-serif;
--main:600px;--side:290px;--gap:48px;--row:44px;--stack:14px;--rule:2px;--hair:1px;
--t-body:17px;--t-lead:22px;--t-verdict:38px;--t-small:15px;--t-tiny:14px;--t-table:16px;--t-h2:56px;
--t-h3:19px;--t-fn:16px;--t-now:27px}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;background:var(--paper)}
body{margin:0;color:var(--ink);font:400 var(--t-body)/1.55 var(--serif);font-variant-numeric:lining-nums;
-webkit-font-smoothing:antialiased}
h1,h2,h3,p,ul,ol,dl,dd,figure{margin:0}
h1,h2,h3{font-family:var(--sans);text-wrap:balance}
ul,ol{padding:0}
b,strong{font-weight:700}
a{color:var(--lead);text-decoration-thickness:1px;text-underline-offset:2px}
a:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""

# The cover is one picture and one title in two colours. The whole photo is toned into the bulletin's
# blue, the title is yellow, and the woman stands in front of it, so the two read as one picture. The
# photo lies underneath. The title's layer has exactly the photo's box, so her outline (in
# assets/cover-outline.json) can cut away the parts of letters she covers. A browser too old to do
# the cutting shows the whole title on top of the photo, which still reads.
#
# This is the banner that desktops and tablets get. Every size is a share of --s, the title's size, so
# the banner shrinks as one piece. It is wide enough to stand her beside the title, so no letter is hidden.
COVER = """
.cover{--s:clamp(66px,11.1vw,142px)}
.cutter{position:absolute;width:0;height:0}
.cover .art{position:relative;height:calc(var(--s)*4.01);overflow:hidden;background:var(--lead);color:#fff;
font-family:var(--sans)}
.cover .stage{position:absolute;top:0;left:max(24px,calc(50% - 469px))}
.cover .stage>*,.cover h1{position:absolute;white-space:nowrap}
.cover img,.cover .words{left:calc(var(--s)*3.56);top:calc(var(--s)*.07);width:calc(var(--s)*4.93);
max-width:none;height:auto}
.cover .words{aspect-ratio:1200/1524;clip-path:url(#around-her)}
.cover h1{left:calc(var(--s)*-3.6);top:calc(var(--s)*.155);font-size:var(--s);line-height:.84;font-weight:850;
font-stretch:75%;letter-spacing:-.014em;word-spacing:.05em;color:var(--yellow)}
.cover .qtr{left:0;top:calc(var(--s)*3.014);font-size:calc(var(--s)*.373);line-height:.94;font-weight:800;
font-stretch:78%;letter-spacing:-.008em}
.cover .kind{left:0;top:calc(var(--s)*3.52);font-size:max(15px,calc(var(--s)*.141));line-height:1.2;font-weight:700;
font-stretch:84%}
.cover .proto{font:400 15px/1.4 var(--sans);font-stretch:92%;padding:14px max(24px,calc(50% - 469px))}
"""

# This is the upright cover, for paper and for phones. It is drawn once, on a page 210 units wide and
# 297 high: a unit is a millimetre on A4 and a 210th of the screen's width on a phone. The quarter's
# narrow box makes it break after "to", so the longest one, October to December, clears her arm.
UPRIGHT = """
@media print,screen and (max-width:560px){
.cover{--u:calc(100vw/210)}
.cover .art{height:calc(var(--u)*297)}
.cover .stage{left:calc(16px - var(--u)*12)}
.cover img,.cover .words{left:calc(var(--u)*34);top:calc(var(--u)*48);width:calc(var(--u)*198)}
.cover h1{left:calc(var(--u)*-23);top:calc(var(--u)*-37.5);font-size:calc(var(--u)*36.4)}
.cover .qtr{left:calc(var(--u)*12);top:calc(var(--u)*138);width:4.9em;font-size:calc(var(--u)*14.6);white-space:normal}
.cover .kind{left:calc(var(--u)*12);top:calc(var(--u)*232);font-size:max(13px,calc(var(--u)*7.6))}
.cover .kind span{display:block}
}
@media screen and (min-width:561px) and (max-width:820px){.cover .stage{left:max(16px,calc(50% - 320px))}}
"""

# Each section is a grid of rows. A row is a main cell (.m) with a side cell (.sd) level with it, two
# equal cells (.pair), or anything else, which spans the page.
LAYOUT = """
.doc{padding:0 24px 80px}
.sec{display:grid;grid-template-columns:minmax(0,var(--main)) var(--side);column-gap:var(--gap);row-gap:var(--row);
align-items:start;max-width:calc(var(--main) + var(--gap) + var(--side));margin:0 auto;padding-top:64px}
.sec+.sec{margin-top:24px}
.sec>*{grid-column:1/-1;min-width:0}
.sec>.m{grid-column:1}
.sec>.sd{grid-column:2}
.m>*+*,.sd>*+*,.span>*+*,.pair>div>*+*{margin-top:var(--stack)}
.sd>.toc{margin-top:36px}
.opener{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 24px}
.opener h2,.sec>h2{font-size:var(--t-h2);line-height:.98;font-weight:840;font-stretch:77%;color:var(--lead);
letter-spacing:-.015em}
.opener .no{margin-right:.28em}
.opener .sub{font:500 var(--t-table)/1.35 var(--sans);font-stretch:90%;margin-left:auto}
.sec>h3{font-size:var(--t-h3);line-height:1.25;font-weight:750;font-stretch:88%;margin-bottom:calc(var(--row) * -.6)}
.lead{font:500 var(--t-lead)/1.4 var(--serif)}
.sec>.lead{max-width:44em;margin-top:calc(var(--row) * -.45)}
.sec .verdict,.sec .lead{text-wrap:balance}
.verdict{font:800 var(--t-verdict)/1.12 var(--sans);font-stretch:80%;letter-spacing:-.008em}
.sec>.verdict{max-width:none;margin-top:calc(var(--row) * -.35)}
.pair{display:grid;grid-template-columns:1fr 1fr;column-gap:var(--gap);align-items:start}
.pair>*{min-width:0}
.pair .note{margin-top:8px}
.pair th[scope=row],.bars th[scope=row]{white-space:nowrap}
.sec p,.sec li{max-width:70ch;text-wrap:pretty}
.sec .note,.sec .src{max-width:none}
.sd,.note{font:400 var(--t-small)/1.42 var(--sans);font-stretch:92%}
.sd .nh{font-weight:750;font-size:1.08em;font-stretch:88%}
.reading p+p{margin-top:7px}
.findings{list-style:none;display:grid;gap:26px}
.findings h3{font-size:var(--t-h3);line-height:1.22;font-weight:750;font-stretch:88%}
.findings p{margin-top:5px}
.caveats h2{font-size:1.3em;font-weight:800;font-stretch:84%;line-height:1.3}
.caveats h2 span{background:linear-gradient(177deg,transparent 5%,var(--marker) 6% 94%,transparent 95%);
padding:0 .16em;margin:0 -.16em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.caveats ul{list-style:none;margin-top:9px}
.caveats li+li{margin-top:8px}
.toc-title{font-size:1.3em;font-weight:800;font-stretch:84%;line-height:1.22}
.toc ol{list-style:none;margin-top:9px;display:grid;gap:8px}
.toc li{line-height:1.3;display:grid;grid-template-columns:1.15em 1fr}
.toc .in{color:var(--lead);font-weight:700}
.toc a{color:var(--ink);font-weight:700}
.toc .state{display:block}
.gaps{display:grid;grid-template-columns:repeat(3,1fr);gap:28px}
.m>.follow{margin-top:30px}
.follow h3{font-size:1.3em;font-weight:800;font-stretch:84%;line-height:1.3}
.asks{list-style:none;margin-top:9px;font:400 var(--t-small)/1.42 var(--sans);font-stretch:92%}
.asks li{display:grid;grid-template-columns:8.6em 1fr;column-gap:16px;border-top:1px solid var(--ink);padding:7px 0}
.asks b{font-weight:750;font-stretch:88%}
.gap{border-top:var(--rule) dashed var(--ink);padding:11px 0 0;
font:400 var(--t-small)/1.42 var(--sans);font-stretch:92%}
.gap .gap-title{font-size:1.1em;font-weight:750;font-stretch:88%;line-height:1.3}
.gap p+p{margin-top:5px}
.notes{columns:2;column-gap:var(--gap);list-style:none;padding:0}
.notes li{break-inside:avoid}
.notes li+li{margin-top:11px}
.colophon{display:grid;grid-template-columns:1fr 1.7fr 1fr;column-gap:36px;font:400 var(--t-small)/1.42 var(--sans);
font-stretch:92%}
.colophon .nh{font-weight:750}
.colophon p+p{margin-top:3px}
"""

# Figures and tables share one anatomy: a number in blue and a title in black that names the
# measure, then the chart or table, then notes and the source.
FIGURES = """
figcaption,caption{font-family:var(--sans);font-size:var(--t-h3);line-height:1.28;font-stretch:88%;text-wrap:balance}
figcaption .fn,caption .fn{font-weight:500;color:var(--lead);margin-right:.5em}
figcaption .t,caption .t{font-weight:750;color:var(--ink)}
.fig>.chart,.fig>.legend,.fig>.panels{margin-top:11px}
.fig>.note,.fig>.src,.src{margin-top:9px}
.src{font:400 var(--t-tiny)/1.35 var(--sans);font-stretch:92%;color:var(--g6)}
.legend{list-style:none;display:flex;flex-wrap:wrap;gap:4px 22px;
font:400 var(--t-small)/1.3 var(--sans);font-stretch:92%}
.legend li{display:flex;align-items:center;gap:8px;max-width:none}
.panels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px 26px}
.panel{display:flex;flex-direction:column}
.panel>.chart{margin-top:auto}
.panel-title{font:750 var(--t-small)/1.3 var(--sans);font-stretch:88%;margin-bottom:6px}
.fig>.explain{margin-top:11px;columns:2;column-gap:36px;font:400 var(--t-small)/1.42 var(--sans);font-stretch:92%}
.explain p{break-inside:avoid;max-width:none}
.explain p+p{margin-top:8px}
.chart{display:block;width:100%;height:auto;overflow:visible}
.chart.key{display:inline-block;width:auto;flex:none}
.wide{display:block}.narrow{display:none}
.chart text{font-family:Archivo,'Arial Narrow',Arial,sans-serif;font-stretch:92%;fill:var(--ink)}
.chart .tick{font-size:12px}
.chart .lab{font-size:13.5px;font-weight:500}
.chart .strong{font-weight:750}
.chart .val{font-size:15px;font-weight:750}
.chart .lab-small{font-size:12px}
.chart .lab-q{font-size:12.5px;font-weight:700}
.chart .g-minor{stroke:#EEF1F4;stroke-width:1}
.chart .g-major{stroke:var(--grid);stroke-width:1}
.chart .rule-strong{stroke:var(--ink);stroke-width:1.5}
.chart .whisker{stroke:var(--focus);stroke-width:2.75}
.chart .dot{fill:var(--focus);stroke:var(--paper);stroke-width:1.25}
.chart .prev{fill:var(--paper);stroke:var(--ink);stroke-width:1.75}
.chart .line{fill:none;stroke:var(--focus);stroke-width:3;stroke-linejoin:round}
.chart .band{fill:var(--focus);fill-opacity:.2}
.chart .alert{fill:none;stroke:var(--g5);stroke-width:1.5;stroke-dasharray:5 4}
.chart .action{fill:none;stroke:var(--ink);stroke-width:1.5}
.chart .centre{stroke:var(--ink);stroke-width:2}
.chart .this-q{fill:var(--tint)}
.chart .hatch-line{stroke:var(--g3);stroke-width:1.2}
.chart .missing{fill:none;stroke:var(--ink);stroke-width:1.2;stroke-dasharray:3 3}
.chart .label-bg{fill:var(--paper)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font:400 var(--t-table)/1.32 var(--sans);font-stretch:92%;
font-variant-numeric:lining-nums tabular-nums}
caption{caption-side:top;text-align:left;padding-bottom:9px}
th,td{padding:8px 0 8px 14px;border-bottom:var(--hair) solid var(--g2);text-align:left;vertical-align:top}
th:first-child,td:first-child{padding-left:0}
thead th{font-weight:700;font-stretch:88%;line-height:1.25;border-bottom:var(--rule) solid var(--ink);
vertical-align:bottom}
tbody th{font-weight:400}
.num{text-align:right;white-space:nowrap}
thead th.num{white-space:normal}
tr.total th,tr.total td{font-weight:750;border-bottom:var(--rule) solid var(--ink)}
tr.close td{padding:10px 0 7px;border-bottom:0}
tr.tie td:first-child{position:relative}
tr.tie td:first-child::before{content:'';position:absolute;left:0;top:0;bottom:0;width:1.5px;background:var(--ink)}
.fname{display:block;font-weight:700}
.fmeta{display:none}
.barcell{width:30%;vertical-align:middle}
.bar{display:block;height:12px;background:var(--focus);min-width:2px}
td.deliv,th.deliv{width:27%}
.dv-row{display:flex;align-items:center;gap:10px}
.dv{min-width:3.3em;text-align:right}
.track{flex:1}
th.prev-rank{width:6em;white-space:normal}
table.bars .barcell{width:45%}
table.quarter th[scope=row]{font-weight:700;font-size:1.06em}
table.quarter tbody th,table.quarter tbody td{vertical-align:middle}
table.quarter .now{font-size:var(--t-now);font-weight:800;font-stretch:84%;line-height:1}
"""

# Phones, and tablets held upright, get one column. I cap it at 640 pixels so lines stay under about
# 75 characters. Under 470 pixels the charts switch to their phone drawings.
PHONE = """
@media screen and (max-width:820px){
:root{--t-body:16.5px;--t-lead:18.5px;--t-verdict:28px;--t-small:15px;--t-tiny:13.5px;--t-table:15px;--t-h2:42px;
--t-h3:18px;--t-fn:15px;--t-now:23px;--row:32px;--stack:12px}
.cover .proto{font-size:14px;padding:12px max(16px,calc(50% - 320px)) 16px}
.doc{padding:0 16px 48px}
.sec{display:block;max-width:640px;padding-top:40px}
.sec>*+*,.sec>.lead,.sec>.verdict{margin-top:18px}
.sec>*+*.m,.sec>*+*.span,.sec>*+*.pair,.sec>*+*.toc,.sec>h3{margin-top:34px;margin-bottom:0}
.sec>.verdict+.span{margin-top:24px}
.sec+.sec{margin-top:18px}
.opener .sub{margin-left:0;width:100%}
.findings{gap:22px}
.pair{display:block}
.pair>*+*{margin-top:34px}
.notes{columns:1}
.colophon{display:block}
.colophon>*+*{margin-top:14px}
.col{display:none}
.fmeta{display:block;font-weight:400;font-size:.94em}
.panels{grid-template-columns:repeat(2,minmax(0,1fr))}
.fig>.explain{columns:1}
.explain p{max-width:68ch}
.gaps{grid-template-columns:1fr;gap:22px}
.barcell{display:none}
.barcell.keep{display:table-cell;width:35%}
.track{display:none}
td.deliv,th.deliv{width:auto;text-align:right}
.dv-row{justify-content:flex-end}
.dv{min-width:0}
th,td{padding:7px 0 7px 10px}
#top10 td:first-child{width:28px}
table.quarter th:first-child{width:43%;padding-left:0}
table.quarter th,table.quarter td{padding-left:8px}
th.prev-rank{width:62px}
}
@media screen and (max-width:469px){
.wide{display:none}.narrow{display:block}
.pct{display:block}
.panels{grid-template-columns:1fr}
}
"""

# Paper gets A4 pages with 18 mm side margins, so the two columns are 116 and 50 mm with 8 mm
# between them. The cover runs to the paper's edge, as a printer's cover would; an office printer
# will leave a thin white border.
PRINT = """
@media print{
:root{--main:116mm;--side:50mm;--gap:8mm;--row:7mm;--stack:2.6mm;--rule:.5mm;--hair:.2mm;
--t-body:9.9pt;--t-lead:12.6pt;--t-verdict:19.4pt;--t-small:9pt;--t-tiny:8.6pt;--t-table:9.4pt;--t-h2:40pt;
--t-h3:11.2pt;--t-fn:9.4pt;--t-now:16pt}
html{background:none}
body{line-height:1.46}
.cover{page:cover;--u:1mm;position:relative;width:210mm;height:297mm;break-after:page}
.cover .stage{left:0}
.cover .kind{top:253mm;font-size:14pt}
.cover .kind span{display:inline}
.cover .proto{position:absolute;left:12mm;top:261mm;width:55mm;padding:0;font-size:9.4pt;line-height:1.36;color:#fff}
.doc{padding:0}
.sec{max-width:none;padding-top:0}
.sec+.sec{margin-top:9mm}
.sec.new-page{break-before:page;margin-top:0}
.findings{gap:5.2mm}
.findings p{margin-top:.8mm}
.caveats ul{margin-top:2mm}
.caveats li+li{margin-top:1.8mm}
.toc ol{margin-top:1.8mm;gap:1.7mm}
.sd>.toc{margin-top:7mm}
#notes h2{font-size:22pt;margin-bottom:-3mm}
#notes{row-gap:6mm}
.notes{font-size:9.2pt;line-height:1.42}
.notes li+li{margin-top:1.9mm}
.gaps{gap:7mm}
.m>.follow{margin-top:7mm}
.sec.tight{row-gap:5mm}
.tight .findings{gap:3.6mm}
.tight .m>.follow{margin-top:4.5mm}
.tight .sd>.toc{margin-top:4.5mm}
.tight .caveats li+li{margin-top:1.2mm}
.asks{margin-top:1.8mm}
.asks li{padding:1.3mm 0}
.gap{padding-top:2mm}
.colophon{column-gap:7mm}
.wide{display:block!important}.narrow{display:none!important}
th,td{padding:1.5mm 0 1.5mm 3mm}
tr.close td{padding:2.2mm 0 1.2mm}
.bar{height:2.9mm}
.panels{gap:3mm 6mm}
.panel-title{margin-bottom:1.5mm}
.fig>.explain{column-gap:8mm}
.opener,.lead,.verdict,.sec>h2,.sec>h3,caption,figcaption{break-after:avoid;break-inside:avoid}
.table-wrap+.note,.table-wrap+.src,.note+.src,.explain+.src{break-before:avoid}
figure,table,.gap,.findings li,.follow,.panel,.caveats,.toc,.gaps,.colophon{break-inside:avoid}
a{color:inherit;text-decoration:none}
*{print-color-adjust:exact;-webkit-print-color-adjust:exact}
}
"""

CSS = ROOT + COVER + UPRIGHT + LAYOUT + FIGURES + PHONE + PRINT
