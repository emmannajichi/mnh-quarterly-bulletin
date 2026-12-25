# mnh-quarterly-bulletin

Builds a quarterly maternal and newborn health bulletin from five HMIS exports. Every run checks the files first, decides what each problem means for the bulletin, then computes the figures with their uncertainty.

> A prototype that proves the idea on sample data. It isn't a Ministry of Health publication, and no data is kept in this repository. One command runs all of it: the checks, the rules for failed records, the metrics, the HTML bulletin, the PostgreSQL load and the Superset dashboard.

## Run it with Docker (one command)

You need Docker with Compose. Copy the five CSV exports into `data/` (see [data/README.md](data/README.md)), then:

```sh
docker compose up
```

If you've pulled newer code since the last time, add `--build`, or Docker runs the old one.

This starts PostgreSQL, runs the pipeline once, loads the tables, and writes the bulletin and the tables to `output/`. Open `output/bulletin.html` in a browser. Then it builds the dashboard, which the next section opens. The exports are mounted read-only, so the run can't change them.

- No exports at hand? [data-example/](data-example/README.md) holds a small made-up set, six invented facilities: `MNH_DATA_DIR=./data-example docker compose up`. In PowerShell: `$env:MNH_DATA_DIR = "./data-example"; docker compose up`.
- To read the exports where they already are, instead of copying them: `MNH_DATA_DIR=/path/to/exports docker compose up`.
- On Linux, add `MNH_UID=$(id -u)` so the files in `output/` belong to you.

## Open the dashboard

When the pipeline has finished, Superset builds the dashboard from the tables it just loaded. On a laptop the first start took a little over three minutes, after a one-time download of Superset's image (1.3 GB); `docker compose ps` shows the `superset` service as healthy once it's ready. Then open <http://localhost:8088/superset/dashboard/mnh-bulletin/> and log in as `admin`, password `local-demo-only`.

It has two pages:

- **This quarter**: the bulletin's figures and tables, with filters for the quarter, the level, the province and the district. With only the quarter picked, every number matches the bulletin. As in the bulletin, only quarters with all three months counted can be picked.
- **Data quality**, for the team that compiles the bulletin: what the checks found, the months held back, the names shown differently from how they were filed, and the questions to send back to districts.

The dashboard is code: `superset/build_dashboard.py` makes it, and every start runs it again, updating the same charts in place. So you can't edit the original in Superset. To change a chart, save a copy of the dashboard, with its charts, and edit the copy. It reads the same tables, so its figures keep up, and no rebuild touches it.

Superset reads the tables with an account of its own, `mnh_reader`, which can't change them. The logins here are for a local demo: Superset listens on this computer only, and nothing outside the containers can reach the database. Set `MNH_SUPERSET_PASSWORD` to change the dashboard's password, `MNH_DB_READER_PASSWORD` for that account's, and `MNH_SUPERSET_PORT` to use another port than 8088.

## Run the next quarter

1. Stop everything: press Ctrl+C, or run `docker compose down` in another terminal.
2. Copy the last issue out of `output/` if you want to keep it, because each run replaces it.
3. Put the new exports in `data/`.
4. Run `docker compose up` again.

The dashboard starts after the new tables are loaded, so its figures and its titles both move to the new quarter. If you load new tables while the dashboard is running, restart it: `docker compose restart superset`.

## Run it without Docker

You need Python 3.14 and [uv](https://docs.astral.sh/uv/).

1. Copy the five CSV exports into `data/`.
2. Install and run:

```sh
uv sync
uv run mnh-bulletin run --data data --out output
```

This makes the bulletin and the tables, and no dashboard. To load the tables into a PostgreSQL of your own, add `--db postgresql+psycopg://user:password@host:5432/dbname`.

## If the month labels have slipped

An export can hold twelve reports for each facility and still show two Januaries, two Marches and no February. Counting 30 days at a time from 1 January gives exactly that. When nearly every facility's months follow the pattern, the bulletin warns on its first page, and `output/tables/month_readings.csv` shows each quarter's figures both ways: as filed, and with the rows read in the order they come.

The bulletin takes the labels as filed and holds the doubled months back, until someone who owns the export confirms the slip. Then stop everything and start it with one setting, which changes the bulletin and the dashboard together:

```sh
MNH_MONTHS=in-order docker compose up
```

In PowerShell, set it first: `$env:MNH_MONTHS = "in-order"; docker compose up`. Without Docker, add `--months in-order` to the command.

This needs every facility's reports to follow the pattern. When one has lost a report, nobody can say which month each of its rows belongs to, so the run stops and names it. Get the lost report first.

## Stop it, or start again from nothing

- `docker compose down` stops everything. The database and any dashboard copies you saved are kept for the next start.
- `docker compose down --volumes` also deletes both. The next start rebuilds everything except your copies.

## Find what you need in `output/`

| File | What it holds |
| --- | --- |
| `bulletin.html` | The bulletin: one file that carries its own fonts and cover photo, so it opens offline and prints on A4 |
| `run.json` | Which files were read (their SHA-256), a fingerprint of the code that ran, the quarter, and the facts on the page |
| `tables/checks.csv` | The 26 checks: what each one tested and what it found |
| `tables/query_list.csv` | The reports held back, one line for each facility and month: the list to send the HMIS team |
| `tables/annex.csv` | Every row that failed any check, with its line number and what the bulletin did about it |
| `tables/withheld_months.csv` | The months that can't be counted, and why |
| `tables/month_readings.csv` | Each quarter's figures both ways, when the month labels look slipped |

The other tables are the ones the bulletin and the dashboard show. When the files can be read but can't make a bulletin, the run stops and writes the checks and the lists of what to put right into `output/stopped/`. The last issue stays as it was.

## Know its limits

This is a prototype, and these are the things I'd change first on real data:

- **One late report takes its month away from everybody.** A month counts only when every facility in the list has exactly one report for it. So a late report in the newest quarter makes the run repeat an older one, and a gap in every quarter means no bulletin at all. A facility that is on the list and never reports has the same effect. The run says which months are left out, and names the facilities when there are three or fewer. The HMIS unit has to decide how many reports make a month usable.
- **The lines on the facility charts may be too narrow.** They assume that facilities of one level differ only by chance. When the file shows that they differ for other reasons too, the bulletin says so and names nobody. Widening the lines is the next step.
- **It compares a quarter only with the one before.** One year of data can't tell a season from a change.
- **It keeps only the latest issue.** Copy `output/` to keep one.

## See what a run does

| Step | Module | What it does |
| --- | --- | --- |
| Read | `sources.py` | Finds the five files (or stops), records each file's SHA-256, reads every cell as text |
| Type | `parse.py` | One rule per kind of column; a cell that breaks its rule is recorded, never guessed |
| Check | `checks.py`, `labels.py` | 26 checks, hard and soft, each with the rows that fail it and their line numbers; and whether the doubled months look like slipped labels |
| Decide | `prepare.py` | Holds back clinical rows that break a hard rule, repairs names and places by a stated rule, keeps soft flags in and lists them |
| Compute | `metrics.py` | Deliveries, newborn death and stillbirth rates with 95% intervals, funnel positions, causes, the top 10 |
| Write | `pipeline.py`, `load.py` | CSV tables and a manifest; PostgreSQL in three layers: `raw`, `checked`, `bulletin` |
| Report | `bulletin.py`, `style.py`, `assets/` | The bulletin as one HTML page: a cover, four findings, then the detail. Every number, and every word that depends on one, comes from the run. The fonts and the photo, with their licences, are in `assets/` |
| Show | `superset/` | The Superset dashboard, built as code from the `bulletin` and `checked` tables: the image, its settings, the start script and `build_dashboard.py` |

## Run the tests

```sh
uv run pytest --cov
```

The tests plant one error at a time in tiny hand-made tables to prove each check catches it, run the whole pipeline on a made-up set of exports (`tests/made_up.py`, test data only), and give it the messy files a ministry could really send (`tests/test_messy_files.py`). Tests marked `sample` pin the figures computed from the sample exports; they run only where those five files are present, and are skipped otherwise. Tests marked `db` load a real PostgreSQL. They run the dashboard's own SQL and check that it gives the bulletin's figures, and they're skipped until you give them a database:

```sh
docker run --rm -d --name mnh-test-db -e POSTGRES_USER=mnh -e POSTGRES_PASSWORD=test-only -e POSTGRES_DB=mnh_test -p 127.0.0.1:55432:5432 postgres:17-alpine
MNH_TEST_DATABASE_URL=postgresql+psycopg://mnh:test-only@localhost:55432/mnh_test uv run pytest --cov
docker stop mnh-test-db
```
