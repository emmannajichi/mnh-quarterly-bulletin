# mnh-quarterly-bulletin

Builds a quarterly maternal and newborn health bulletin from five HMIS exports. Every run checks the files first, decides what each problem means for the bulletin, then computes the figures with their uncertainty.

> A prototype that proves the idea on sample data. It isn't a Ministry of Health publication, and no data is kept in this repository. One command runs all of it: the checks, the rules for failed records, the metrics, the HTML bulletin, the PostgreSQL load and the Superset dashboard.

## Run it with Docker (one command)

You need Docker with Compose. Copy the five CSV exports into `data/` (see [data/README.md](data/README.md)), then:

```sh
docker compose up
```

This starts PostgreSQL, runs the pipeline once, loads the tables, and writes the bulletin and the tables to `output/`. Open `output/bulletin.html` in a browser. Then it builds the dashboard (next section). The exports are mounted read-only, so the run can't change them.

- No exports at hand? [data-example/](data-example/README.md) holds a small made-up set, six invented facilities: `MNH_DATA_DIR=./data-example docker compose up`. In PowerShell: `$env:MNH_DATA_DIR = "./data-example"; docker compose up`.
- To read the exports where they already are, instead of copying them: `MNH_DATA_DIR=/path/to/exports docker compose up`.
- On Linux, add `MNH_UID=$(id -u)` so the files in `output/` belong to you.

## The dashboard

When the pipeline has finished, Superset builds the dashboard from the tables it just loaded. On a laptop the first start took a little over three minutes, after a one-time download of Superset's image (1.3 GB); `docker compose ps` shows the `superset` service as healthy once it's ready. Then open <http://localhost:8088/superset/dashboard/mnh-bulletin/> and log in as `admin`, password `local-demo-only`.

It has two pages:

- **This quarter**: the bulletin's figures and tables, with filters for the quarter, the level, the province and the district. With only the quarter picked, every number matches the bulletin. As in the bulletin, only quarters with all three months counted can be picked.
- **Data quality**, for the team that compiles the bulletin: what the checks found, the months held back, the names shown differently from how they were filed, and the questions to send back to districts.

The dashboard is code: `superset/build_dashboard.py` makes it, and every start runs it again, updating the same charts in place. After the next quarter's run, `docker compose restart superset` rebuilds it for the new quarter.

Because every start rebuilds it, the original can't be edited in Superset. To change a chart, save a copy of the dashboard, with its charts, and edit the copy: it reads the same tables, so its figures keep up, and no rebuild touches it.

Superset reads the tables with an account of its own, `mnh_reader`, which can't change them. The logins here are for a local demo: Superset listens on this computer only, and nothing outside the containers can reach the database. Set `MNH_SUPERSET_PASSWORD` to change the dashboard's password, `MNH_DB_READER_PASSWORD` for that account's, and `MNH_SUPERSET_PORT` to use another port than 8088.

## Run it without Docker

You need Python 3.14 and [uv](https://docs.astral.sh/uv/).

1. Copy the five CSV exports into `data/`.
2. Install and run:

```sh
uv sync
uv run mnh-bulletin run --data data --out output
```

The bulletin is `output/bulletin.html`: one file that carries its own fonts and cover photo, so it opens offline with nothing to fetch, and prints on A4. The tables land in `output/tables/`, with `output/run.json` recording which files were read (their SHA-256), the quarter computed, and every check's result. Add `--db postgresql+psycopg://user:password@host:5432/dbname` to also load the tables into PostgreSQL.

### If the month labels have slipped

An export can hold twelve reports for each facility and still show two Januaries, two Marches and no February. That is what counting 30 days at a time from 1 January gives, instead of calendar months. When every facility's months follow that pattern, the first hard check says so, and `output/tables/month_readings.csv` shows each quarter's figures both ways: as filed, and with the rows read in the order they were filed.

The bulletin takes the labels as filed and holds the doubled months back, until someone who owns the export confirms it. Then:

```sh
uv run mnh-bulletin run --data data --out output --months in-order
```

## What a run does

| Step | Module | What it does |
| --- | --- | --- |
| Read | `sources.py` | Finds the five files (or stops), records each file's SHA-256, reads every cell as text |
| Type | `parse.py` | One rule per kind of column; a cell that breaks its rule is recorded, never guessed |
| Check | `checks.py`, `labels.py` | 26 checks, hard and soft, each with the rows that fail it and their line numbers; and whether doubled months look like slipped labels |
| Decide | `prepare.py` | Holds back clinical rows that break a hard rule, repairs names and places by a stated rule, keeps soft flags in and lists them |
| Compute | `metrics.py` | Deliveries, newborn death and stillbirth rates with 95% intervals, funnel positions, causes, the top 10 |
| Write | `pipeline.py`, `load.py` | CSV tables and a manifest; PostgreSQL in three layers: `raw`, `checked`, `bulletin` |
| Report | `bulletin.py`, `style.py`, `assets/` | The bulletin as one HTML page: a cover, four findings, then the detail. Every number, and every word that depends on one, comes from the run. The fonts and the photo, with their licences, are in `assets/` |
| Show | `superset/` | The Superset dashboard, built as code from the `bulletin` and `checked` tables: the image, its settings, the start script and `build_dashboard.py` |

## Tests

```sh
uv run pytest --cov
```

The tests plant one error at a time in tiny hand-made tables to prove each check catches it, and run the whole pipeline on a made-up set of exports (`tests/made_up.py`, test data only). Tests marked `sample` pin the figures computed from the sample exports; they run only where those five files are present, and are skipped otherwise. Tests marked `db` need a PostgreSQL URL in `MNH_TEST_DATABASE_URL`; among other things, they run the dashboard's own SQL and check that it gives the bulletin's figures.
