# Exoplanet Potential Habitability and Earth-Like Similarity Dashboard

This dashboard allows users to select any confirmed exoplanet and explores its planetary features and host star's stellar features. The goal is to compare these features to that of the Earth and the Sun to provide insight into Earth-Like similarity. It also explores habitability potential for these exoplanets based on the interaction between the planet and its host star.

**Live dashboard:** [[Exoplanet Potential Habitability and Earth-Like Similarity Dashboard Render URL]](https://exoplanet-habitability-htv5.onrender.com/)

---

## What this project does

A paragraph. What question motivated it, what data you collect, and what a visitor to the dashboard can find out. Write this for someone who has never heard of your topic.

The dashboard provides a comprehensive view of exoplanet data trends, allowing users to make informed comparisons and assessments

## Data sources

| Source | What it provides | Access | License |
|---|---|---|---|
| *e.g. Example.gov API* | *daily observations, 2019–present* | *REST API, key required* | *public domain* |
| | | | |
| | | | |

#### Source #1 - NASA Exoplanet Archive:
* Ooperated by the California Institute of Technology (CalTech), under contract with the National Aeronautics and Space Administration (NASA) under the Exoplanet Exploration Program.
* The data contains a codebook which states the variables and their definitions. The public URL can be accessed here: https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html?utm_source=chatgpt.com
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly funded NASA data service and unless stated, is licenced as Creative Commons 0 (CC0) with no restricitons. This can be referenced in: https://science.data.nasa.gov/about/license?utm_source=chatgpt.com as well as in: https://casrai.org/guides/nasa-exoplanet-archive and requests acknowledgment and citation when its data or services are used in published work. This can be refernced in: https://exoplanetarchive.ipac.caltech.edu/docs/acknowledge.html 
* Yes data can be republished.
* No credentials required.
* Provides planetary, stellar, and detection method features for confirmed exoplanets

#### Source #2 - TESS Object of Interest (TOI) Catalog:
* Operated by the TESS Science Office (TSO) at Massachusetts Institute of Technology (MIT), as part of NASA's Transiting Exoplanet Survey Satellite (TESS) mission.
* The data contains a user guide which describes each column and its defintions in the dataset. Can be accessed here: https://tess.mit.edu/toi-releases/toi-release-notes/
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly released by TESS and MIT on the TESS Exoplanet Vetter platform. Acknowledgment and citation when its data or services are used in published work. This can be referenced in: https://tess.mit.edu/toi-releases/toi-release-notes/ 
* Data can be republished.
* No credentials required.
* Provides transiting data for confirmed planets and their associated host stars detected by the TESS telescope.

#### Source #3 - Planetary Habitable Worlds Catalog:
* Operated by the Habitable Worlds Catalog (HWC), maintained by the Planetary Habitability Laboratory (PHL) at the University of Puerto Rico at Arecibo. Important caveat, some properites contain large uncertainties in mesuaement due to observational/instrumental constraints of exoplanet oberservations.
* The data contains a user guide which escribes each column and its defintions in the dataset. Can be accessed here: https://phl.upr.edu/hwc/about
* For the access method, this will be using the Bulk CSV download using a URL link.
* The data is licensed under Creative Commons Attribution NonCommercial ShareAlike 3.0 Unported (CC BY-NC-SA 3.0). This can be referenced here: https://phl.upr.edu/phl-website-content-license and data must not be used for commercial use.
* Data can be republished.
* No credentials required.
* Provides planetary, stellar, Earth-Like Similarity (ESI), and habitability potential features for confirmed exoplanets

At least two sources with a relationship between them — that's a project requirement, and it's where the interesting problems live.

For each source, note anything a future reader would need: rate limits, pagination quirks, how far back the data goes, whether the license permits redistribution.

## How the pipeline works

Raw → cleaned → loaded → served. A few sentences, or a list of steps, describing what happens in what order and which script does it.

```
src/extract.py     pulls from the APIs, writes to data/raw/
src/transform.py   cleans, resolves identities, writes to data/processed/
src/load.py        loads into the database
src/app.py         the Dash app the deployment runs
```

Rename these however you like — just make sure the README matches what's actually there.

## Database

Which engine, how many tables, and what the relationship between them is.

**Documentation:** [{dbdocs.io URL}](https://dbdocs.io/ncq3dwvirginiaedu/exoplanet_habitability)

## Running this yourself

### What you need

Credentials for the sources listed above. Copy `.env.example` to `.env` and fill in your own values:

```
cp .env.example .env
```

Never commit `.env` — it's already in `.gitignore`. If you accidentally commit a real key, tell Prof. Kropko so it can be rotated. That's the actual fix; deleting the line doesn't remove it from the history.

### Running it

```
docker compose build
docker compose up
```

Say roughly how long a full run takes and what it writes. If there's a step that has to happen first — a database migration, an initial backfill — say so here.

### Running the tests

The validation checks run against `data/sample/`, so they work without credentials or a network:

```
pytest
```

## Repository layout

```
data/raw/          untouched source data, never edited
data/processed/    derived data, reproducible from raw
data/sample/       small committed sample the tests run against
src/               pipeline code
tests/             validation checks and unit tests
docs/              database documentation, notes
.env.example       every variable this project needs, with placeholder values
```

**`data/raw/` is deliberately not committed** if your raw data is large or its license prohibits redistribution. If that's your situation, delete this sentence and say instead where the raw data actually lives and how someone would obtain it.

## Limitations

What this data doesn't cover, what your entity matching probably missed, which numbers a reader shouldn't lean on. Being specific here is worth real points on the final report, and it's much easier to write in October, when you've just hit the problem, than in December.

## Use of generative AI

Claude Sonnet 5.5 was used to handle callback errors during the pipeline construction process. It was also used to verify formatting consistency for callback functions within the app.py file.

## License

GNU Affero General Public License v3.0 (GNU AGPLv3).
