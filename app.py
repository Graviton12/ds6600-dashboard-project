# -- imports for the dashboard application
import numpy as np
import pandas as pd
import os
import psycopg
#import dotenv
from sqlalchemy import create_engine, text

import plotly.express as px
import plotly.figure_factory as ff
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import matplotlib.pyplot as plt

import dash
from dash import dcc, html, Dash
from dash.dependencies import Input, Output
import dash_bootstrap_components as dbc

# -- Connect to our deployed Neon DB
#dotenv.load_dotenv()
NEON_DATABASE_URL_POOLED = os.getenv('NEON_DATABASE_URL_POOLED')
NEON_DATABASE_URL_POOLED = NEON_DATABASE_URL_POOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_POOLED, pool_pre_ping=True)

# -- Create features we will need (using SQL) that won't change depending on what the user does
# Allow the user to select the planet name, host star, planet type, and planet type temp
myquery = """
SELECT p.planet_name,
       p."P_TYPE",
       p."P_TYPE_TEMP",
       psr.host_star_name
FROM planet_data p
JOIN planet_stellar_relation psr
    ON p.planet_name = psr.planet_name
ORDER BY p.planet_name
""" 

# -- Create a dropdown for the user to select the planet name, host star, planet type, and planet type temp
dropdown_df = pd.read_sql_query(myquery, con=engine).fillna('unknown')

display_planets = [f'{planet} ({star}, {ptype}, {temp})'
                   for planet, star, ptype, temp in zip(dropdown_df['planet_name'],
                                                        dropdown_df['host_star_name'],
                                                        dropdown_df['P_TYPE'],
                                                        dropdown_df['P_TYPE_TEMP'])]
                                                        
# Create the dropdown options for the user to select a planet
dropdown_options = [{'label': label, 'value': name}
                    for name, label in zip(dropdown_df['planet_name'], display_planets)]

# Set the default planet for the dropdown
default_planet = 'Kepler-452 b'
if default_planet not in dropdown_df['planet_name'].values:   # fall back if it isn't in the data
    default_planet = dropdown_options[0]['value']

# -- Host star data for the metallicity plot (loaded once; one row per host star, indexed by star name)
stars = (pd.read_sql_query('SELECT * FROM stellar_data', con=engine)
         .drop_duplicates('host_star_name')
         .set_index('host_star_name'))
stars['stellar_metallicity'] = pd.to_numeric(stars['stellar_metallicity'], errors='coerce')

# which host star each planet orbits, and the stars that can be added to the comparison
planet_hosts = {planet: star for planet, star in zip(dropdown_df['planet_name'], dropdown_df['host_star_name'])
                if star != 'unknown'}
MAX_COMPARE = 10     # most comparison stars a user can add to the metallicity plot
compare_host_options = sorted(stars.index[np.isfinite(stars['stellar_metallicity'])])

# -- Fields shown in the planet profile table: (database column, display label)
PLANET_FIELDS = [
    ('host_star_name',         'Host star'),
    ('year_of_discovery',      'Discovery year'),
    ('discovery_method',       'Discovery method'),
    ('discovery_facility',     'Discovery facility'),
    ('P_TYPE',                 'Planet type'),
    ('P_TYPE_TEMP',            'Temperature class'),
    ('planet_rad_earth_rad',   'Radius (Earth radii)'),
    ('planet_mass_earth_mass', 'Mass (Earth masses)'),
    ('planet_equil_temp_k',    'Equilibrium temperature (K)'),
    ('planet_insolation_flux', 'Insolation flux (Earth = 1)'),
    ('P_TEMP_SURF',            'Surface temperature'),
    ('P_DENSITY',              'Density (Earth = 1)'),
    ('P_GRAVITY',              'Gravity (Earth = 1)'),
    ('P_ESCAPE',               'Escape velocity (Earth = 1)'),
    ('P_POTENTIAL',            'Gravitational potential (Earth = 1)'),
    ('distance_parsec',        'Distance from Earth (parsecs)'),
]

# -- Fields shown in the host star profile table: (database column, display label)
STAR_FIELDS = [
    ('host_star_name',            'Host star'),
    ('spectral_type',             'Spectral type'),
    ('stellar_effective_temp_k',  'Effective temperature (K)'),
    ('stellar_rad_solar_rad',     'Radius (Solar radii)'),
    ('stellar_mass_solar_mass',   'Mass (Solar masses)'),
    ('S_LUMINOSITY',              'Luminosity (Sun = 1)'),
    ('S_AGE',                     'Age (Gyr)'),
    ('stellar_metallicity',       'Metallicity (dex)'),
    ('stellar_metallicity_ratio', 'Metallicity ratio'),
    ('stellar_surf_grav',         'Surface gravity (log g)'),
    ('S_MAG',                     'Apparent magnitude'),
    ('right_ascension_dec_deg',   'Right ascension (deg)'),
    ('declination_dec_deg',       'Declination (deg)'),
]

def format_value(column, value):
    if pd.isna(value):
        return '—'
    if column == 'year_of_discovery':
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return f'{value:,.0f}' if abs(value) >= 1000 else f'{value:.3g}'
    return str(value)

# -- Parameters shown in the histogram grid: (column, display label)
HIST_PARAMS = [
    ('planet_rad_earth_rad',     'Radius (Earth radii)'),
    ('planet_mass_earth_mass',   'Mass (Earth masses)'),
    ('orbital_period_day',       'Orbital period (days)'),
    ('orbit_semi_major_axis_au', 'Orbital distance (AU)'),
    ('planet_equil_temp_k',      'Equilibrium temperature (K)'),
    ('P_DENSITY',                'Density (Earth = 1)'),
    ('P_GRAVITY',                'Gravity (Earth = 1)'),
    ('orbital_velocity_kms',     'Orbital velocity (km/s)'),
]
AU_KM = 149597870.7   # kilometers in one astronomical unit

# -- Earth's value for each parameter above (temperature is the ~255 K equilibrium value)
EARTH_VALUES = {
    'planet_rad_earth_rad':     1,
    'planet_mass_earth_mass':   1,
    'orbital_period_day':       365.25,
    'orbit_semi_major_axis_au': 1,
    'planet_equil_temp_k':      255,
    'P_DENSITY':                1,
    'P_GRAVITY':                1,
    'orbital_velocity_kms':     2 * np.pi * AU_KM / (365.25 * 86400),   # about 29.8 km/s
}

# -- Top 20 most Earth-like exoplanets orbiting G-type (Sun-like) host stars
top_ESI = '''
SELECT p.planet_name, h."P_ESI", h."P_HABITABLE", p."P_TYPE", p."P_TYPE_TEMP", p."P_DENSITY", p.planet_rad_earth_rad, p.planet_mass_earth_mass, 
       p.planet_equil_temp_k, s.host_star_name, s.spectral_type, r.orbital_period_day, r.orbit_semi_major_axis_au,
       ROUND(h."S_HZ_CON_MIN"::numeric, 2) || ' - ' || ROUND(h."S_HZ_CON_MAX"::numeric, 2) AS hz_conservative_au,
       ROUND(h."S_HZ_OPT_MIN"::numeric, 2) || ' - ' || ROUND(h."S_HZ_OPT_MAX"::numeric, 2) AS hz_optimistic_au
FROM planet_data p
JOIN habitable_data h ON h.planet_name = p.planet_name
JOIN planet_stellar_relation r ON r.planet_name = p.planet_name
JOIN stellar_data s ON s.host_star_name = r.host_star_name
WHERE h."P_ESI" IS NOT NULL
  AND h."P_HABITABLE" IS NOT NULL
  AND p."P_TYPE" IS NOT NULL
  AND p."P_TYPE_TEMP" IS NOT NULL
  AND p."P_DENSITY" IS NOT NULL
  AND p.planet_rad_earth_rad IS NOT NULL
  AND p.planet_mass_earth_mass IS NOT NULL
  AND p.planet_equil_temp_k IS NOT NULL
  AND s.host_star_name IS NOT NULL
  AND s.spectral_type IS NOT NULL
  AND r.orbital_period_day IS NOT NULL
  AND r.orbit_semi_major_axis_au IS NOT NULL
  AND h."S_HZ_CON_MIN" IS NOT NULL
  AND h."S_HZ_CON_MAX" IS NOT NULL
  AND h."S_HZ_OPT_MIN" IS NOT NULL
  AND h."S_HZ_OPT_MAX" IS NOT NULL
  AND s.spectral_type LIKE '%G%'
ORDER BY h."P_ESI" DESC
LIMIT 20
'''
# the 20 most Earth-like exoplanets list doesn't change with the dropdown, so load it once; a failure shows up in the tab instead of stopping the app
try:
    top_esi_df = pd.read_sql_query(text(top_ESI), con=engine)
    top_esi_error = None
except Exception as error:
    top_esi_df, top_esi_error = None, str(error)

# -- Top 20 most Earth-like exoplanets (any star type) orbiting within the conservative habitable zone of their host star
top_ESI_conservative_any = '''
SELECT p.planet_name, h."P_ESI", h."P_HABITABLE", p."P_TYPE", p."P_TYPE_TEMP", p."P_DENSITY", p.planet_rad_earth_rad, p.planet_mass_earth_mass,
       p.planet_equil_temp_k, s.host_star_name, s.spectral_type, r.orbital_period_day, r.orbit_semi_major_axis_au,
       ROUND(h."S_HZ_CON_MIN"::numeric, 2) || ' - ' || ROUND(h."S_HZ_CON_MAX"::numeric, 2) AS hz_conservative_au,
       ROUND(h."S_HZ_OPT_MIN"::numeric, 2) || ' - ' || ROUND(h."S_HZ_OPT_MAX"::numeric, 2) AS hz_optimistic_au
FROM planet_data p
JOIN habitable_data h ON h.planet_name = p.planet_name
JOIN planet_stellar_relation r ON r.planet_name = p.planet_name
JOIN stellar_data s ON s.host_star_name = r.host_star_name
WHERE h."P_ESI" IS NOT NULL
  AND h."P_HABITABLE" IS NOT NULL
  AND p."P_TYPE" IS NOT NULL
  AND p."P_TYPE_TEMP" IS NOT NULL
  AND p."P_DENSITY" IS NOT NULL
  AND p.planet_rad_earth_rad IS NOT NULL
  AND p.planet_mass_earth_mass IS NOT NULL
  AND p.planet_equil_temp_k IS NOT NULL
  AND s.host_star_name IS NOT NULL
  AND s.spectral_type IS NOT NULL
  AND r.orbital_period_day IS NOT NULL
  AND r.orbit_semi_major_axis_au IS NOT NULL
  AND h."S_HZ_CON_MIN" IS NOT NULL
  AND h."S_HZ_CON_MAX" IS NOT NULL
  AND h."S_HZ_OPT_MIN" IS NOT NULL
  AND h."S_HZ_OPT_MAX" IS NOT NULL
  AND ROUND(r.orbit_semi_major_axis_au::numeric, 2)
      BETWEEN ROUND(h."S_HZ_CON_MIN"::numeric, 2) AND ROUND(h."S_HZ_CON_MAX"::numeric, 2)
ORDER BY h."P_ESI" DESC
LIMIT 20
'''
# the 20 most Earth-like exoplanets list doesn't change with the dropdown, so load it once; a failure shows up in the tab instead of stopping the app
try:
    top_esi_conservative_df = pd.read_sql_query(text(top_ESI_conservative_any), con=engine)
    top_esi_conservative_error = None
except Exception as error:
    top_esi_conservative_df, top_esi_conservative_error = None, str(error)

# -- Columns shown in the 20 most Earth-like exoplanets tables: (database column, display label)
ESI_COLUMNS = [
    ('P_ESI',                    'Earth Similarity Index'),
    ('P_HABITABLE',              'Habitability class'),
    ('host_star_name',           'Host star'),
    ('P_TYPE',                   'Planet type'),
    ('P_TYPE_TEMP',              'Planet Temperature Class'),
    ('P_DENSITY',                'Density (g/cm³)'),
    ('planet_rad_earth_rad',     'Radius (Earth radii)'),
    ('planet_mass_earth_mass',   'Mass (Earth masses)'),
    ('planet_equil_temp_k',      'Equilibrium temp (K)'),
    ('orbital_period_day',       'Orbital period (days)'),
    ('orbit_semi_major_axis_au', 'Orbital distance (AU)'),
    ('hz_conservative_au',       'Conservative habitable zone (AU)'),
    ('hz_optimistic_au',         'Optimistic habitable zone (AU)'),
]

# -- Add a custom style sheet to control how the dashboard looks
external_stylesheets = [dbc.themes.DARKLY]

# -- Define the Dash app as a Python variable
app = Dash(__name__, external_stylesheets=external_stylesheets)
server = app.server

# -- Populate the Dashboard's layout
app.layout = html.Div(
    [
        html.H1('Exoplanet Potential Habitability and Earth-Like Similarity Dashboard', style={'textAlign': 'center'}),
        dcc.Dropdown(id = 'dropdown', options=dropdown_options, value=default_planet, style={'marginBottom': '20px', 'color': '#212529'}),
        dcc.Tabs(
            [
                dcc.Tab(label = 'Exoplanet Features', children = [
                        dbc.Row([
                            dbc.Col([
                                dcc.Graph(id='mass_radius_scatter', style={'height': '500px', 'marginBottom': '40px'}), 
                                dcc.Graph(id='distance_temp_scatter', style={'height': '500px', 'marginBottom': '40px'}),
                                dcc.Graph(id='period_radius_scatter', style={'marginBottom': '40px'}),
                                ], md=8),
                            dbc.Col([
                                html.Div(id='planet_table', style={'marginBottom': '30px'}),
                                dcc.Graph(id='planet_type_donut', style={'marginBottom': '30px'}),
                                dcc.Graph(id='temp_class_donut')], md=4),
                        ]),
                        dcc.Graph(id='transit_duration_scatter', style={'marginTop': '20px'}),
                        html.H2('Exoplanet Comparison by Parameter', style={'marginTop': '40px', 'textAlign': 'center'}),
                        dcc.Graph(id='histogram_grid'), 
                ]),
                dcc.Tab(label = 'Potential Habitability and Earth-Like Similarity', children = [
                    html.Div(id='esi_table', style={'marginTop': '20px', 'marginBottom': '40px'}),
                    html.Div(id='esi_conservative_table', style={'marginBottom': '40px'}),
                    html.P(['Note: ', html.B('Earth similarity and habitability potential are separate measures. '),
                            'A more Earth-like planet (higher ESI) is not necessarily more potentially habitable, '
                            'and a more potentially habitable planet is not necessarily more Earth-like.'],
                           style={'fontSize': '0.9em', 'opacity': '0.8', 'marginBottom': '40px'}),
                ]),
                dcc.Tab(label = 'Host Star Features', children = [
                    dbc.Row([
                        dbc.Col([
                            dcc.Dropdown(id='compare_hosts', options=compare_host_options, value=[], multi=True,
                                         placeholder=f'Compare with other host stars (up to {MAX_COMPARE})...',
                                         style={'color': '#212529'}),
                            html.Small(f'Select up to {MAX_COMPARE} stars to compare.',
                                       style={'display': 'block', 'opacity': '0.7', 'marginBottom': '20px'}),
                            dcc.Graph(id='host_metallicity'),
                            html.P(id='metallicity_note', style={'fontSize': '0.9em', 'opacity': '0.8'}),
                            dcc.Graph(id='star_mass_radius_scatter', style={'marginTop': '30px'}),
                            dcc.Graph(id='host_luminosity_temperature', style={'marginTop': '30px'}),
                        ], md=8),
                        dbc.Col([
                            html.Div(id='star_table', style={'marginBottom': '30px'}),
                            html.Div([
                                html.H5('About these plots'),
                                html.P([html.B('Host Star Metallicity: '),
                                        'Metallicity is the amount of elements heavier than hydrogen and helium in a star, '
                                        'compared with the Sun (0 dex). Bars to the right are more metal-rich than the Sun and bars '
                                        'to the left are less. Use the dropdown to compare the selected planet\'s host star with up to '
                                        f'{MAX_COMPARE} other stars.']),
                                html.P([html.B('Host Star Mass vs. Radius: '),
                                        'Shows how big and how massive the host star is compared with all other host stars '
                                        'and the Sun. Both axes are logarithmic and stars are colored by spectral class.']),
                                html.P([html.B('Host Star Temperature vs. Luminosity: '),
                                        'Shows how bright the host star is (luminosity) against its surface temperature. '
                                        'Hotter and brighter stars sit toward the upper right. Click a spectral class in the legend '
                                        'to hide or show it.']),
                                html.P('In the two scatterplots, the selected host star is the green star and the Sun is the yellow star.',
                                       style={'marginBottom': '0'}),
                            ], style={'fontSize': '0.9em', 'opacity': '0.85'}),
                        ], md=4),
                    ]),
                ]),
                dcc.Tab(label = 'General Data Trends', children = [
                    dcc.Graph(id='mass_category_bar', style={'marginTop': '20px', 'marginBottom': '40px'}),
                    dcc.Graph(id='radius_category_bar', style={'marginBottom': '20px'}),
                    html.P('Planets are grouped by mass (Mp, Earth masses) and by radius (Rp, Earth radii). The selected '
                           'planet\'s bar is outlined in white. Some masses are estimated from the planet\'s radius, and '
                           'some radii are estimated from its mass.',
                           style={'fontSize': '0.9em', 'opacity': '0.8', 'marginBottom': '40px'}),
                ]),
                ]
            ),
        # -- About section: author and data sources
        html.Hr(style={'marginTop': '60px'}),
        dbc.Row([
            dbc.Col([
                html.H4('About this dashboard'),
                html.P('This dashboard was created by Samia Mahmood and Simran Kaur for DS 6600: Data Engineering Data Management and Visualization, '
                       'This dashboard allows users to select any confirmed exoplanet and explores its planetary '
                       'features and host star\'s stellar features. The goal is to compare these features to that of the Earth '
                       'and the Sun to provide insight into Earth-Like similarity. It also explores '
                       'habitability potential for these exoplanets based on the interaction between the planet and its host star.' 
                       'The dashboard provides a comprehensive view of exoplanet data trends, allowing users to make informed comparisons and assessments.'),
                html.P(['Data was pulled from the sources on the right with a Prefect pipeline, cleaned and '
                        'merged into a set of normalized tables, and stored in a PostgreSQL database hosted on Neon. '
                        'The code is available on ',
                        html.A('GitHub', href='https://github.com/Graviton12/ds6600-dashboard-project',
                               target='_blank', style={'color': '#4da6ff'}),
                        '.']),
                html.P('Connect with the Authors Samia Mahmood and Simran Kaur: ',
                       style={'marginBottom': '10px'}),
                html.Ul([ 
                    html.Li(['Samia Mahmood: ',
                             html.A('LinkedIn', href='https://www.linkedin.com/in/samia-mahmood-29447b2a5',
                                    target='_blank', style={'color': '#4da6ff'})]),
                    html.Li(['Simran Kaur: ',
                             html.A('LinkedIn', href='https://www.linkedin.com/in/simran-kaur-911975400',
                                    target='_blank', style={'color': '#4da6ff'})]),
                ]),
            ], md=6),
            dbc.Col([
                html.H4('Data sources'),
                html.Ul([
                    html.Li([html.A('NASA Exoplanet Archive', target='_blank',
                                    href='https://exoplanetarchive.ipac.caltech.edu', style={'color': '#4da6ff'}),
                             ': planetary systems table (default parameter set), including planet, host star, and discovery data.'
                             'data from the NASA Exoplanet Archive Operated by the California Institute of Technology (CalTech), under contract with the '
                             'National Aeronautics and Space Administration (NASA) under the Exoplanet Exploration Program']),
                    html.Li([html.A('NASA Exoplanet Archive: TESS Objects of Interest (TOI)', target='_blank',
                                    href='https://exoplanetarchive.ipac.caltech.edu', style={'color': '#4da6ff'}),
                             ': transit data for planets with their host stars. '
                             'data from the TESS Object of Interest (TOI) Catalog operated by the TESS Science Office (TSO) at Massachusetts Institute '
                             'of Technology (MIT), as part of NASA\'s Transiting Exoplanet Survey Satellite (TESS) mission.']),
                    html.Li([html.A('Habitable Worlds Catalog', target='_blank',
                                    href='https://phl.upr.edu/hwc', style={'color': '#4da6ff'}),
                             ': planet type, temperature class, habitable zone and Earth Similarity '
                             'data from the Habitable Worlds Catalog - Operated by the Habitable Worlds Catalog (HWC), maintained by the Planetary '
                             'Habitability Laboratory (PHL) at the University of Puerto Rico at Arecibo.']),
                ]),
                html.P('Notes: some planet masses are estimated from their radius instead of measured. '
                       'Likewise, some planet radii are estimated from their mass instead of measured. '
                       'Orbital velocity is calculated from period and distance, assuming a circular orbit. '
                       'Some spectral types are estimated based on their observed properties including stellar luminosity, temperature, mass, and radius. '
                       'Earth and Sun are both shown for reference using standard values.',
                       style={'fontSize': '0.9em', 'opacity': '0.8'}),
            ], md=6),
        ], 
        style={'paddingBottom': '40px', 'paddingLeft': '15px', 'paddingRight': '15px'}),
    ]
)

# -- Define the callbacks: functions that map a user's action to a result on the dashboard

# ---------- Exoplanet Features Tab --------------

# -- Mass vs. Radius scatterplot callback
@app.callback(Output(component_id='mass_radius_scatter', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

# -- Function to generate the mass vs. radius scatterplot based on the selected planet
def scatter(selected_planet):
    # Add the mass vs. radius scatterplot data
    scatter_query = """
    SELECT p.planet_name,
        p.planet_mass_earth_mass AS planet_mass,
        p.planet_rad_earth_rad AS planet_radius,
        d.discovery_method
    FROM planet_data p
    JOIN planet_detection_data d
        ON p.planet_name = d.planet_name
    """
    scatter_df = pd.read_sql_query(scatter_query, con=engine)

    # Add Earth to the scatterplot data for reference
    earth = pd.DataFrame({
        'planet_name': ['Earth'],
        'planet_mass': [1],
        'planet_radius': [1],
        'discovery_method': ['none']
    })

    # all other planets, colored by detection method
    others = scatter_df[scatter_df['planet_name'] != selected_planet]
    fig = px.scatter(others, x='planet_mass', y='planet_radius',
                     color='discovery_method', log_x=True, log_y=True,
                     hover_name='planet_name', opacity=0.6,
                     labels={'planet_mass': 'Mass of Exoplanet (Earth Masses)',
                             'planet_radius': 'Radius of Exoplanet (Earth Radii)',
                             'discovery_method': 'Detection method'},
                     title='Exoplanet Radius vs. Mass Comparison',
                     template='plotly_dark')
    fig.update_traces(marker=dict(size=4))

    # the selected planet in green (its name appears in the legend automatically)
    chosen = scatter_df[scatter_df['planet_name'] == selected_planet]
    if len(chosen) > 0:
        # Add the selected planet to the scatterplot in green
        fig.add_trace(go.Scattergl(x=chosen['planet_mass'], y=chosen['planet_radius'],
                           mode='markers', name=selected_planet, legend='legend2',
                           marker=dict(color='green', size=12,
                                       line=dict(color='white', width=2))))
    else:
        fig.add_annotation(text=f'No mass/radius data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    # Add Earth to the scatterplot in blue
    fig.add_trace(go.Scattergl(x=earth['planet_mass'], y=earth['planet_radius'],
                           mode='markers', name='Earth', legend='legend2',
                           marker=dict(color='blue', size=12,
                                       line=dict(color='white', width=2))))
    fig.update_layout(
        legend=dict(orientation='h', y=-0.25),
        legend2=dict(orientation='v', x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(r=160),
        title_font_size=24,
        title_x=0.5)
    return fig

# -- Orbital distance vs. equilibrium temperature scatterplot callback
@app.callback(Output(component_id='distance_temp_scatter', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

# -- Function to generate the orbital distance vs. equilibrium temperature scatterplot based on the selected planet
def distance_temp_scatter(selected_planet):
    dist_query = """
    SELECT p.planet_name,
           psr.orbit_semi_major_axis_au AS orbital_distance,
           p.planet_equil_temp_k AS equil_temp,
           d.discovery_method
    FROM planet_data p
    JOIN planet_stellar_relation psr
        ON p.planet_name = psr.planet_name
    JOIN planet_detection_data d
        ON p.planet_name = d.planet_name
    WHERE psr.orbit_semi_major_axis_au > 0
      AND p.planet_equil_temp_k > 0
    """
    dist_df = pd.read_sql_query(dist_query, con=engine)

    # Earth for reference: 1 AU from the Sun, equilibrium temperature of about 255 K
    earth = pd.DataFrame({
        'planet_name': ['Earth'],
        'orbital_distance': [1],
        'equil_temp': [255],
        'discovery_method': ['none']
    })

    others = dist_df[dist_df['planet_name'] != selected_planet]
    fig = px.scatter(others, x='orbital_distance', y='equil_temp',
                     color='discovery_method', log_x=True, log_y=True,
                     hover_name='planet_name', opacity=0.6,
                     labels={'orbital_distance': 'Orbital Distance (AU)',
                             'equil_temp': 'Equilibrium Temperature (K)',
                             'discovery_method': 'Detection method'},
                     title='Exoplanet Orbital Distance vs. Equilibrium Temperature Comparison',
                     template='plotly_dark')
    fig.update_traces(marker=dict(size=4))
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(dtick=1)

    # the selected planet in green
    chosen = dist_df[dist_df['planet_name'] == selected_planet]
    if len(chosen) > 0:
        fig.add_trace(go.Scattergl(x=chosen['orbital_distance'], y=chosen['equil_temp'],
                           mode='markers', name=selected_planet, legend='legend2',
                           marker=dict(color='green', size=12,
                                       line=dict(color='white', width=2))))
    else:
        fig.add_annotation(text=f'No distance/temperature data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    # Earth in blue
    fig.add_trace(go.Scattergl(x=earth['orbital_distance'], y=earth['equil_temp'],
                           mode='markers', name='Earth', legend='legend2',
                           marker=dict(color='blue', size=12,
                                       line=dict(color='white', width=2))))
    fig.update_layout(
    legend=dict(orientation='h', y=-0.25),
    legend2=dict(orientation='v', x=1.02, y=1, xanchor='left', yanchor='top'),
    margin=dict(r=160),
    title_font_size=24,
    title_x=0.5)
    return fig

# -- Orbital period vs. radius scatterplot callback
@app.callback(Output(component_id='period_radius_scatter', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

# -- Function to generate the orbital period vs. radius scatterplot based on the selected planet
def period_radius_scatter(selected_planet):
    period_query = """
    SELECT p.planet_name,
           psr.orbital_period_day AS orbital_period,
           p.planet_rad_earth_rad AS planet_radius,
           d.discovery_method
    FROM planet_data p
    JOIN planet_stellar_relation psr
        ON p.planet_name = psr.planet_name
    JOIN planet_detection_data d
        ON p.planet_name = d.planet_name
    WHERE psr.orbital_period_day > 0
      AND p.planet_rad_earth_rad > 0
    """
    period_df = pd.read_sql_query(period_query, con=engine)

    # Earth for reference: orbital period of 365.25 days, radius of 1 Earth radius
    earth = pd.DataFrame({
        'planet_name': ['Earth'],
        'orbital_period': [365.25],
        'planet_radius': [1],
        'discovery_method': ['none']
    })

    others = period_df[period_df['planet_name'] != selected_planet]
    fig = px.scatter(others, x='orbital_period', y='planet_radius',
                     color='discovery_method', log_x=True, log_y=True,
                     hover_name='planet_name', opacity=0.6,
                     labels={'orbital_period': 'Orbital Period (Days)',
                             'planet_radius': 'Radius of Exoplanet (Earth Radii)',
                             'discovery_method': 'Detection method'},
                     title='Exoplanet Orbital Period vs. Radius Comparison',
                     template='plotly_dark')
    fig.update_traces(marker=dict(size=4))
    fig.update_xaxes(dtick=1)

    # the selected planet in green
    chosen = period_df[period_df['planet_name'] == selected_planet]
    if len(chosen) > 0:
        fig.add_trace(go.Scattergl(x=chosen['orbital_period'], y=chosen['planet_radius'],
                           mode='markers', name=selected_planet, legend='legend2',
                           marker=dict(color='green', size=12,
                                       line=dict(color='white', width=2))))
    else:
        fig.add_annotation(text=f'No period/radius data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    # Earth in blue
    fig.add_trace(go.Scattergl(x=earth['orbital_period'], y=earth['planet_radius'],
                           mode='markers', name='Earth', legend='legend2',
                           marker=dict(color='blue', size=12,
                                       line=dict(color='white', width=2))))
    fig.update_layout(
        legend=dict(orientation='h', y=-0.25),
        legend2=dict(orientation='v', x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(r=160),
        title_font_size=24,
        title_x=0.5)
    return fig

# -- Transit duration vs. orbital period scatterplot callback
@app.callback(Output(component_id='transit_duration_scatter', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

# -- Function to generate the transit duration vs. orbital period scatterplot based on the selected planet
def transit_duration_scatter(selected_planet):
    transit_query = """
    SELECT t.planet_name,
           t."TOI_disposition" AS disposition,
           t.transit_duration_hr AS transit_duration,
           psr.orbital_period_day AS orbital_period
    FROM transit_data t
    JOIN planet_stellar_relation psr
        ON t.planet_name = psr.planet_name
    WHERE t.transit_duration_hr > 0
      AND psr.orbital_period_day > 0
    """
    transit_df = pd.read_sql_query(transit_query, con=engine)
    transit_df['disposition'] = transit_df['disposition'].fillna('Unknown')

    # Earth for reference: orbital period of 365.25 days, transit duration of about 13 hours as seen from outside the solar system
    earth = pd.DataFrame({
        'planet_name': ['Earth'],
        'orbital_period': [365.25],
        'transit_duration': [13]
    })

    others = transit_df[transit_df['planet_name'] != selected_planet]
    fig = px.scatter(others, x='orbital_period', y='transit_duration',
                     color='disposition', log_x=True, log_y=True,
                     hover_name='planet_name', opacity=0.6,
                     labels={'orbital_period': 'Orbital Period (Days)',
                             'transit_duration': 'Transit Duration (Hours)',
                             'disposition': 'TOI disposition'},
                     title='Exoplanet Transit Duration vs. Orbital Period Comparison',
                     template='plotly_dark')
    fig.update_traces(marker=dict(size=4))
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(dtick=1)

    # the selected planet in green
    chosen = transit_df[transit_df['planet_name'] == selected_planet]
    if len(chosen) > 0:
        fig.add_trace(go.Scattergl(x=chosen['orbital_period'], y=chosen['transit_duration'],
                           mode='markers', name=selected_planet, legend='legend2',
                           marker=dict(color='green', size=12,
                                       line=dict(color='white', width=2))))
    else:
        fig.add_annotation(text=f'No transit data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    # Earth in blue
    fig.add_trace(go.Scattergl(x=earth['orbital_period'], y=earth['transit_duration'],
                           mode='markers', name='Earth', legend='legend2',
                           marker=dict(color='blue', size=12,
                                       line=dict(color='white', width=2))))
    fig.update_layout(
        height=500,
        legend=dict(orientation='h', y=-0.25),
        legend2=dict(orientation='v', x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(r=160),
        title_font_size=24,
        title_x=0.5)
    return fig

# -- Planet profile table callback
@app.callback(Output(component_id='planet_table', component_property='children'),
              Input(component_id='dropdown', component_property='value'))

def planet_table(selected_planet):
    profile_query = text("""
        SELECT p.*,
               psr.host_star_name,
               d.discovery_method,
               d.year_of_discovery,
               d.discovery_facility
        FROM planet_data p
        JOIN planet_stellar_relation psr
            ON p.planet_name = psr.planet_name
        JOIN planet_detection_data d
            ON p.planet_name = d.planet_name
        WHERE p.planet_name = :name
    """)
    profile = pd.read_sql_query(profile_query, con=engine, params={'name': selected_planet})
    if profile.empty:
        return dbc.Alert(f'No data found for {selected_planet}', color='warning')

    row = profile.iloc[0]
    table_df = pd.DataFrame({
        'Property': [label for column, label in PLANET_FIELDS],
        'Value': [format_value(column, row[column]) for column, label in PLANET_FIELDS]
    })
    table = dbc.Table.from_dataframe(table_df, striped=True, hover=True, size='sm')

    return dbc.Card([
        dbc.CardHeader(html.H4(selected_planet, className='mb-0')),
        dbc.CardBody(table, style={'padding': '0'}),
    ])

# -- Colors for the donut slices (shades of blue plus a few accents)
DONUT_COLORS = ['#0022dd', '#4361ee', '#8093f1', '#b8c0ff', '#2ec4b6', '#f4a261', '#e76f51']

def make_donut(column, title, selected_planet):
    # how many planets fall in each category
    counts = pd.read_sql_query(
        f'SELECT "{column}" AS category, COUNT(*) AS n FROM planet_data GROUP BY "{column}"',
        con=engine)
    counts['category'] = counts['category'].fillna('Unknown')

    # which category the selected planet is in
    selected = pd.read_sql_query(
        text(f'SELECT "{column}" AS category FROM planet_data WHERE planet_name = :name'),
        con=engine, params={'name': selected_planet})
    selected_category = 'Unknown'
    if len(selected) > 0 and pd.notna(selected['category'].iloc[0]):
        selected_category = selected['category'].iloc[0]

    fig = px.pie(counts, names='category', values='n', hole=0.55,
                 color_discrete_sequence=DONUT_COLORS,
                 title=title, template='plotly_dark')
    fig.update_traces(
        # pull the selected planet's slice out of the donut
        pull=[0.1 if c == selected_category else 0 for c in counts['category']],
        texttemplate='%{label} (%{value})<br>%{percent}',
        textposition='outside',
        marker=dict(line=dict(color='#111111', width=2)))
    fig.update_layout(
        showlegend=False,
        title_font_size=24,
        title_x=0.5,
        height=400,
        margin=dict(t=80, b=40, l=90, r=90),
        annotations=[dict(text=f'This planet:<br><b>{selected_category}</b>',
                          x=0.5, y=0.5, font_size=14, showarrow=False)])
    return fig

# -- Planet type donut callback
@app.callback(Output(component_id='planet_type_donut', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def planet_type_donut(selected_planet):
    return make_donut('P_TYPE', 'Exoplanet Types', selected_planet)

# -- Temperature class donut callback
@app.callback(Output(component_id='temp_class_donut', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def temp_class_donut(selected_planet):
    return make_donut('P_TYPE_TEMP', 'Exoplanet Temperature Classes', selected_planet)

# -- Histogram grid callback: where does the selected planet fall among all planets?
@app.callback(Output(component_id='histogram_grid', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def histogram_grid(selected_planet):
    hist_query = """
    SELECT p.planet_name,
           p.planet_rad_earth_rad,
           p.planet_mass_earth_mass,
           psr.orbital_period_day,
           psr.orbit_semi_major_axis_au,
           p.planet_equil_temp_k,
           p."P_DENSITY",
           p."P_GRAVITY"
    FROM planet_data p
    JOIN planet_stellar_relation psr
        ON p.planet_name = psr.planet_name
    """
    hist_df = pd.read_sql_query(hist_query, con=engine)

    # orbital velocity isn't stored, so compute it assuming a circular orbit: v = 2*pi*a / P
    hist_df['orbital_velocity_kms'] = (2 * np.pi * hist_df['orbit_semi_major_axis_au'] * AU_KM
                                       / (hist_df['orbital_period_day'] * 86400))

    selected_row = hist_df[hist_df['planet_name'] == selected_planet]

    # first pass: the selected planet's value and percentile go in each subplot title
    values, titles = {}, []
    for column, label in HIST_PARAMS:
        col_values = hist_df[column].replace([np.inf, -np.inf], np.nan)
        col_values = col_values[col_values > 0].dropna()
        values[column] = col_values
        selected_value = selected_row[column].iloc[0] if len(selected_row) > 0 else np.nan
        if pd.notna(selected_value) and np.isfinite(selected_value) and selected_value > 0:
            percent = (col_values < selected_value).mean() * 100
            titles.append(f'{label}<br><sup>{selected_value:.3g} · larger than {percent:.0f}% of planets</sup>')
        else:
            titles.append(f'{label}<br><sup>no data for this planet</sup>')

    fig = make_subplots(rows=2, cols=4, subplot_titles=titles,
                        vertical_spacing=0.25, horizontal_spacing=0.06)

    for i, (column, label) in enumerate(HIST_PARAMS):
        row, col = i // 4 + 1, i % 4 + 1
        logged = np.log10(values[column])      # every parameter spans a wide range, so bin on a log scale

        fig.add_trace(go.Histogram(x=logged, nbinsx=40, marker_color="#e751e7",
                                   showlegend=False, hovertemplate='%{y} planets<extra></extra>'),
                      row=row, col=col)

        # label the x axis with real values (1, 10, 100...) instead of log10 exponents
        low, high = int(np.floor(logged.min())), int(np.ceil(logged.max()))
        step = max(1, int(np.ceil((high - low) / 5)))
        ticks = list(range(low, high + 1, step))
        fig.update_xaxes(tickvals=ticks, ticktext=[f'{10.0 ** t:g}' for t in ticks], row=row, col=col)

        # vertical line at Earth's value
        fig.add_vline(x=np.log10(EARTH_VALUES[column]), line_color='#4da6ff',
                      line_width=3, line_dash='dash', row=row, col=col)

        # vertical line at the selected planet's value
        selected_value = selected_row[column].iloc[0] if len(selected_row) > 0 else np.nan
        if pd.notna(selected_value) and np.isfinite(selected_value) and selected_value > 0:
            fig.add_vline(x=np.log10(selected_value), line_color='green', line_width=3, row=row, col=col)
        else:
            axis_id = '' if i == 0 else i + 1
            fig.add_annotation(text='No data', xref=f'x{axis_id} domain', yref=f'y{axis_id} domain',
                               x=0.5, y=0.5, showarrow=False)

    # legend entries for the two vertical lines (dummy traces, since lines have no legend of their own)
    fig.add_trace(go.Scatter(x=[None], y=[None], mode='lines', name=selected_planet,
                             line=dict(color='green', width=3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=[None], y=[None], mode='lines', name='Earth',
                             line=dict(color='#4da6ff', width=3, dash='dash')), row=1, col=1)

    fig.update_layout(template='plotly_dark', height=650, bargap=0.05,
                      margin=dict(t=80, b=40, l=40, r=40))
    fig.update_yaxes(title_text='Planets', col=1)
    return fig

# ---------- End of Exoplanet Features Tab --------------

# ---------- Potential Habitability and Earth-Like Similarity Tab --------------

# -- Build a ranked table from a dataframe using ESI_COLUMNS (shared by the tables on this tab)
def ranked_table(df, error, title, selected_planet, note):
    if df is None:
        return dbc.Alert(f'The query for "{title}" failed: {error}', color='danger')
    if df.empty:
        return dbc.Alert(f'No planets matched the filters for "{title}".', color='warning')

    header = html.Thead(html.Tr(
        [html.Th('#'), html.Th('Planet')] + [html.Th(label) for column, label in ESI_COLUMNS]))

    body_rows = []
    for rank, (_, row) in enumerate(df.iterrows(), start=1):
        cells = [html.Td(str(rank)), html.Td(html.B(row['planet_name']))]
        for column, label in ESI_COLUMNS:
            value = row[column]
            if column == 'P_ESI' and pd.notna(value):
                cells.append(html.Td(f'{value:.3f}'))
            else:
                cells.append(html.Td(format_value(column, value)))
        # the selected planet's row is highlighted in green
        body_rows.append(html.Tr(cells, className='table-success' if row['planet_name'] == selected_planet else ''))

    table = dbc.Table([header, html.Tbody(body_rows)], striped=True, hover=True, size='sm', responsive=True)
    return dbc.Card([
        dbc.CardHeader(html.H4(title, className='mb-0')),
        dbc.CardBody(table, style={'padding': '0'}),
        dbc.CardFooter(note),
    ])

# -- Note under a table: is the selected planet in the top 20, and if not, what is its ESI?
def esi_note(df, selected_planet):
    if df is None:
        return ''
    if selected_planet in df['planet_name'].values:
        return f'{selected_planet} is in the top 20 (highlighted in green).'
    selected_esi = pd.read_sql_query(
        text('SELECT "P_ESI" FROM habitable_data WHERE planet_name = :name'),
        con=engine, params={'name': selected_planet})
    if len(selected_esi) > 0 and pd.notna(selected_esi['P_ESI'].iloc[0]):
        return f'{selected_planet} is not in the top 20 (its ESI is {selected_esi["P_ESI"].iloc[0]:.3f}).'
    return f'{selected_planet} has no Earth Similarity Index value.'

# -- Note under the conservative habitable zone table: explains why the selected planet is or isn't in the list
def conservative_note(df, selected_planet):
    if df is None:
        return ''
    if selected_planet in df['planet_name'].values:
        return f'{selected_planet} is in the top 20 (highlighted in green).'
    info = pd.read_sql_query(
        text('''
            SELECT h."P_ESI" AS esi,
                   r.orbit_semi_major_axis_au AS a,
                   h."S_HZ_CON_MIN" AS hz_min,
                   h."S_HZ_CON_MAX" AS hz_max,
                   ROUND(r.orbit_semi_major_axis_au::numeric, 2)
                       BETWEEN ROUND(h."S_HZ_CON_MIN"::numeric, 2) AND ROUND(h."S_HZ_CON_MAX"::numeric, 2) AS in_zone
            FROM planet_data p
            JOIN habitable_data h ON h.planet_name = p.planet_name
            JOIN planet_stellar_relation r ON r.planet_name = p.planet_name
            WHERE p.planet_name = :name
        '''), con=engine, params={'name': selected_planet})
    if info.empty:
        return f'{selected_planet} has no habitable zone data, so it is not in this list.'
    row = info.iloc[0]
    if pd.isna(row['a']) or pd.isna(row['hz_min']) or pd.isna(row['hz_max']):
        return f'{selected_planet} is missing orbital distance or habitable zone data, so it cannot be placed in this list.'
    if not row['in_zone']:
        return (f'{selected_planet} is not in this list: it orbits at {row["a"]:.3f} AU, outside its '
                f'conservative habitable zone ({row["hz_min"]:.3f} - {row["hz_max"]:.3f} AU).')
    if pd.isna(row['esi']):
        return f'{selected_planet} is inside its conservative habitable zone but has no Earth Similarity Index value.'
    cutoff = df['P_ESI'].min()
    if row['esi'] < cutoff:
        return (f'{selected_planet} is inside its conservative habitable zone ({row["a"]:.3f} AU; zone '
                f'{row["hz_min"]:.3f} - {row["hz_max"]:.3f} AU), but its ESI ({row["esi"]:.3f}) is below the '
                f'20th-ranked planet ({cutoff:.3f}).')
    return (f'{selected_planet} is inside its conservative habitable zone and its ESI ({row["esi"]:.3f}) is high enough, '
            f'but it was left out because another column the query requires is missing.')

# -- Top 20 Earth Similarity Index (G-type stars) table callback
@app.callback(Output(component_id='esi_table', component_property='children'),
              Input(component_id='dropdown', component_property='value'))

def esi_table(selected_planet):
    return ranked_table(top_esi_df, top_esi_error,
                        'Top 20 Most Earth-Like Exoplanets Orbiting Sun-Like (G-type) Stars by ESI',
                        selected_planet, esi_note(top_esi_df, selected_planet))

# -- Top 20 Earth Similarity Index (any star type, conservative habitable zone) table callback
@app.callback(Output(component_id='esi_conservative_table', component_property='children'),
              Input(component_id='dropdown', component_property='value'))

def esi_conservative_table(selected_planet):
    note = conservative_note(top_esi_conservative_df, selected_planet)
    return ranked_table(top_esi_conservative_df, top_esi_conservative_error,
                        'Top 20 Most Earth-Like Exoplanets Within the Conservative Habitable Zone of Their Host Star (Any Star Type) by ESI',
                        selected_planet,
                        html.Div([html.Div(note),
                                  html.Small('Orbital distance and zone limits are compared to the nearest 0.01 AU.',
                                             style={'opacity': '0.7'})]))

# ---------- End of Potential Habitability and Earth-Like Similarity Tab --------------

# ---------- Host Stars Features Tab --------------

# -- Limit how many comparison stars can be selected (extra selections are dropped from the dropdown)
@app.callback(Output(component_id='compare_hosts', component_property='value'),
              Input(component_id='compare_hosts', component_property='value'))

def limit_compare_hosts(comparison_hosts):
    if comparison_hosts and len(comparison_hosts) > MAX_COMPARE:
        return comparison_hosts[:MAX_COMPARE]
    return dash.no_update

# -- Host star metallicity callback: the selected planet's host star, plus any stars picked for comparison
@app.callback([Output(component_id='host_metallicity', component_property='figure'),
               Output(component_id='metallicity_note', component_property='children')],
              [Input(component_id='dropdown', component_property='value'),
               Input(component_id='compare_hosts', component_property='value')])

# -- Function to generate the metallicity plot (horizontal bars, one per star, positive = more metal-rich than the Sun)
def host_metallicity(selected_planet, comparison_hosts):
    host = planet_hosts.get(selected_planet)
    comparison_hosts = (comparison_hosts or [])[:MAX_COMPARE]     # safety cap in case the dropdown limit hasn't applied yet
    names = list(dict.fromkeys(([host] if host else []) + comparison_hosts))
    data = stars.reindex(names)
    valid = np.isfinite(data['stellar_metallicity'])
    missing = data.index[~valid].tolist()
    data = data.loc[valid].sort_values('stellar_metallicity')
    values = data['stellar_metallicity']
    ratios = data['stellar_metallicity_ratio'].fillna('unspecified').astype(str)

    fig = go.Figure()
    fig.update_layout(template='plotly_dark', title='Host Star Metallicity Comparison', title_font_size=24, title_x=0.5,
                      height=max(350, 45 * len(data) + 150),
                      margin=dict(l=30, r=35, t=65, b=55), showlegend=False)
    fig.update_yaxes(type='category', automargin=True, title='Host star')
    fig.update_xaxes(title='Stellar metallicity (dex)', zeroline=False)

    if data.empty:
        fig.add_annotation(text='Select a host with a reported metallicity.',
                           x=0.5, y=0.5, xref='paper', yref='paper', showarrow=False)
    else:
        # blue = less metal-rich than the Sun, orange = more metal-rich
        colors = ['#58B5FF' if v < 0 else '#FFA657' if v > 0 else '#FFFFFF' for v in values]
        hover = '%{y}<br>Metallicity: %{x:+.3f} dex<br>Ratio: %{customdata}<extra></extra>'
        fig.add_bar(x=values, y=data.index, orientation='h', width=0.48,
                    marker_color=colors, customdata=ratios, hovertemplate=hover)
        # mark the end of each bar so a measurement of exactly zero stays visible
        fig.add_scatter(x=values, y=data.index, mode='markers',
                        marker=dict(color=colors, size=10), customdata=ratios, hovertemplate=hover)
        limit = max(0.1, 1.15 * values.abs().max())
        fig.update_xaxes(range=[-limit, limit])
        fig.add_vline(x=0, line_dash='dash', line_color='white', layer='below',
                      annotation_text='Sun (0 dex)', annotation_position='top')

    notes = []
    if missing:
        notes.append('No metallicity reported for ' + ', '.join(missing) + '.')
    if ratios.nunique() > 1 or 'unspecified' in ratios.values:
        notes.append('Abundance ratios differ or are unspecified. Hover over each star to check its ratio.')
    return fig, ' '.join(notes)

# -- Colors for the stars, by spectral class
STAR_COLORS = {
    'O': '#926CFF', 'B': '#4989FF', 'A': '#56D6FF', 'F': '#F3F5FF',
    'G': '#F6C477', 'K': '#FF8743', 'M': '#FF5168', 'WD': '#DC92FF',
    'SD': '#E08DB3', 'Other / unknown': '#939DA9'
}

# -- Function to build a log-log scatterplot of all host stars (colored by spectral class), with the selected planet's host star and the Sun highlighted
def stellar_comparison(selected_planet, xcol, ycol, xlabel, ylabel, title, details, solar_y, missing):
    # filter each chart independently so a missing mass never hides a valid temperature
    stellar_points = stars[[xcol, ycol, 'spectral_type']].copy()
    for field in (xcol, ycol):
        values = pd.to_numeric(stellar_points[field], errors='coerce')
        stellar_points[field] = values
        stellar_points = stellar_points.loc[np.isfinite(values) & (values > 0)].copy()

    # spectral class is the leading letter(s) of the spectral type (G2 V -> G)
    types = stellar_points['spectral_type'].fillna('Unknown').astype(str).str.strip().str.upper()
    stellar_points['spectral_type'] = types
    stellar_points['class'] = types.str.extract(
        r'^(WD|SD|[OBAFGKM])', expand=False
    ).fillna('Other / unknown')

    host = planet_hosts.get(selected_planet)
    others = stellar_points.loc[stellar_points.index != host]
    fig = go.Figure()
    hover = ('<b>%{text}</b><br>Spectral type: %{customdata}'
             '<br>' + details + '<extra></extra>')

    # one trace per spectral class, so each class can be turned on and off in the legend
    for label, color in STAR_COLORS.items():
        group = others.loc[others['class'] == label]
        if not group.empty:
            fig.add_trace(go.Scattergl(
                x=group[xcol], y=group[ycol], mode='markers', name=label,
                text=group.index.tolist(), customdata=group['spectral_type'],
                hovertemplate=hover, marker=dict(color=color, size=6, opacity=0.7)))

    # the selected planet's host star in green
    if host in stellar_points.index:
        chosen = stellar_points.loc[host]
        fig.add_trace(go.Scattergl(
            x=[chosen[xcol]], y=[chosen[ycol]], mode='markers',
            name=host, legend='legend2', text=[host],
            customdata=[chosen['spectral_type']], hovertemplate=hover,
            marker=dict(symbol='star', color='green', size=16, line=dict(color='white', width=1))))
    elif selected_planet:
        fig.add_annotation(text=f'{missing} unavailable for {host or selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=1.01, yanchor='bottom',
                           showarrow=False)

    # the Sun in yellow for reference (smaller than the green marker so the green rim stays visible if they overlap)
    fig.add_trace(go.Scattergl(
        x=[1], y=[solar_y], mode='markers', name='Sun', legend='legend2',
        marker=dict(symbol='star', color='#FFFF00', size=14,
                    line=dict(color='#302E16', width=1)),
        hovertemplate='<b>Sun</b><br>' + details + '<extra></extra>'))

    fig.update_layout(
        title=title, template='plotly_dark', height=880,
        xaxis=dict(type='log', title=xlabel),
        yaxis=dict(type='log', title=ylabel),
        legend=dict(title='Spectral type', orientation='h', y=-0.24),
        legend2=dict(x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(r=155, t=95, b=110), title_font_size=24, title_x=0.5)
    return fig

# -- Stellar mass vs. stellar radius scatterplot callback
@app.callback(Output(component_id='star_mass_radius_scatter', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def star_mass_radius_scatter(selected_planet):
    return stellar_comparison(selected_planet,
                              xcol='stellar_mass_solar_mass', ycol='stellar_rad_solar_rad',
                              xlabel='Stellar Mass (Solar Masses)', ylabel='Stellar Radius (Solar Radii)',
                              title='Host Star Mass vs. Radius Comparison',
                              details='Mass: %{x:.3g} solar masses<br>Radius: %{y:.3g} solar radii',
                              solar_y=1, missing='Mass or radius')

# -- Stellar luminosity vs. effective temperature scatterplot callback
@app.callback(Output(component_id='host_luminosity_temperature', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def host_luminosity_temperature(selected_planet):
    fig = stellar_comparison(selected_planet,
                             xcol='S_LUMINOSITY', ycol='stellar_effective_temp_k',
                             xlabel='Host Star Luminosity (Solar Luminosities)', ylabel='Effective Temperature (K)',
                             title='Host Star Temperature vs. Luminosity Comparison',
                             details='Luminosity: %{x:.4g} solar luminosities<br>Effective temperature: %{y:,.0f} K',
                             solar_y=5772, missing='Luminosity or temperature')

    # use equal Kelvin intervals (linear y-axis) and keep the same limits across planet selections
    temps = pd.to_numeric(stars['stellar_effective_temp_k'], errors='coerce')
    lum = pd.to_numeric(stars['S_LUMINOSITY'], errors='coerce')
    valid = temps[np.isfinite(temps) & (temps > 0) & np.isfinite(lum) & (lum > 0)]
    values = np.append(valid.to_numpy(dtype=float), 5772)
    low, high = values.min(), values.max()
    pad = max(250, (high - low) * 0.06)
    fig.update_yaxes(type='linear', range=[max(0, low - pad), high + pad],
                     nticks=8, tickformat=',.0f', ticks='outside', automargin=True)
    return fig

# -- Host star profile table callback: the star that hosts the selected planet
@app.callback(Output(component_id='star_table', component_property='children'),
              Input(component_id='dropdown', component_property='value'))

def star_table(selected_planet):
    star_query = text("""
        SELECT s.*
        FROM stellar_data s
        JOIN planet_stellar_relation r
            ON r.host_star_name = s.host_star_name
        WHERE r.planet_name = :name
    """)
    star = pd.read_sql_query(star_query, con=engine, params={'name': selected_planet})
    if star.empty:
        return dbc.Alert(f'No host star data found for {selected_planet}', color='warning')

    row = star.iloc[0]
    table_df = pd.DataFrame({
        'Property': [label for column, label in STAR_FIELDS],
        'Value': [format_value(column, row[column]) for column, label in STAR_FIELDS]
    })
    table = dbc.Table.from_dataframe(table_df, striped=True, hover=True, size='sm')

    return dbc.Card([
        dbc.CardHeader(html.H4(f'{row["host_star_name"]} (host of {selected_planet})', className='mb-0')),
        dbc.CardBody(table, style={'padding': '0'}),
    ])

# ---------- End of Host Stars Features Tab --------------

# ---------- General Data Trends Tab --------------

# -- Mass categories: (name, range label, bar color). The order here is the order of the bars.
MASS_CATEGORIES = [
    ('Dwarf-like',        'Mp < 1',          '#B0BEC5'),
    ('Earth-like',        '1 ≤ Mp < 2',      '#03A9F4'),
    ('Super-Earth-like',  '2 ≤ Mp < 8',      'darkblue'),
    ('Neptune-like',      '8 ≤ Mp ≤ 40',     'yellowgreen'),
    ('Super-Neptune-like','40 < Mp ≤ 80',    'green'),
    ('Saturn-like',       '80 < Mp ≤ 150',   'orange'),
    ('Super-Saturn-like', '150 < Mp < 318',  'orangered'),
    ('Jupiter-like',      '318 ≤ Mp ≤ 3180', 'palevioletred'),
    ('Super-Jupiter-like','Mp > 3180',       'maroon'),
]
MASS_NAMES = [name for name, rng, color in MASS_CATEGORIES]

# -- Assign a planet mass (Earth masses) to a category, using the same cutoffs as the notebook
def mass_category(mass):
    if pd.isna(mass):
        return None
    if mass < 1:
        return 'Dwarf-like'
    if mass < 2:
        return 'Earth-like'
    if mass < 8:
        return 'Super-Earth-like'
    if mass <= 40:
        return 'Neptune-like'
    if mass <= 80:
        return 'Super-Neptune-like'
    if mass <= 150:
        return 'Saturn-like'
    if mass < 318:
        return 'Super-Saturn-like'
    if mass <= 3180:
        return 'Jupiter-like'
    return 'Super-Jupiter-like'

# -- Load every planet's mass once; the category counts don't change with the dropdown
mass_df = (pd.read_sql_query('SELECT planet_name, planet_mass_earth_mass FROM planet_data', con=engine)
           .drop_duplicates('planet_name'))
mass_df['planet_mass_earth_mass'] = pd.to_numeric(mass_df['planet_mass_earth_mass'], errors='coerce')
mass_df['mass_category'] = mass_df['planet_mass_earth_mass'].apply(mass_category)
mass_counts = mass_df['mass_category'].value_counts().reindex(MASS_NAMES, fill_value=0)

# -- Mass category bar chart callback: how many planets are in each category, and where the selected planet falls
@app.callback(Output(component_id='mass_category_bar', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def mass_category_bar(selected_planet):
    counts = mass_counts.tolist()
    total = sum(counts)
    labels = [f'{name}<br>({rng})' for name, rng, color in MASS_CATEGORIES]
    colors = [color for name, rng, color in MASS_CATEGORIES]

    # which category the selected planet is in (None if it has no mass)
    selected = mass_df[mass_df['planet_name'] == selected_planet]
    selected_mass = selected['planet_mass_earth_mass'].iloc[0] if len(selected) > 0 else np.nan
    selected_category = mass_category(selected_mass)

    fig = go.Figure(go.Bar(
        x=labels, y=counts,
        text=[f'{n:,}<br>({n / total * 100:.1f}%)' for n in counts], textposition='outside',
        hovertemplate='%{x}<br>%{y:,} planets<extra></extra>',
        # outline the selected planet's bar in white
        marker=dict(color=colors,
                    line=dict(color=['white' if name == selected_category else 'rgba(0,0,0,0)' for name in MASS_NAMES],
                              width=[4 if name == selected_category else 0 for name in MASS_NAMES]))))

    if selected_category:
        i = MASS_NAMES.index(selected_category)
        # callout above the selected planet's bar (yshift lifts the arrow tip above the count label)
        fig.add_annotation(x=labels[i], y=counts[i], yshift=40, ax=0, ay=-45,
                           text=f'<b>{selected_planet}</b><br>{selected_mass:.3g} Earth masses',
                           showarrow=True, arrowhead=2, arrowwidth=2, arrowcolor='white',
                           font=dict(color='white'), bgcolor='green', bordercolor='white', borderpad=4)
    else:
        fig.add_annotation(text=f'No mass data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    fig.update_layout(
        template='plotly_dark', height=650, showlegend=False,
        title=f'Distribution of {total:,} of All {len(mass_df):,} Confirmed Exoplanets by Mass Category',
        title_font_size=24,
        title_x=0.5,
        xaxis_title='Mass category (Mp in Earth masses)',
        yaxis=dict(title='# of exoplanets', range=[0, max(counts) * 1.4]),   # headroom for the labels and callout
        margin=dict(t=80, b=60, l=60, r=40))
    return fig

# -- Radius categories: (name, range label, bar color). The order here is the order of the bars.
RADIUS_CATEGORIES = [
    ('Earth-like',        'Rp ≤ 1.5',      '#03A9F4'),
    ('Super-Earth-like',  '1.5 < Rp ≤ 2',  'darkblue'),
    ('Neptune-like',      '2 < Rp ≤ 4',    'yellowgreen'),
    ('Super-Neptune-like','4 < Rp ≤ 6',    'green'),
    ('Saturn-like',       '6 < Rp ≤ 9',    'orange'),
    ('Super-Saturn-like', '9 < Rp ≤ 11',   'orangered'),
    ('Jupiter-like',      '11 < Rp ≤ 15',  'palevioletred'),
    ('Super-Jupiter-like','Rp > 15',       'maroon'),
]
RADIUS_NAMES = [name for name, rng, color in RADIUS_CATEGORIES]

# -- Assign a planet radius (Earth radii) to a category, using the same cutoffs as the notebook
def radius_category(radius):
    if pd.isna(radius):
        return None
    if radius <= 1.5:
        return 'Earth-like'
    if radius <= 2:
        return 'Super-Earth-like'
    if radius <= 4:
        return 'Neptune-like'
    if radius <= 6:
        return 'Super-Neptune-like'
    if radius <= 9:
        return 'Saturn-like'
    if radius <= 11:
        return 'Super-Saturn-like'
    if radius <= 15:
        return 'Jupiter-like'
    return 'Super-Jupiter-like'

# -- Load every planet's radius once; the category counts don't change with the dropdown
rad_df = (pd.read_sql_query('SELECT planet_name, planet_rad_earth_rad FROM planet_data', con=engine)
          .drop_duplicates('planet_name'))
rad_df['planet_rad_earth_rad'] = pd.to_numeric(rad_df['planet_rad_earth_rad'], errors='coerce')
rad_df['radius_category'] = rad_df['planet_rad_earth_rad'].apply(radius_category)
radius_counts = rad_df['radius_category'].value_counts().reindex(RADIUS_NAMES, fill_value=0)

# -- Radius category bar chart callback: how many planets are in each category, and where the selected planet falls
@app.callback(Output(component_id='radius_category_bar', component_property='figure'),
              Input(component_id='dropdown', component_property='value'))

def radius_category_bar(selected_planet):
    counts = radius_counts.tolist()
    total = sum(counts)
    labels = [f'{name}<br>({rng})' for name, rng, color in RADIUS_CATEGORIES]
    colors = [color for name, rng, color in RADIUS_CATEGORIES]

    # which category the selected planet is in (None if it has no radius)
    selected = rad_df[rad_df['planet_name'] == selected_planet]
    selected_radius = selected['planet_rad_earth_rad'].iloc[0] if len(selected) > 0 else np.nan
    selected_category = radius_category(selected_radius)

    fig = go.Figure(go.Bar(
        x=labels, y=counts,
        text=[f'{n:,}<br>({n / total * 100:.1f}%)' for n in counts], textposition='outside',
        hovertemplate='%{x}<br>%{y:,} planets<extra></extra>',
        # outline the selected planet's bar in white
        marker=dict(color=colors,
                    line=dict(color=['white' if name == selected_category else 'rgba(0,0,0,0)' for name in RADIUS_NAMES],
                              width=[4 if name == selected_category else 0 for name in RADIUS_NAMES]))))

    if selected_category:
        i = RADIUS_NAMES.index(selected_category)
        # callout above the selected planet's bar (yshift lifts the arrow tip above the count label)
        fig.add_annotation(x=labels[i], y=counts[i], yshift=40, ax=0, ay=-45,
                           text=f'<b>{selected_planet}</b><br>{selected_radius:.3g} Earth radii',
                           showarrow=True, arrowhead=2, arrowwidth=2, arrowcolor='white',
                           font=dict(color='white'), bgcolor='green', bordercolor='white', borderpad=4)
    else:
        fig.add_annotation(text=f'No radius data for {selected_planet}',
                           xref='paper', yref='paper', x=0.5, y=0.97, showarrow=False)

    fig.update_layout(
        template='plotly_dark', height=650, showlegend=False,
        title=f'Distribution of {total:,} of All {len(rad_df):,} Confirmed Exoplanets by Radius Category',
        title_font_size=24,
        title_x=0.5,
        xaxis_title='Radius category (Rp in Earth radii)',
        yaxis=dict(title='# of exoplanets', range=[0, max(counts) * 1.4]),   # headroom for the labels and callout
        margin=dict(t=80, b=60, l=60, r=40))
    return fig

# ---------- End of General Data Trends Tab --------------

# -- run the dashboard
#if __name__ == '__main__':
    #app.run(debug=True, host='localhost', port=8050) 
if __name__ == '__main__':
    app.run(debug=True) 