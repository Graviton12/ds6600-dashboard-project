# orchestration allows us to conduct the following tasks in parallel rather than sequentially:
# this is the exoplanets orchestration flow

# Dependencies: the flow uses wait_for:
# The three pulls run in parallel.
# make_exoplanet_data waits for all three.
# make_tables waits for make_exoplanet_data.
# docker_launch starts right away, alongside the data work.
# create_database waits for make_tables and Docker.
# load_database waits for create_database, then the Neon dump and restore

from prefect import flow, task
from exoplanets import exoplanets
ex = exoplanets()

import subprocess

# 1. Raw data pull from multiple sources

extract_habitable_worlds = task(ex.get_habitable_worlds, name='get_habitable_worlds', retries=2, retry_delay_seconds=60)
extract_nasa_exoplanet_archive = task(ex.get_nasa_exoplanet_archive, name='get_nasa_exoplanet_archive', retries=2, retry_delay_seconds=60)
extract_toi_catalog = task(ex.get_toi_catalog, name='get_toi_catalog', retries=2, retry_delay_seconds=60)

# 2. Data transformation and cleaning into 3NF

make_exoplanet_data = task(ex.make_exoplanet_data, name='make_exoplanet_data')
make_tables = task(ex.make_tables, name='make_tables')

# 3. Used Docker to launch postgres (docker compose up)
## command line: docker compose up -d --wait postgres

@task
def docker_launch():
    result = subprocess.run(['docker', 'compose', 'up', '-d', '--wait', 'postgres'], capture_output=True, text=True)
    print(result.stdout + result.stderr)
    return result.check_returncode()

# 4. Created a new (empty) database called exoplanet_habitability 

create_database = task(ex.create_database, name='create_database')

# 5. Loaded the transformed data into the exoplanet_habitability database

load_database = task(ex.load_database, name='load_database')

# 6. Deployed to Neon

@task
def deploy_neon_dump():
    with open('exoplanet_habitability.dump', 'wb') as dump:
        result = subprocess.run(['docker', 'compose', 'exec', '-T', 'postgres',
                                 'pg_dump', '-U', 'postgres', '-d', 'exoplanet_habitability', '-Fc', '-v'],
                                stdout=dump, stderr=subprocess.PIPE,
                                encoding='utf-8', errors='replace')
    print(result.stderr)
    result.check_returncode()

@task
def deploy_neon_restore():
    with open('exoplanet_habitability.dump', 'rb') as dump:   # replaces "< exoplanet_habitability.dump"
        result = subprocess.run(['docker', 'compose', 'exec', '-T', 'postgres', 'sh', '-c',
                                 'pg_restore -v --no-owner --no-privileges --clean --if-exists '
                                 '--single-transaction -d "$NEON_DATABASE_URL_UNPOOLED"'],
                                stdin=dump, capture_output=True,
                                encoding='utf-8', errors='replace')
    print(result.stdout + result.stderr)
    result.check_returncode()

# 7. Orchestration flow

@flow(name='exoplanets-pipeline', log_prints=True)
def exoplanets_pipeline():

    # the three raw pulls don't depend on each other, so they run in parallel
    habitable_worlds = extract_habitable_worlds.submit()
    nasa_archive = extract_nasa_exoplanet_archive.submit()
    toi_catalog = extract_toi_catalog.submit()

    # cleaning reads all three raw files; the 3NF tables read the cleaned file
    processed_exoplanets = make_exoplanet_data.submit(wait_for=[habitable_worlds, nasa_archive, toi_catalog])
    processed_tables = make_tables.submit(wait_for=[processed_exoplanets])

    # docker can start while the data is still being pulled and processed
    docker = docker_launch.submit()
    new_db = create_database.submit(wait_for=[processed_tables, docker])

    to_postgres = load_database.submit(wait_for=[new_db])

    neon_dump = deploy_neon_dump.submit(wait_for=[to_postgres])
    neon_restore = deploy_neon_restore.submit(wait_for=[neon_dump])
    neon_restore.result()

if __name__ == '__main__':
    exoplanets_pipeline()
