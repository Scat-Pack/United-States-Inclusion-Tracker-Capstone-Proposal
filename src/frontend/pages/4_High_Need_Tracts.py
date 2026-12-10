"""Idea 6: tracts that are among the worst on both a condition and an outcome."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src.frontend import api_client  # noqa: E402
from src.frontend import insights as ins  # noqa: E402

st.set_page_config(page_title='High-need tracts', layout='wide')
st.title('High-need tracts')
st.write('Tracts in the worst share of Georgia on **both** measures: the lowest values '
         'for the condition and the highest rates for the health outcome. Need score = '
         'how far into the bad end a tract sits on both (maximum 2).')

all_measures = ins.stop_on_error(ins.measures)
left, middle, right = st.columns([2, 2, 1])
with left:
    condition = ins.pick('Community condition', ins.by_category(all_measures, 'condition'),
                         'internet_access')
with middle:
    outcome = ins.pick('Health outcome', ins.by_category(all_measures, 'outcome'), 'diabetes')
with right:
    share = st.select_slider('Worst share', options=[0.1, 0.15, 0.2, 0.25, 0.3], value=0.2,
                             format_func=lambda v: f'{v:.0%}')

body = ins.stop_on_error(api_client.get_priority, condition['code'], outcome['code'],
                         state=ins.STATE, share=share, limit=500)
results = pd.DataFrame(body['results'])
if results.empty:
    st.info('No tracts are in the worst share on both measures.')
    st.stop()

names = ins.county_names()
table = pd.DataFrame({
    'Tract': results['geoid'],
    'County': results['county_fips'].map(names).fillna(results['county_fips']),
    'Population': results['population'],
    f"{condition['name']} (%)": results['condition_value'],
    f"{outcome['name']} (%)": results['outcome_value'],
    'Need score': results['need_score'],
})
a, b, c = st.columns(3)
a.metric('High-need tracts', f'{len(table):,}')
b.metric('People living in them', f"{int(table['Population'].fillna(0).sum()):,}")
c.metric('Counties', f"{table['County'].nunique():,}")

st.dataframe(table, hide_index=True, use_container_width=True, column_config={
    'Need score': st.column_config.ProgressColumn(format='%.2f', min_value=1, max_value=2)})
st.download_button('Download CSV', table.to_csv(index=False).encode(),
                   file_name=f"high_need_{condition['code']}_{outcome['code']}.csv",
                   mime='text/csv')

ins.footer()
