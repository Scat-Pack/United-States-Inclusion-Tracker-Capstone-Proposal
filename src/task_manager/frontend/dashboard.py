import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(
    page_title='United States Inclusion Tracker: Community Conditions & Long-Term Health',
    layout='wide'
)

st.title("United States Inclusion Tracker: Community Conditions & Long-Term Health")
st.markdown(
    "The visualization of the United States Volunteer Inclusion Tracker."
    "Health outcomes across Georgia census tracts."
)

st.info("The display of API Data.")

# Grabbing available measures
st.cache_data
def fetch_measures():
    data = [
        {
            'code': 'insurance',
            'name': 'Health Insurance Coverage',
            'source': 'mastercard',
            'category': 'condition',
            'unit': 'percent'

        },
        {
            'code': 'Depression',
            'name': 'Depression among adults',
            'source':'cdc_places',
            'category': 'outcome',
            'unit':'percent'

        }
    ]

    return data

# Fetch census tract data
@st.cache_data
def fetch_tract_data(measure):
    if measure == 'depression':
        data = {
            "measure": "depression",
            "count": 2,
            "results": [
                {
                    "geoid": "13121001234",
                    "county_fips": "13121",
                    "value": 21.4,
                    "year": 2023
                },
                {
                    "geoid": "13121001234",
                    "county_fips": "13121",
                    "value": 21.4,
                    "year": 2023
                }
            ]
        }
    elif measure == 'insurance':
        data = {
            "measure": "insurance",
            "count": 2,
            "results": [
                {
                    "geoid": "13121001234",
                    "county_fips": "13121",
                    "value": 88.1,
                    "year": 2024
                },
                {
                    "geoid": "13121001234",
                    "county_fips": "13121",
                    "value": 91.2,
                    "year": 2024
                }
            ]
        }
    else:
        return pd.DataFrame()
    return pd.DataFrame(data["results"])

# Data structure: Available health and community measures
measures = fetch_measures()
measure_list = [item['name'] for item in measures]

measure_code = {
    item["name"]: item["code"] for item in measures
}

#filters
st.sidebar.header('Filters')
st.sidebar.write("State: Georgia")

selected_measure = st.sidebar.selectbox(
    "Select Measure",
    measure_list
)

measure_code = measure_code[selected_measure]

#Fetch Data
df = fetch_tract_data(measure_code)

if df.empty:
    st.warning("No data available for this measure.")
    st.stop()


#layout

col1, col2 = st.columns(2)

with col1:
    st.subheader("Census Tract Data")
    st.dataframe(df, hide_index=True)

with col2:
    st.subheader(selected_measure)
    fig = px.bar(
        x='geoid',
        y='value',
        hover_name='geoid',
        hover_data= ['county_fips', 'year'],
        labels={
            'geoid':'Census Tract',
            'value':'Percentage %'
        },
        title = f'{selected_measure} by Census Tract'
    )
    st.plotly_chart(fig, use_container_width=True)

#Data Source
selected_source = next(
    item["source"] for item in measures
    if item["code"] == measure_code
)

st.caption(f'Source: {selected_source} | Mock data')

st.caption(
    'Community-level associations do not establish causation.'
)