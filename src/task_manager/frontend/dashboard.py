import streamlit as st
import pandas as pd
import plotly.express as px
import api_client

State = 'GA'
TOP_N = 20
Source_Labels = {'mastercard': 'Mastercard Inclusive Growth Score', 'cdc_places': 'CDC PLACES' }

st.cache_data(ttl=300, show_spinner=False)
def load_measures():
    return api_client.get_measures()

st.cache_data(ttl=300, show_spinner=False)
def load_tracts(measure):
    return api_client.get_tracts(measure, state=State)

def pick_tracts(df, which, n=TOP_N):
    #Purpose is to return the highest N or lowest tracts, ordered for a horizontal bar chart.
    if which == 'Highest':
        return df.nlargest(n, 'value').sort_values('value')
    return df.nsmallest(n, 'value').sort_values('value', ascending=False)

st.set_page_config(page_title='Community Conditions & Long-Term Health', layout='wide')
st.title('Community Conditions & Long-Term Health')
st.caption("Georgia's census tracts · Mastercard Inclusive Growth Score ad CDC Places")

try:
    measures = load_measures()
except api_client.ApiError as e:
    st.error(str(e))
    st.stop()

if not measures:
    st.warning('The API has returned no data. Has the database been loaded?')
    st.stop()

by_code = {m['code']: m for m in measures}
code = st.selectbox(
    'Measure',
    options=list(by_code), format_func=lambda c: f'{by_code[c]["name"]} ({by_code[c]["category"]})',

)

measure = by_code[code]

try:
    data = load_tracts(code)
except api_client.ApiError as e:
    st.error(str(e))
    st.stop()

df = pd.DataFrame(data.get('results', []))
if df.empty:
    st.info(f'No Georgia tract values for {measure["name"]}.')
    st.stop()

df['value'] = pd.to_numeric(df['value'], errors='coerce')
df = df.dropna(subset=['value'])
unit = measure.get('unit', '')
year = df['year'].iloc[0] if 'year' in df else ''
source = Source_Labels.get(measure.get('source'), measure.get('source', ''))

which = st.radio('Show', ['Highest', 'Lowest'], horizontal=True)
chart_df = pick_tracts(df, which)

fig = px.bar(
    chart_df,
    x='value',
    y='geoid',
    orientation='h',
    hover_data=['county_fips', 'year'],
    labels={'value': f'{measure['name']} ({unit})', 'geoid': 'Tract'},
    title=f'{which} {len(chart_df)} Georgia tracts: {measure['name']}',
)
fig.update_layout(height=600, yaxis={'type': 'cateogory'})
st.plotly_chart(fig, use_container_width=True)
st.caption(f'Source: {source}, {year}. {len(df):,} tracts with data.')

st.subheader('All tracts')
st.dataframe(
    df.sort_values('value', ascending=False)[['geoid', 'county_fips', 'value', 'year']],
    hide_index=True,
    use_container_width=True,

)