import numpy as np
import pandas as pd
pd.options.mode.copy_on_write = True
import requests
import json
import dotenv
import os
import time
import yaml
import psycopg
from sqlalchemy import create_engine, text

# The Spectral-type imputation rules (Based off of constraints from lab 4).
# Each rule: (label, temperature, mass, radius, luminosity, extra equality conditions).
# Every range is (low, high) with low inclusive and high exclusive; None means unbounded.
# Rules are applied IN ORDER and only fill rows whose spectral_type is still missing, so an earlier rule wins over a later one.
_T = 'stellar_effective_temp_k'
_M = 'stellar_mass_solar_mass'
_R = 'stellar_rad_solar_rad'
_L = 'S_LUMINOSITY'
SPECTRAL_RULES = [
    # Main sequence (V)
    ('OV',  (30000, None),   (16, None),   (6.6, None),   (30000, None),  {}),
    ('BV',  (10000, 30000),  (2.1, 16),    (1.8, 6.6),    (25, 30000),    {}),
    ('AV',  (7500, 10000),   (1.4, 2.2),   (1.4, 2.5),    (5, 25),        {}),
    ('FV',  (6000, 7500),    (0.8, 1.45),  (0.8, 2.2),    (0.9, 6.2),     {}),
    ('GV',  (5200, 6000),    (0, 1.4),     (0, 2.3),      (0, 3.7),       {}),
    ('KV',  (3600, 5200),    (0.16, 1.1),  (0.17, 1.5),   (0, 0.9),       {}),
    ('MV',  (2500, 3700),    (None, 0.58), (None, 0.63),  (0, 0.08),      {}),
    # Sub giants (IV)
    ('BIV', (10000, 30000),  (3, 16),      (3, 10),       (100, 20000),   {}),
    ('AIV', (7500, 10000),   (1.5, 3),     (2, 4),        (10, 60),       {}),
    ('FIV', (6000, 7500),    (1.2, 2),     (1.2, 5),      (4, 20),        {}),
    ('GIV', (5200, 6000),    (1, 1.6),     (1.45, 6),     (2, 10),        {}),
    ('KIV', (3700, 5200),    (0.8, 2.6),   (1.5, 8),      (1, 25),        {}),
    # Giants (III)
    ('OIII', (30000, None),  (20, None),   (15, None),    (100000, None), {}),
    ('BIII', (10000, 30000), (5, 20),      (5, 20),       (1000, 100000), {}),
    ('AIII', (7000, 10000),  (2, 5),       (5, 15),       (50, 500),      {}),
    ('FIII', (6000, 7000),   (1.5, 3),     (5, 20),       (20, 200),      {}),
    ('GIII', (5000, 6000),   (0, 3),       (8, 30),       (30, 300),      {}),
    ('KIII', (3900, 5000),   (0, 3.8),     (8, 51),       (30, 930),      {}),
    ('MIII', (2800, 3900),   (1, 5),       (20, 200),     (3, 30),        {}),
    # White dwarf, hot subdwarf B, HW Virginis eclipsing binary
    ('WD',     (4700, 16000),  (None, 0.7),  (None, 0.016), (None, 0.01), {}),
    ('sdB',    (29000, 40000), (0.4, 0.6),   (0.1, 0.25),   (23, 85),     {}),
    ('HW Vir', (29000, 40000), (0.4, 0.5),   (0.1, 0.21),   (23, 85),     {'star_number_per_system': 2}),
]

# Typos and disputed spectral types, replaced by exact match (lab 4)
SPECTRAL_PATTERN_MAP = {
    'M/M': 'M', 'K/M': 'M', 'M-L': 'M', 'F-F': 'F', 'F/F': 'F', 'G/G': 'G',
    'F/G': 'G', 'G/F': 'G', 'G-K': 'G', 'G/K': 'G', 'A/F': 'F', 'A-A': 'A',
    'B-A': 'A', 'KV/MV': 'MV', 'MV-MV': 'MV', 'FV-GV': 'GV', 'Be/AO': 'AV',
    'KeV': 'KV', 'mV': 'MV', 'KIII(M)': 'KIII', 'G/IV': 'GIV', 'M-V': 'MV',
    'M/V': 'MV', 'K/V': 'KV', 'KIII/IV': 'KIII', 'KIII-IV': 'KIII',
    'K/IV': 'KIV', 'K/III': 'KIII', 'K/KV': 'KV', 'K-KV': 'KV', 'KV-KV': 'KV',
    'M/-V': 'MV', 'M-M': 'M', 'M/-': 'M', 'M-': 'M', 'K-MV': 'MV',
    'M(/-)V': 'MV', 'K-K': 'K', 'KIIIvar': 'KIII', 'MV:': 'MV', 'GIV(G)': 'GIV',
    'GVvar': 'GV', 'G/V': 'GV', 'KV(P)': 'KV', 'FVCH': 'FV', 'AVe': 'AV',
    'Ke': 'KV', 'MVe': 'MV', 'Me': 'M', 'sdBV': 'sdB', 'BVne': 'BV',
    'BIVne': 'BIV', 'KIIIbFe-': 'KIIIb', 'BIVn': 'BIV', 'G-V': 'GV',
    'GVFe-CH-': 'GV', 'GVCN': 'GV',
}


class exoplanets:

# ENV variables and user agent 
# will run whenever you write ex = exoplanets() in a python or jupyter notebook file
    def __init__(self):
        # It loads .env and reads the Postgres password
        dotenv.load_dotenv()
        self.POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD')
        # reads the database host. This is localhost on your computer, or postgres inside the Docker app container
        # 'localhost' when running on your computer; 'postgres' (the compose service name) when running inside the app container
        self.POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'localhost')
        self.POSTGRES_PORT = os.getenv('POSTGRES_PORT', '5432')
        self.POSTGRES_USER = os.getenv('POSTGRES_USER', 'postgres')
        # builds a User-Agent string that identifies your project to the websites you download from, using your GitHub URL
        self.dbname = 'exoplanet_habitability'
        self.botname = 'exoplanets'
        self.version = '0.0'
        self.github = 'https://github.com/Graviton12/ds6600-dashboard-project' 
        self.useragent = f'{self.botname}/{self.version} ({self.github}) python-requests/{requests.__version__}'
        self.headers = {'User-Agent': self.useragent}

        # It sets the folders data/raw and data/processed
        self.raw_dir = 'data/raw'
        self.processed_dir = 'data/processed'

        # self.tables maps each database table name to its CSV file.
        # processed 3NF table name -> csv file name (table names from lab 5 database)
        self.tables = {
            'planet_data': 'planet_parameters_data.csv',
            'stellar_data': 'stellar_parameters_data.csv',
            'habitable_data': 'habitable_parameters_data.csv',
            'planet_stellar_relation': 'planet_stellar_relation_parameters_data.csv',
            'transit_data': 'transit_parameters_data.csv',
            'planet_detection_data': 'planet_detection_data.csv',
        }

    def _ensure_dirs(self):
        os.makedirs(self.raw_dir, exist_ok=True)
        os.makedirs(self.processed_dir, exist_ok=True)

    # astropy masked strings come through as ''; convert '' to real missing values
    def _blank_to_na(self, df):
        str_cols = df.select_dtypes(include=['object', 'string']).columns
        df[str_cols] = df[str_cols].apply(lambda c: c.str.strip().replace('', pd.NA))
        return df

# Raw data acquisition
## Habitable Worlds Catalog (PHL, University of Puerto Rico at Arecibo)
    def get_habitable_worlds(self):
        self._ensure_dirs()
        url = 'https://www.hpcf.upr.edu/~abel/phl/hwc/data/hwc.csv'
        hwc = pd.read_csv(url, storage_options=self.headers)
        hwc.to_parquet(f'{self.raw_dir}/habitable_worlds.parquet', index=False)
        return hwc

## NASA Exoplanet Archive: Planetary Systems table (default parameter set only)
    def get_nasa_exoplanet_archive(self):
        from astroquery.ipac.nexsci.nasa_exoplanet_archive import NasaExoplanetArchive
        self._ensure_dirs()
        tbl = NasaExoplanetArchive.query_criteria(
            table='ps',
            select='''
                pl_name, hostname, tic_id, default_flag, sy_snum, sy_pnum,
                discoverymethod, disc_year, disc_facility, soltype,
                pl_controv_flag, pl_refname, pl_orbper, pl_orbpererr1,
                pl_orbpererr2, pl_orbperlim, pl_orbsmax, pl_orbsmaxerr1,
                pl_orbsmaxerr2, pl_orbsmaxlim, pl_rade, pl_radeerr1,
                pl_radeerr2, pl_radelim, pl_radj, pl_radjerr1, pl_radjerr2,
                pl_radjlim, pl_bmasse, pl_bmasseerr1, pl_bmasseerr2,
                pl_bmasselim, pl_bmassj, pl_bmassjerr1, pl_bmassjerr2,
                pl_bmassjlim, pl_bmassprov, pl_orbeccen, pl_orbeccenerr1,
                pl_orbeccenerr2, pl_orbeccenlim, pl_insol, pl_insolerr1,
                pl_insolerr2, pl_insollim, pl_eqt, pl_eqterr1, pl_eqterr2,
                pl_eqtlim, ttv_flag, st_refname, st_spectype, st_teff,
                st_tefferr1, st_tefferr2, st_tefflim, st_rad, st_raderr1,
                st_raderr2, st_radlim, st_mass, st_masserr1, st_masserr2,
                st_masslim, st_met, st_meterr1, st_meterr2, st_metlim,
                st_metratio, st_logg, st_loggerr1, st_loggerr2, st_logglim,
                sy_refname, rastr, ra, decstr, dec, sy_dist, sy_disterr1,
                sy_disterr2, sy_vmag, sy_vmagerr1, sy_vmagerr2, sy_kmag,
                sy_kmagerr1, sy_kmagerr2, sy_gaiamag, sy_gaiamagerr1,
                sy_gaiamagerr2, rowupdate, pl_pubdate, releasedate
            ''',
            where='default_flag=1')
        nasa = self._blank_to_na(tbl.to_pandas())
        nasa.to_parquet(f'{self.raw_dir}/nasa_exoplanet_archive.parquet', index=False)
        return nasa

## TESS Object of Interest (TOI) catalog
    def get_toi_catalog(self):
        from astroquery.ipac.nexsci.nasa_exoplanet_archive import NasaExoplanetArchive
        self._ensure_dirs()
        toi = NasaExoplanetArchive.query_criteria(
            table='toi',
            select='tid, toi, tfopwg_disp, pl_orbper, pl_tranmid, pl_trandurh, pl_trandep')
        toi = self._blank_to_na(toi.to_pandas())
        toi.to_parquet(f'{self.raw_dir}/toi_catalog.parquet', index=False)
        return toi

# Cleaning and merging (raw -> exoplanet_with_toi.csv)
    def _clean_nasa(self, nasa):
        rename = {'pl_name': 'planet_name',
                  'hostname': 'host_star_name',
                  'st_spectype': 'spectral_type',
                  'sy_snum': 'star_number_per_system',
                  'discoverymethod': 'discovery_method',
                  'disc_year': 'year_of_discovery',
                  'disc_facility': 'discovery_facility',
                  'pl_insol': 'planet_insolation_flux',
                  'pl_orbper': 'orbital_period_day',
                  'pl_orbsmax': 'orbit_semi_major_axis_au',
                  'pl_rade': 'planet_rad_earth_rad',
                  'pl_bmasse': 'planet_mass_earth_mass',
                  'pl_orbeccen': 'orbital_eccentricity',
                  'pl_eqt': 'planet_equil_temp_k',
                  'st_teff': 'stellar_effective_temp_k',
                  'st_rad': 'stellar_rad_solar_rad',
                  'st_mass': 'stellar_mass_solar_mass',
                  'st_met': 'stellar_metallicity',
                  'st_metratio': 'stellar_metallicity_ratio',
                  'st_logg': 'stellar_surf_grav',
                  'sy_dist': 'distance_parsec',
                  'ra': 'right_ascension_dec_deg',
                  'dec': 'declination_dec_deg'}
        # keep only the columns we use (everything else, e.g. error bars, is dropped)
        nasa = nasa[[c for c in nasa.columns if c in rename or c == 'tic_id']]
        nasa = nasa.rename(columns=rename)
        # 'TIC 12345' -> 12345 as a nullable integer
        tic = nasa['tic_id'].astype('string').str.replace('TIC', '', regex=False).str.strip()
        nasa['tic_id'] = pd.to_numeric(tic.replace('', pd.NA), errors='coerce').astype('Int64')
        return nasa

    def _clean_hwc(self, hwc):
        # keep mass, radius and spectral type only to fill gaps in the NASA columns
        keep = ['P_NAME', 'P_MASS', 'P_RADIUS', 'S_TYPE', 'S_AGE', 'S_LUMINOSITY', 'S_MAG',
                'P_ESCAPE', 'P_POTENTIAL', 'P_GRAVITY', 'P_DENSITY',
                'S_HZ_OPT_MIN', 'S_HZ_OPT_MAX', 'S_HZ_CON_MIN', 'S_HZ_CON_MAX',
                'S_SNOW_LINE', 'S_TIDAL_LOCK', 'P_HABZONE_OPT', 'P_HABZONE_CON',
                'P_TEMP_SURF', 'P_TYPE', 'P_TYPE_TEMP', 'P_HABITABLE', 'P_ESI']
        return hwc[keep]

    def _clean_toi(self, toi):
        toi = toi.rename(columns={'tid': 'TIC',
                                  'toi': 'Full_TOI_ID',
                                  'tfopwg_disp': 'TOI_disposition',
                                  'pl_orbper': 'orbital_period_days',
                                  'pl_tranmid': 'transit_midpoint',
                                  'pl_trandurh': 'transit_duration_hr',
                                  'pl_trandep': 'transit_depth_ppm'})
        toi['TIC'] = toi['TIC'].astype('Int64')
        return toi

    def _merge_sources(self, nasa, hwc, toi):
        # NASA archive + Habitable Worlds Catalog: one-to-one on planet name
        merged = pd.merge(nasa, hwc,
                          left_on='planet_name', right_on='P_NAME',
                          how='outer', validate='one_to_one', indicator='matched')
        print(merged['matched'].value_counts().to_string())
        merged = merged[merged['matched'] == 'both'].copy()   # keep planets present in both

        # + TOI catalog: many planets per TIC ID, matched on TIC ID and orbital period
        merged['orbital_period_rounded'] = merged['orbital_period_day'].round(4)
        toi['orbital_period_rounded'] = toi['orbital_period_days'].round(4)
        toi_valid = toi[toi['TIC'].notna() & toi['orbital_period_rounded'].notna()].copy()
        # the TOI catalog updates live; guard the many-to-one check against new duplicate keys
        before = len(toi_valid)
        toi_valid = toi_valid.drop_duplicates(subset=['TIC', 'orbital_period_rounded'])
        if len(toi_valid) < before:
            print(f'Dropped {before - len(toi_valid)} TOI rows with a repeated TIC + orbital period')
        return pd.merge(merged, toi_valid,
                        left_on=['tic_id', 'orbital_period_rounded'],
                        right_on=['TIC', 'orbital_period_rounded'],
                        how='left', validate='many_to_one')

    def _impute_from_hwc(self, df):
        # fill gaps in the NASA columns with the Habitable Worlds Catalog values
        df['spectral_type'] = df['spectral_type'].fillna(df['S_TYPE'])
        df['planet_mass_earth_mass'] = df['planet_mass_earth_mass'].fillna(df['P_MASS'])
        df['planet_rad_earth_rad'] = df['planet_rad_earth_rad'].fillna(df['P_RADIUS'])
        drop = ['S_TYPE', 'P_MASS', 'P_RADIUS', 'P_NAME', 'TIC', 'matched',
                'orbital_period_rounded', 'orbital_period_days']
        return df.drop(columns=drop, errors='ignore')

    def _impute_spectral_type(self, df):
        # a star must have temperature, mass, radius and luminosity to be classified
        can_classify = df[[_T, _M, _R, _L]].notna().all(axis=1)
        for label, t, m, r, l, equals in SPECTRAL_RULES:
            mask = can_classify & df['spectral_type'].isna()
            for col, (lo, hi) in zip([_T, _M, _R, _L], [t, m, r, l]):
                if lo is not None:
                    mask &= df[col] >= lo
                if hi is not None:
                    mask &= df[col] < hi
            for col, value in equals.items():
                mask &= df[col] == value
            df.loc[mask, 'spectral_type'] = label
        return df

    def _clean_spectral_type(self, s):
        s = s.astype('string')
        # disputed luminosity class, e.g. IV/V or IV-V -> IV
        s = s.str.replace(r'\b(VII|VI|IV|V|III|II|I)(?:[\/-](VII|VI|IV|V|III|II|I))\b', r'\1', regex=True)
        s = s.str.replace(r'DC|DQ', 'WD', regex=True)    # white dwarf subtypes
        s = s.str.replace(r'.*VI.*', 'SD', regex=True)   # luminosity class VI = subdwarf
        s = s.str.replace(r'\s+', '', regex=True)        # white space
        s = s.str.replace(r'[\d\.]+', '', regex=True)    # numbers and dots
        s = s.str.replace(r'[+]', '', regex=True)
        return s.replace(SPECTRAL_PATTERN_MAP)

    def make_exoplanet_data(self):
        self._ensure_dirs()
        nasa = self._clean_nasa(pd.read_parquet(f'{self.raw_dir}/nasa_exoplanet_archive.parquet'))
        hwc = self._clean_hwc(pd.read_parquet(f'{self.raw_dir}/habitable_worlds.parquet'))
        toi = self._clean_toi(pd.read_parquet(f'{self.raw_dir}/toi_catalog.parquet'))

        exo = self._merge_sources(nasa, hwc, toi)
        exo = self._impute_from_hwc(exo)
        exo = self._impute_spectral_type(exo)
        exo['spectral_type'] = self._clean_spectral_type(exo['spectral_type'])
        exo.to_csv(f'{self.processed_dir}/exoplanet_with_toi.csv', index=False)
        return exo

# Organize processed data into 3NF tables
    def make_tables(self):
        exo = pd.read_csv(f'{self.processed_dir}/exoplanet_with_toi.csv',
                          dtype={'tic_id': 'Int64'})

        planet_data = exo[['planet_name', 'planet_rad_earth_rad', 'planet_mass_earth_mass',
                           'planet_insolation_flux', 'planet_equil_temp_k', 'distance_parsec',
                           'P_ESCAPE', 'P_POTENTIAL', 'P_GRAVITY', 'P_DENSITY', 'P_TEMP_SURF',
                           'P_TYPE', 'P_TYPE_TEMP']]

        # one row per host star (the merged data has one row per planet)
        stellar_data = exo[['host_star_name', 'spectral_type', 'stellar_effective_temp_k',
                            'stellar_rad_solar_rad', 'stellar_mass_solar_mass',
                            'stellar_metallicity', 'stellar_metallicity_ratio',
                            'stellar_surf_grav', 'right_ascension_dec_deg',
                            'declination_dec_deg', 'S_AGE', 'S_LUMINOSITY', 'S_MAG']]
        stellar_data = stellar_data.drop_duplicates(subset=['host_star_name'], keep='first')

        habitable_data = exo[['planet_name', 'S_HZ_OPT_MIN', 'S_HZ_OPT_MAX', 'S_HZ_CON_MIN',
                              'S_HZ_CON_MAX', 'P_HABZONE_OPT', 'P_HABZONE_CON',
                              'P_HABITABLE', 'P_ESI']]

        planet_stellar_relation = exo[['planet_name', 'host_star_name', 'star_number_per_system',
                                       'orbital_period_day', 'orbit_semi_major_axis_au',
                                       'orbital_eccentricity', 'S_SNOW_LINE', 'S_TIDAL_LOCK']]

        transit_data = exo[['planet_name', 'host_star_name', 'tic_id', 'Full_TOI_ID',
                            'TOI_disposition', 'transit_midpoint', 'transit_duration_hr',
                            'transit_depth_ppm']]

        planet_detection_data = exo[['planet_name', 'discovery_method', 'year_of_discovery',
                                     'discovery_facility']]

        for name, df in [('planet_data', planet_data),
                         ('stellar_data', stellar_data),
                         ('habitable_data', habitable_data),
                         ('planet_stellar_relation', planet_stellar_relation),
                         ('transit_data', transit_data),
                         ('planet_detection_data', planet_detection_data)]:
            df.to_csv(f'{self.processed_dir}/{self.tables[name]}', index=False)

# PostgreSQL
    def create_database(self):
        # connect to the server's default database to (re)create ours
        dbserver = psycopg.connect(user=self.POSTGRES_USER,
                                   password=self.POSTGRES_PASSWORD,
                                   host=self.POSTGRES_HOST,
                                   port=self.POSTGRES_PORT,
                                   autocommit=True)
        cursor = dbserver.cursor()
        cursor.execute(f'DROP DATABASE IF EXISTS {self.dbname} WITH (FORCE)')
        cursor.execute(f'CREATE DATABASE {self.dbname}')
        dbserver.close()

    def get_engine(self):
        return create_engine(f'postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}'
                             f'@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.dbname}')

    def load_database(self):
        engine = self.get_engine()
        int_cols = ['tic_id', 'year_of_discovery', 'star_number_per_system']
        for table, filename in self.tables.items():   # parents (planet_data, stellar_data) first
            df = pd.read_csv(f'{self.processed_dir}/{filename}')
            for col in int_cols:
                if col in df.columns:
                    df[col] = df[col].astype('Int64')
            df.to_sql(table, con=engine, chunksize=1000, index=False, if_exists='replace')

        # to_sql creates plain tables, so add the keys from the ER diagram afterwards
        constraints = [
            'ALTER TABLE planet_data ADD PRIMARY KEY (planet_name)',
            'ALTER TABLE stellar_data ADD PRIMARY KEY (host_star_name)',
            'ALTER TABLE habitable_data ADD PRIMARY KEY (planet_name)',
            'ALTER TABLE planet_stellar_relation ADD PRIMARY KEY (planet_name)',
            'ALTER TABLE transit_data ADD PRIMARY KEY (planet_name)',
            'ALTER TABLE planet_detection_data ADD PRIMARY KEY (planet_name)',
            'ALTER TABLE habitable_data ADD FOREIGN KEY (planet_name) REFERENCES planet_data (planet_name)',
            'ALTER TABLE planet_detection_data ADD FOREIGN KEY (planet_name) REFERENCES planet_data (planet_name)',
            'ALTER TABLE planet_stellar_relation ADD FOREIGN KEY (planet_name) REFERENCES planet_data (planet_name)',
            'ALTER TABLE planet_stellar_relation ADD FOREIGN KEY (host_star_name) REFERENCES stellar_data (host_star_name)',
            'ALTER TABLE transit_data ADD FOREIGN KEY (planet_name) REFERENCES planet_data (planet_name)',
            'ALTER TABLE transit_data ADD FOREIGN KEY (host_star_name) REFERENCES stellar_data (host_star_name)',
        ]
        with engine.begin() as conn:
            for statement in constraints:
                conn.execute(text(statement))

    def query(self, sql):
        # run a SQL query against the database and return a DataFrame
        with self.get_engine().connect() as conn:
            return pd.read_sql_query(text(sql), con=conn)

# Document data
    def pandas_df_to_dbml(self, df: pd.DataFrame, table_name: str) -> str:
        dbml_string = f"Table {table_name} {{\n"
        for column_name, column_type in df.dtypes.items():
            dbml_type = self.map_pandas_dtype_to_dbml_type(column_type)
            dbml_string += f"  {column_name} {dbml_type}\n"
        dbml_string += "}\n"
        return dbml_string

    def map_pandas_dtype_to_dbml_type(self, dtype) -> str:
        dtype_name = str(dtype)
        if "int" in dtype_name:
            return "int"
        if "float" in dtype_name:
            return "float"
        if "datetime" in dtype_name:
            return "datetime"
        return "varchar"

# Upload to Docker Database
    
    # Create new exoplanet_habitability Database
    def create_new_database(self):
        dbserver = psycopg.connect(
            user = 'postgres',
            password = self.POSTGRES_PASSWORD,
            host = 'localhost',
            port = '5432')
        dbserver.autocommit = True
        cursor = dbserver.cursor()
        try:
            cursor.execute('CREATE DATABASE exoplanet_habitability')
        except:
            cursor.execute('DROP DATABASE exoplanet_habitability')
            cursor.execute('CREATE DATABASE exoplanet_habitability')


    # Docker compose up
    def data_to_postgres(self):
        engine = create_engine(self.engine)
        tables = ['habitable_data', 'planet_data', 'planet_detection_data', 'planet_stellar_relation', 'stellar_data', 'transit_data']
        for t in tables:
            data = pd.read_csv(f'data/processed/{t}.csv')
            data.to_sql(f'{t}', con=engine, index=False, chunksize=1000, if_exists='replace')
    