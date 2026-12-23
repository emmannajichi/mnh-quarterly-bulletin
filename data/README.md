# Put the five CSV exports here

The pipeline reads these five files from this folder:

- `clinical_neonatal.csv`
- `facilities.csv`
- `governance.csv`
- `healthcare_workers.csv`
- `operations.csv`

They don't come with the repo. Copy them in as they are, without opening and saving them in Excel first: Excel can change dates and the word "None".

To read from another folder, pass `--data <folder>` or set `MNH_DATA_DIR`.

The pipeline never writes to this folder. Every fix happens downstream, in code, where it can be read and tested.
