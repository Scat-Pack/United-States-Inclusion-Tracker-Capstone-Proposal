"""Idea 2: average outcome rates in five equal groups of tracts, by one condition."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from src.frontend import insights as ins  # noqa: E402

st.set_page_config(page_title='Quintiles', layout='wide')
st.title('Health by neighborhood group')
st.write('Georgia tracts are split into five equal groups by the condition you pick, '
         'from the lowest 20% to the highest 20%. Bars show the average outcome rate '
         'in each group, weighted by population.')

all_measures = ins.stop_on_error(ins.measures)
outcomes = ins.by_category(all_measures, 'outcome')
condition = ins.pick('Group tracts by', ins.by_category(all_measures, 'condition'),
                     'internet_access')
by_code = {m['code']: m for m in outcomes}
chosen = st.multiselect(
    'Health outcomes (up to 3)', list(by_code), default=['diabetes', 'depression', 'heart_disease'],
    max_selections=3, format_func=lambda c: by_code[c]['name'],
)
if not chosen:
    st.warning('Pick at least one health outcome.')
    st.stop()

tracts = ins.stop_on_error(ins.tract_frame)
data = tracts.dropna(subset=[condition['code']]).copy()
names = ['Lowest 20%', '2nd', '3rd', '4th', 'Highest 20%']
data['group'] = pd.qcut(data[condition['code']].rank(method='first'), 5, labels=names)

rows = []
for group, part in data.groupby('group', observed=True):
    span = f"{part[condition['code']].min():.0f}-{part[condition['code']].max():.0f}%"
    for code in chosen:
        rows.append({'Group': group, 'Range': span, 'Outcome': by_code[code]['name'],
                     'Rate': ins.weighted_mean(part[code], part['population']),
                     'Tracts': len(part)})
table = pd.DataFrame(rows)

fig = px.bar(
    table, x='Group', y='Rate', color='Outcome', barmode='group',
    category_orders={'Group': names}, color_discrete_sequence=ins.SERIES,
    hover_data={'Range': True, 'Tracts': True, 'Rate': ':.1f'},
    labels={'Group': f"{condition['name']}: tract group", 'Rate': 'Average rate (% of adults)'},
)
fig.update_layout(height=520, bargap=0.25, bargroupgap=0.08, margin={'t': 20},
                  legend={'orientation': 'h', 'y': 1.08, 'title': None})
st.plotly_chart(fig, use_container_width=True)

first = table[table['Group'] == names[0]].set_index('Outcome')['Rate']
last = table[table['Group'] == names[-1]].set_index('Outcome')['Rate']
for name in first.index:
    st.write(f"**{name}:** {first[name]:.1f}% in the lowest group vs. "
             f"{last[name]:.1f}% in the highest group "
             f"({last[name] - first[name]:+.1f} points).")
ins.footer()
