"""Run the data pulls, processing and database load for the exoplanet habitability project.

Usage (from the project root, where .env and data/ live):
    python exoplanet_pull_data.py                        # raw pulls + cleaning + 3NF tables
    python exoplanet_pull_data.py database               # create and fill PostgreSQL (Docker must be running)
    python exoplanet_pull_data.py toi_catalog process    # run only the named steps

Raw files land in data/raw/, cleaned tables in data/processed/. The three raw pulls
come first because 'process' reads them. The 'database' steps are opt-in because they
need the PostgreSQL container from compose.yaml to be up.
"""

import os
import sys
import time

from exoplanets import exoplanets

ex = exoplanets()

# (name, method to call, does everything after it depend on this step?, runs by default?)
steps = [
    ('habitable_worlds',        ex.get_habitable_worlds,        False, True),
    ('nasa_exoplanet_archive',  ex.get_nasa_exoplanet_archive,  False, True),
    ('toi_catalog',             ex.get_toi_catalog,             False, True),
    ('process',                 ex.make_exoplanet_data,         True,  True),
    ('tables',                  ex.make_tables,                 False, True),
    ('create_database',         ex.create_database,             True,  False),
    ('load_database',           ex.load_database,               False, False),
]


def main():
    requested = sys.argv[1:]
    known = [name for name, _, _, _ in steps]
    # 'database' is shorthand for both database steps
    requested = [x for r in requested for x in (['create_database', 'load_database'] if r == 'database' else [r])]
    unknown = [name for name in requested if name not in known]
    if unknown:
        print(f'Unknown step(s): {unknown}. Choose from: {known + ["database"]}')
        sys.exit(1)

    os.makedirs('data/raw', exist_ok=True)
    os.makedirs('data/processed', exist_ok=True)

    results = {}
    for name, method, required, default in steps:
        if (requested and name not in requested) or (not requested and not default):
            continue
        print(f'\n=== {name} ===')
        start = time.time()
        try:
            method()
            results[name] = f'done in {time.time() - start:.0f}s'
        except Exception as e:
            # one failed source shouldn't stop the others
            results[name] = f'FAILED: {type(e).__name__}: {e}'
            if required:
                print(f'{name} failed and later steps depend on it; stopping.')
                break

    print('\n=== Summary ===')
    for name, outcome in results.items():
        print(f'{name:<24} {outcome}')

    if any(outcome.startswith('FAILED') for outcome in results.values()):
        sys.exit(1)


if __name__ == '__main__':
    main()
