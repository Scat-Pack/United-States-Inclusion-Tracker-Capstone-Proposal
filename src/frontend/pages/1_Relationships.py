"""Idea 1: scatter of one condition against one outcome, with a trend line and r."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.frontend import insights as ins  # noqa: E402

st.set_page_config(page_title='Relationships', layout='wide')
st.title('Condition vs. health outcome')
st.write('Each dot is one Georgia census tract. The orange line is the overall trend.')

all_measures = ins.stop_on_error(ins.measures)
left, right = st.columns(2)
with left:
    condition = ins.pick('Community condition', ins.by_category(all_measures, 'condition'),
                         'internet_access')
with right:
    outcome = ins.pick('Health outcome', ins.by_category(all_measures, 'outcome'), 'diabetes')

tracts = ins.stop_on_error(ins.tract_frame)
data = tracts.dropna(subset=[condition['code'], outcome['code']])
corr = ins.stop_on_error(ins.correlations)
match = corr[(corr['condition'] == condition['code']) & (corr['outcome'] == outcome['code'])]
row = match.iloc[0] if not match.empty else None

if row is not None:
    st.info(ins.describe(row['r'], condition, outcome))
    a, b, c, d = st.columns(4)
    a.metric('Correlation (r)', f"{row['r']:.2f}")
    b.metric('Controlling for income', f"{row['r_controlled']:.2f}")
    c.metric('Population-weighted', f"{row['r_weighted']:.2f}")
    d.metric('Tracts', f"{int(row['n']):,}")

fig = px.scatter(
    data, x=condition['code'], y=outcome['code'],
    hover_data={'geoid': True, 'county_fips': True, 'population': ':,'},
    labels={condition['code']: ins.label(condition) + ' (%)',
            outcome['code']: ins.label(outcome) + ' (%)', 'geoid': 'Tract',
            'county_fips': 'County', 'population': 'Population'},
    opacity=0.45, color_discrete_sequence=[ins.SERIES[0]],
)
fig.update_traces(marker={'size': 8, 'line': {'width': 0}})
if len(data) > 1:
    slope, intercept = np.polyfit(data[condition['code']], data[outcome['code']], 1)
    xs = np.linspace(data[condition['code']].min(), data[condition['code']].max(), 50)
    fig.add_trace(go.Scatter(x=xs, y=slope * xs + intercept, mode='lines', name='Trend',
                             line={'color': ins.SERIES[1], 'width': 2}, hoverinfo='skip'))
fig.update_layout(height=560, showlegend=False, margin={'t': 20})
st.plotly_chart(fig, use_container_width=True)
ins.footer()
