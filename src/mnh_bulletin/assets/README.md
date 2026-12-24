# The bulletin's fonts and cover photo

The fonts and the photo go inside every bulletin the pipeline writes, as text (base64), so the page still opens offline and fetches nothing. They are not mine, so each one keeps its credit and licence here.

## `archivo-latin.woff2`: the typeface of headings, tables, charts and notes

- **What it is:** Archivo, a variable font by Omnibus-Type, with weights from 400 to 850 and widths from 75% to 100%.
- **Where it came from:** Google Fonts. I cut the file down to the 221 characters that English, French names and the bulletin's figures need, and to the weights and widths above. That takes it from 640 KB to 50 KB.
- **Licence:** SIL Open Font License 1.1, in `OFL-archivo.txt` beside it. The licence allows changing the font and embedding it in a document, and the document doesn't take on the licence.
- **Why this font:** set a little narrow, it fits a facility's name, its level and its district on one line at a size people can read, and its figures line up in a table.

## `literata-latin.woff2`: the typeface of the sentences

- **What it is:** Literata, a variable font by TypeTogether, with weights from 400 to 700.
- **Where it came from:** Google Fonts, cut down in the same way, from 930 KB to 32 KB.
- **Licence:** SIL Open Font License 1.1, in `OFL-literata.txt` beside it, on the same terms.
- **Why this font:** it was drawn for reading long text on phones, with sturdy strokes that also survive an office printer. The flagship reports of the World Bank and the IMF split their type the same way: a serif for sentences, a sans for charts and tables.

## `cover-karongi.jpg`: the cover photo

- **What it is:** "Woman with Baby - Karongi-Kibuye - Western Rwanda", by Adam Jones, Ph.D.
- **Where it came from:** Wikimedia Commons, `commons.wikimedia.org/wiki/File:Woman_with_Baby_-_Karongi-Kibuye_-_Western_Rwanda.jpg`.
- **Licence:** Creative Commons Attribution-ShareAlike 3.0 (`creativecommons.org/licenses/by-sa/3.0/`). The credit is required, so the bulletin prints it in its colophon.
- **What I changed:** toned the whole photo into the bulletin's blue, darkened and softened the street behind her, faded the edges into the page's colour, trimmed the bottom, resized it to 1,200 by 1,524 pixels and saved it as a lighter JPEG with no camera data. She and the baby are as they were, apart from the colour; no face shows. Because I changed it, this version is shared under the same licence, CC BY-SA 3.0.
- **What it shows, and what it doesn't:** the photographer's title says a woman and a baby. I don't know that she is the mother, so the bulletin doesn't say so.

## `cover-outline.json`: the outline of the woman's head and neck

- **What it is:** 111 points traced round her headwrap and neck, as shares of the photo's width and height. The cover uses them to cut away the parts of the title she stands in front of.
- **When the photo changes:** the outline has to change with it, because it fits only this photo. Cut the person out in an image editor, trace the edge, and save the points in the same form. One photo can serve a whole year of issues, since the quarter is the only thing on the cover that has to change.
- **Licence:** it comes from the photo, so it is shared under CC BY-SA 3.0 too.

## `provinces.json`: the outlines of the five provinces

- **What it is:** the borders of Rwanda's four provinces and the City of Kigali, as lists of longitude and latitude. `borders.py` uses them to test each facility's GPS point. This file stays in the code and never goes inside the bulletin.
- **Where it came from:** geoBoundaries (`geoboundaries.org`), the open edition of Rwanda's first administrative level for 2020, which credits The Rwanda Geo Portal.
- **Licence:** Creative Commons Attribution 4.0 (`creativecommons.org/licenses/by/4.0/`).
- **What I changed:** I thinned the outlines until no point of the border moved by more than about 300 metres, and rounded the coordinates to four decimals. That takes it from 130 KB to 22 KB.
