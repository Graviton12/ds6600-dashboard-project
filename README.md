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
| NASA Exoplanet Archive | Provides planetary, stellar, and detection method features for confirmed exoplanets | Bulk CSV with TAP API Query | Public Domain (CC0) for NASA-led mission data |
| TESS Object of Interest (TOI) Catalog | Provides transiting data for confirmed planets and their associated host stars detected by the TESS telescope. | Bulk CSV with TAP API Query | Public Domain (CC0) for NASA-led mission data |
| Planetary Habitable Worlds Catalog | Provides planetary, stellar, Earth-Like Similarity (ESI), and habitability potential features for confirmed exoplanets. | Bulk CSV with TAP API Query | CC BY-NC-SA 3.0. Requires attribution, prohibits commercial use |

#### Source #1 - NASA Exoplanet Archive:
* Ooperated by the California Institute of Technology (CalTech), under contract with the National Aeronautics and Space Administration (NASA) under the Exoplanet Exploration Program.
* The data contains a codebook which states the variables and their definitions. The public URL can be accessed here: https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html?utm_source=chatgpt.com
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly funded NASA data service and unless stated, is licenced as Creative Commons 0 (CC0) with no restricitons. This can be referenced in: https://science.data.nasa.gov/about/license?utm_source=chatgpt.com as well as in: https://casrai.org/guides/nasa-exoplanet-archive and requests acknowledgment and citation when its data or services are used in published work. This can be refernced in: https://exoplanetarchive.ipac.caltech.edu/docs/acknowledge.html 
* Yes data can be republished.
* No credentials required.

#### Source #2 - TESS Object of Interest (TOI) Catalog:
* Operated by the TESS Science Office (TSO) at Massachusetts Institute of Technology (MIT), as part of NASA's Transiting Exoplanet Survey Satellite (TESS) mission.
* The data contains a user guide which describes each column and its defintions in the dataset. Can be accessed here: https://tess.mit.edu/toi-releases/toi-release-notes/
* For the access method, this will be using the Bulk CSV download through an API/TAP query using the astroquery module.
* Publicly released by TESS and MIT on the TESS Exoplanet Vetter platform. Acknowledgment and citation when its data or services are used in published work. This can be referenced in: https://tess.mit.edu/toi-releases/toi-release-notes/ 
* Data can be republished.
* No credentials required.

#### Source #3 - Planetary Habitable Worlds Catalog:
* Operated by the Habitable Worlds Catalog (HWC), maintained by the Planetary Habitability Laboratory (PHL) at the University of Puerto Rico at Arecibo. Important caveat, some properites contain large uncertainties in mesuaement due to observational/instrumental constraints of exoplanet oberservations.
* The data contains a user guide which escribes each column and its defintions in the dataset. Can be accessed here: https://phl.upr.edu/hwc/about
* For the access method, this will be using the Bulk CSV download using a URL link.
* The data is licensed under Creative Commons Attribution NonCommercial ShareAlike 3.0 Unported (CC BY-NC-SA 3.0). This can be referenced here: https://phl.upr.edu/phl-website-content-license and data must not be used for commercial use.
* Data can be republished.
* No credentials required.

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

Claude Sonnet 5.5 was used to verify formatting consistency for callback functions within the app.py file, particularly for indentations and for handling missing operators. 

## License

GNU Affero General Public License v3.0 (GNU AGPLv3).
