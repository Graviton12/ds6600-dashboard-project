# Exoplanet Potential Habitability and Earth-Like Similarity Dashboard

Data was pulled from the NASA Exoplanet Archive, Habitable Worlds catalog, and TESS Object of Interest (TOI) Catalog with a Prefect pipeline, cleaned and merged into a set of Third Normal Form (3NF) tables, and stored in a PostgreSQL database hosted on Neon, then the dashboard was deployed in Render. The dashboard provides a comprehensive view of exoplanet data trends, allowing users to make informed comparisons and assessments about Earth-like similarity and potential habitability in exoplanets based on planetary, stellar, orbital, transit, and detection features/parameters.  

**Live dashboard:** [[Exoplanet Potential Habitability and Earth-Like Similarity Dashboard Render URL]](https://exoplanet-habitability-htv5.onrender.com/)

---

## What this project does

As technological advancements have helped to increase the accuracy, efficiency, and speed of exoplanet detections, it has also outspaced our ability to effectively study and evaluate the properties of exoplanets in a scalable, reproducible, and comprehensive manner. This growing disparity highlights the need for accessible, data-driven tools that facilitate the exploration, analysis, and visualization of large-scale exoplanet datasets, motivating the development of this interactive dashboard. This is crucial towards current astronomy and astrophysical work tailored towards identifying Earth 2.0s and whether there may exist other planets potentially capable of harboring life. 

This dashboard will let users such students, educators, researchers, and those interested in astronomy/astrophysics/cosmology to explore the properties of confirmed exoplanets and their host stars. Users will be able to compare these properties with those of Earth and the Sun respectively to provide insight into Earth-Like similarity and potential habitability. by selecting a confirmed exoplanet to visualize its planetary features and host star's stellar features, along with transit and detection based features. The dashboard will contain dynamic visuals where users can visualize the relationships between key planetary and stellar features. This dashboard will not definitively classify an exoplanet as habitable or Earth-like. Rather, it is intended to serve as a preliminary screening and exploratory analysis tool, providing users with general insights into an exoplanet's potential habitability and similarity to Earth based on its observable and reported planetary properties. The use of the term "Earth-Like" in this dashboard refers to when a planet's Earth-Like Similarity Index (ESI) is 0.7 and above. It is also used when comparing its planetary features to Earth's.

## Data sources

| Source | What it provides | Access | License |
|---|---|---|---|
| NASA Exoplanet Archive | Provides planetary, stellar, and detection method features for confirmed exoplanets | Bulk CSV with TAP Query | Public Domain (CC0) for NASA-led mission data |
| TESS Object of Interest (TOI) Catalog | Provides transiting data for confirmed planets and their associated host stars detected by the TESS telescope. | Bulk CSV with TAP Query | Public Domain (CC0) for NASA-led mission data |
| Planetary Habitable Worlds Catalog | Provides planetary, stellar, Earth-Like Similarity (ESI), and habitability potential features for confirmed exoplanets. | Bulk CSV with TAP Query | CC BY-NC-SA 3.0. Requires attribution, prohibits commercial use |

#### Source #1 - NASA Exoplanet Archive:
* NASA Exoplanet Archive using TAP query with astroquery package in Python: https://exoplanetarchive.ipac.caltech.edu/ 
* Operated by the California Institute of Technology (CalTech), under contract with the National Aeronautics and Space Administration (NASA) under the Exoplanet Exploration Program.
* The data contains a codebook which states the variables and their definitions. The public URL can be accessed here: https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html?utm_source=chatgpt.com
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly funded NASA data service and unless stated, is licenced as Creative Commons 0 (CC0) with no restricitons. This can be referenced in: https://science.data.nasa.gov/about/license?utm_source=chatgpt.com as well as in: https://casrai.org/guides/nasa-exoplanet-archive and requests acknowledgment and citation when its data or services are used in published work. This can be referenced in: https://exoplanetarchive.ipac.caltech.edu/docs/acknowledge.html 
* Yes data can be republished.
* No credentials required.

#### Source #2 - TESS Object of Interest (TOI) Catalog:
* NASA Exoplanet Archive: TESS Objects of Interest (TOI) using TAP query with astroquery package in Python: https://exoplanetarchive.ipac.caltech.edu/ 
* Operated by the TESS Science Office (TSO) at Massachusetts Institute of Technology (MIT), as part of NASA's Transiting Exoplanet Survey Satellite (TESS) mission.
* The data contains a user guide which describes each column and its defintions in the dataset. Can be accessed here: https://tess.mit.edu/toi-releases/toi-release-notes/
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly released by TESS and MIT on the TESS Exoplanet Vetter platform. Acknowledgment and citation when its data or services are used in published work. This can be referenced in: https://tess.mit.edu/toi-releases/toi-release-notes/ 
* Data can be republished.
* No credentials required.

#### Source #3 - Planetary Habitable Worlds Catalog:
* Habitable Worlds Catalog using URL of download table: https://phl.upr.edu/hwc 
* Operated by the Habitable Worlds Catalog (HWC), maintained by the Planetary Habitability Laboratory (PHL) at the University of Puerto Rico at Arecibo. Important caveat, some properites contain large uncertainties in mesuaement due to observational/instrumental constraints of exoplanet oberservations.
* The data contains a user guide which escribes each column and its defintions in the dataset. Can be accessed here: https://phl.upr.edu/hwc/about
* For the access method, this will be using the Bulk CSV download using a URL link.
* The data is licensed under Creative Commons Attribution NonCommercial ShareAlike 3.0 Unported (CC BY-NC-SA 3.0). This can be referenced here: https://phl.upr.edu/phl-website-content-license and data must not be used for commercial use.
* Data can be republished.
* No credentials required.

## How the pipeline works

Raw → cleaned → loaded → served. The data work lives in one class (`exoplanets.py`). Two entry points run it: a plain script (`exoplanets_pull_data.py`) and a Prefect flow (`flow.py`).

1. **Extract**: three pulls write Parquet files to `data/raw/`.
   - **NASA Exoplanet Archive, Planetary Systems table**: queried through the archive's TAP service with `astroquery` (`NasaExoplanetArchive.query_criteria`). Selects the planetary systems table to access only relevant columns for this dashboard and keeps the default parameter set (`default_flag=1`).
   - **NASA Exoplanet Archive, TESS Objects of Interest (TOI) catalog**: queried through the archive's TAP service with `astroquery` (`NasaExoplanetArchive.query_criteria`). Selects the the TOI table for transit data to access only relevant columns for this dashboard.
   - **Habitable Worlds Catalog (PHL, University of Puerto Rico at Arecibo)**: no API. Read directly from the catalog's bulk CSV download URL with `pandas`
2. **Transform**: `make_exoplanet_data` cleans and merges the raw files into `data/processed/exoplanet_with_toi.csv`.
   - NASA and HWC are joined one-to-one on planet name, and only planets in both are kept.
   - TOI is left-joined on TIC ID plus orbital period.
   - Missing mass, radius and spectral type are filled from HWC.
   - Remaining spectral types are imputed from temperature, mass, radius and luminosity, then standardized.
   - `make_tables` then splits the result into six 3NF tables (`planet_data`, `stellar_data`, `habitable_data`, `planet_stellar_relation`, `transit_data`, `planet_detection_data`) as CSVs in `data/processed/`.
3. **Load**: `create_database` drops and recreates the `exoplanet_habitability` database in the local PostgreSQL container. `load_database` writes the six tables and adds the primary and foreign keys.
4. **Deploy**: the Prefect flow dumps the local database with `pg_dump` and restores it into Neon with `pg_restore`.
5. **Serve**: the Dash app reads from Neon and is containerized for deployment.

```
exoplanets.py                 class with every pipeline step (pull data, clean data, create data tables, create database, load database)
exoplanets_pull_data.py       runs the steps in order from the command line
flow.py                       Prefect flow: same steps in parallel, then Docker, load and Neon deploy
app.py                        the Dash dashboard (reads from Neon via NEON_DATABASE_URL_POOLED)
exoplanet_habitability.dump   snapshot of the finished database (written by flow.py, restored into Neon)
compose.yaml                  local PostgreSQL 18 container (plus the dashboard app container)
Dockerfile                    builds the dashboard image (installs requirements.txt, runs app.py on port 8050)
requirements.txt              dashboard dependencies
requirements-pipeline.txt     pipeline dependencies
```

### Running pipeline

```bash
python exoplanets_pull_data.py             # raw pulls + cleaning + 3NF tables
python exoplanets_pull_data.py database    # create and load the local database (needs the Postgres container up)
python flow.py                             # full orchestrated run, including the Neon deploy
python app.py                              # launch the dashboard locally
```

The Prefect flow runs the three pulls in parallel. Cleaning waits for all three, and table-building waits for cleaning. Docker starts right away alongside the data work. Database creation waits for the tables and Docker, loading waits for creation, and the Neon dump and restore run last.

## Database

The data is stored in a PostgreSQL 18 database (`exoplanet_habitability`) made up of six normalized (3NF) tables. It runs locally in Docker and is deployed on Neon for the dashboard. `planet_data` and `stellar_data` are the two parent tables, keyed by `planet_name` and `host_star_name`. `habitable_data`, `planet_detection_data`, `planet_stellar_relation` and `transit_data` each have one row per planet and reference `planet_data` through `planet_name`. `planet_stellar_relation` and `transit_data` also reference `stellar_data` through `host_star_name`, which links each planet to its host star. Many planets can share one host star.

**Documentation:** [{dbdocs.io URL for exoplanet_habitability database}](https://dbdocs.io/ncq3dwvirginiaedu/exoplanet_habitability)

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

Claude Sonnet 5.5 was used to verify formatting consistency for callback functions within the app.py file, particularly for indentations and for handling missing operators. 

## License

GNU Affero General Public License v3.0 (GNU AGPLv3).
