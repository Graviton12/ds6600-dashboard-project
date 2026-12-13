# -- imports for the dashboard application
import numpy as np
import pandas as pd
import os
import psycopg
import dotenv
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
dotenv.load_dotenv()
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

# -- Add a custom style sheet to control how the dashboard looks
external_stylesheets = [dbc.themes.DARKLY]

# -- Define the Dash app as a Python variable
app = Dash(__name__, external_stylesheets=external_stylesheets)

# -- Populate the Dashboard's layout
app.layout = html.Div(
    [
        html.H1('Exoplanet Potential Habitability and Earth-Like Similarity Dashboard'),
        dcc.Dropdown(id = 'dropdown', options=dropdown_options, value=default_planet, style={'marginBottom': '20px', 'color': '#212529'}),
        dcc.Tabs(
            [
                dcc.Tab(label = 'Exoplanet Features', children = [
                        dbc.Row([
                            dbc.Col([
                                dcc.Graph(id='mass_radius_scatter', style={'height': '500px', 'marginBottom': '40px'}), 
                                dcc.Graph(id='distance_temp_scatter', style={'height': '500px', 'marginBottom': '40px'}),
                                dcc.Graph(id='period_radius_scatter')], md=8), 
                            dbc.Col([
                                html.Div(id='planet_table', style={'marginBottom': '30px'}),
                                dcc.Graph(id='planet_type_donut', style={'marginBottom': '30px'}),
                                dcc.Graph(id='temp_class_donut')], md=4),
                        ]),
                        html.H2('Exoplanet Comparison by Parameter', style={'marginTop': '40px', 'textAlign': 'center'}),
                        dcc.Graph(id='histogram_grid'), 
                ]),
                dcc.Tab(label = 'Potential Habitability and Earth-Like Similarity', children = []),
                dcc.Tab(label = 'Host Star Features', children = []),
                dcc.Tab(label = 'General Trends', children = [])
                ]
            ),
            # -- About section: author and data sources
        html.Hr(style={'marginTop': '60px'}),
        dbc.Row([
            dbc.Col([
                html.H4('About this dashboard'),
                html.P('This dashboard was created by Samia Mahmood for DS 6600: Data Engineering, '
                       'Data Management and Visualization. It lets you pick any confirmed exoplanet and see '
                       'how its size, orbit, temperature and discovery compare with the rest of the catalog '
                       'and with Earth.'),
                html.P('Data was pulled from the sources on the right with a Prefect pipeline, cleaned and '
                       'merged into a set of normalized tables, and stored in a PostgreSQL database hosted on Neon. '
                       'The code is available on ',
                       style={'display': 'inline'}),
                html.A('GitHub', href='https://github.com/Graviton12/ds6600-dashboard-project',
                       target='_blank', style={'display': 'inline', 'color': '#4da6ff'}),
                html.Span(' . '),
                html.A('LinkedIn', href='https://www.linkedin.com/in/samia-mahmood-29447b2a5',
                       target='_blank', style={'display': 'inline', 'color': '#4da6ff'}),
            ], md=6),
            dbc.Col([
                html.H4('Data sources'),
                html.Ul([
                    html.Li([html.A('NASA Exoplanet Archive', target='_blank',
                                    href='https://exoplanetarchive.ipac.caltech.edu', style={'color': '#4da6ff'}),
                             ': planetary systems table (default parameter set), including planet, '
                             'host star and discovery data.']),
                    html.Li([html.A('NASA Exoplanet Archive: TESS Objects of Interest (TOI)', target='_blank',
                                    href='https://exoplanetarchive.ipac.caltech.edu', style={'color': '#4da6ff'}),
                             ': transit data for planets found by the TESS mission.']),
                    html.Li([html.A('Habitable Worlds Catalog', target='_blank',
                                    href='https://phl.upr.edu/hwc', style={'color': '#4da6ff'}),
                             ': planet type, temperature class, habitable zone and Earth Similarity '
                             'data from the Planetary Habitability Laboratory, University of Puerto Rico at Arecibo.']),
                ]),
                html.P('Notes: some planet masses are estimated from their radius instead of measured. '
                       'Orbital velocity is calculated from period and distance, assuming a circular orbit. '
                       'Earth is shown for reference using standard values.',
                       style={'fontSize': '0.9em', 'opacity': '0.8'}),
            ], md=6),
        ], style={'marginBottom': '40px'}),
    ]
)

# -- Define the callbacks: functions that map a user's action to a result on the dashboard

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
        title_font_size=24)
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
    title_font_size=24)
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
        title_font_size=24)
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

# -- run the dashboard
if __name__ == '__main__':
    app.run(debug=True, host='localhost', port=8050) 