"""Idea 5: side-by-side county maps of a condition and an outcome."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from src.frontend import insights as ins  # noqa: E402

st.set_page_config(page_title='County map', layout='wide')
st.title('Where do the problems cluster?')
st.write('Tract values averaged to each of Georgia\'s 159 counties, weighted by '
         'population. Darker means a higher value.')

all_measures = ins.stop_on_error(ins.measures)
left, right = st.columns(2)
with left:
    condition = ins.pick('Community condition', ins.by_category(all_measures, 'condition'),
                         'internet_access')
with right:
    outcome = ins.pick('Health outcome', ins.by_category(all_measures, 'outcome'), 'diabetes')

tracts = ins.stop_on_error(ins.tract_frame)
names = ins.county_names()
rows = []
for fips, part in tracts.groupby('county_fips'):
    rows.append({'county_fips': fips, 'County': names.get(fips, fips),
                 'Tracts': len(part), 'Population': int(part['population'].fillna(0).sum()),
                 condition['code']: ins.weighted_mean(part[condition['code']], part['population']),
                 outcome['code']: ins.weighted_mean(part[outcome['code']], part['population'])})
counties = pd.DataFrame(rows)


def county_map(measure):
    # 'white-bg' draws only the county shapes, so the map needs no internet
    fig = px.choropleth_mapbox(
        counties, geojson=ins.county_shapes(), locations='county_fips', featureidkey='id',
        color=measure['code'], hover_name='County', color_continuous_scale=ins.SEQUENTIAL,
        hover_data={'county_fips': False, 'Tracts': True, 'Population': ':,',
                    measure['code']: ':.1f'},
        labels={measure['code']: f"{measure['name']} (%)"},
        mapbox_style='white-bg', center={'lat': 32.65, 'lon': -83.4}, zoom=5.6,
    )
    fig.update_traces(marker_line_color='#ffffff', marker_line_width=0.5)
    fig.update_layout(height=560, margin={'t': 10, 'b': 0, 'l': 0, 'r': 0},
                      coloraxis_colorbar={'title': '%', 'thickness': 12})
    return fig


left, right = st.columns(2)
with left:
    st.subheader(condition['name'])
    st.plotly_chart(county_map(condition), use_container_width=True)
with right:
    st.subheader(outcome['name'])
    st.plotly_chart(county_map(outcome), use_container_width=True)

st.caption('For conditions, higher is better; for health outcomes, higher is worse.')
with st.expander('County table'):
    st.dataframe(counties.drop(columns='county_fips').sort_values(outcome['code'],
                                                                  ascending=False),
                 hide_index=True, use_container_width=True)
ins.footer()
