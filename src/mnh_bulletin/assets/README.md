# The bulletin's fonts and cover photo

The fonts and the photo go inside every bulletin the pipeline writes, as text (base64), so the page still opens offline and fetches nothing. They are not mine, so each one keeps its credit and licence here.

## `source-serif-4-latin.woff2`: the typeface of the running text

- **What it is:** Source Serif 4, a variable font with every weight from 400 to 700, by Adobe. It is the serif companion of Source Sans 3, so the two share their proportions.
- **Where it came from:** Google Fonts, the Latin part, unchanged. It is about 50 KB.
- **Licence:** SIL Open Font License 1.1, in `OFL-source-serif.txt` beside it, on the same terms as the sans.
- **Why this font:** the flagship reports of the World Bank and the IMF set their running text in a serif and keep a sans for charts and tables. I follow that split: the serif for sentences, the sans for headings, numbers and labels.

## `source-sans-3-latin.woff2`: the typeface of headings, tables and charts

- **What it is:** Source Sans 3, a variable font with every weight from 200 to 900, by Adobe.
- **Where it came from:** Google Fonts, which serves it in parts by alphabet. This file is the Latin part, unchanged: 231 characters, which cover English, the minus sign and the curly quotes. It is about 29 KB.
- **Licence:** SIL Open Font License 1.1, in `OFL.txt` beside it. The licence allows embedding the font in a document, and the document doesn't take on the licence.
- **Why this font:** its figures stay clear at small sizes, and it looks plain and public-service. It replaced the fonts already on the reader's device, which differ from phone to phone, so the page now looks the same everywhere.

## `cover-karongi.jpg`: the cover photo

- **What it is:** "Woman with Baby - Karongi-Kibuye - Western Rwanda", by Adam Jones, Ph.D.
- **Where it came from:** Wikimedia Commons, `commons.wikimedia.org/wiki/File:Woman_with_Baby_-_Karongi-Kibuye_-_Western_Rwanda.jpg`.
- **Licence:** Creative Commons Attribution-ShareAlike 3.0 (`creativecommons.org/licenses/by-sa/3.0/`). The credit is required, so the bulletin prints it in its colophon.
- **What I changed:** cropped the portrait original to the cover's landscape window (the baby and the wrap; no face shows), resized it to 1,240 by 947 pixels and saved it as a lighter JPEG with no camera data. Because I changed it, this cropped version is shared under the same licence, CC BY-SA 3.0.
- **What it shows, and what it doesn't:** the photographer's title says a woman and a baby. I don't know that she is the mother, so the bulletin doesn't say so.

## `provinces.json`: the outlines of the five provinces

- **What it is:** the borders of Rwanda's four provinces and the City of Kigali, as lists of longitude and latitude. `borders.py` uses them to test each facility's GPS point. This file stays in the code and never goes inside the bulletin.
- **Where it came from:** geoBoundaries (`geoboundaries.org`), the open edition of Rwanda's first administrative level for 2020, which credits The Rwanda Geo Portal.
- **Licence:** Creative Commons Attribution 4.0 (`creativecommons.org/licenses/by/4.0/`).
- **What I changed:** I thinned the outlines until no point of the border moved by more than about 300 metres, and rounded the coordinates to four decimals. That takes it from 130 KB to 22 KB.
