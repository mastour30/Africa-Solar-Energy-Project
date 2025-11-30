
import os
import pandas as pd
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask
from shapely.geometry import mapping
import plotly.express as px
import plotly.figure_factory as ff

# =========================
# Step 1: Define file paths
# =========================
excel_path = r"C:\Users\scorpion\OneDrive\Desktop\AfricaEnergyProject\Data\Africa Energy Database_Kaggle.xlsx"
ghi_path = r"C:\Users\scorpion\OneDrive\Desktop\AfricaEnergyProject\Data\Sub-Saharan-Africa_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF\GHI.tif"
shapefile_path = r"C:\Users\scorpion\OneDrive\Desktop\AfricaEnergyProject\Data\naturalearth_countries\ne_110m_admin_0_countries.shp"

output_excel = r"C:\Users\scorpion\OneDrive\Desktop\AfricaEnergyProject\Data\Africa_GHI_by_Country.xlsx"
outputs_folder = r"C:\Users\scorpion\OneDrive\Desktop\AfricaEnergyProject\Outputs"

os.makedirs(outputs_folder, exist_ok=True)

# =========================
# Step 2: Load and clean data
# =========================
df = pd.read_excel(excel_path)
df = df.dropna(subset=["Country", "GDP_per_capita", "Electricity_Prodn_b_kwh"])

world = gpd.read_file(shapefile_path)
africa = world[world['CONTINENT'] == 'Africa'].copy()
africa = africa.rename(columns={'NAME': 'Country'})

# Merge economic data
africa = africa.merge(df, on='Country', how='left')

# =========================
# Step 3: Calculate average GHI per country
# =========================
with rasterio.open(ghi_path) as src:
    if africa.crs != src.crs:
        africa = africa.to_crs(src.crs)

    ghi_values = []
    for _, row in africa.iterrows():
        geom = [mapping(row.geometry)]
        try:
            out, _ = mask(src, geom, crop=True, all_touched=True)
            data = out[0]
            masked = np.ma.masked_invalid(data)
            ghi_values.append(masked.mean())
        except:
            ghi_values.append(np.nan)

africa["avg_GHI"] = ghi_values

# Save intermediate Excel
africa[["Country", "avg_GHI", "GDP_per_capita", "Electricity_Prodn_b_kwh"]].to_excel(output_excel, index=False)
print(f"✅ Saved updated Excel: {output_excel}")

# =========================
# Step 4: Identify top 10 and top 3 targets
# =========================
# Normalize columns for scoring
africa["GDP_norm"] = (africa["GDP_per_capita"] - africa["GDP_per_capita"].min()) / \
                     (africa["GDP_per_capita"].max() - africa["GDP_per_capita"].min())

africa["GHI_norm"] = (africa["avg_GHI"] - africa["avg_GHI"].min()) / \
                     (africa["avg_GHI"].max() - africa["avg_GHI"].min())

africa["ELEC_norm"] = 1 - (
    (africa["Electricity_Prodn_b_kwh"] - africa["Electricity_Prodn_b_kwh"].min()) /
    (africa["Electricity_Prodn_b_kwh"].max() - africa["Electricity_Prodn_b_kwh"].min())
)

# Weighted score
africa["score"] = 0.4 * africa["GDP_norm"] + 0.4 * africa["GHI_norm"] + 0.2 * africa["ELEC_norm"]

# Top 10 countries by GHI
top10 = africa.nlargest(10, "avg_GHI")[["Country", "avg_GHI", "GDP_per_capita", "Electricity_Prodn_b_kwh"]]

# Top 3 investment targets
top3_targets = africa.nlargest(3, "score")[["Country", "avg_GHI", "GDP_per_capita", "Electricity_Prodn_b_kwh", "score"]]
print("\n🔝 Top 3 Investment Targets:")
print(top3_targets)

# Save top 3 targets
top3_targets.to_excel(os.path.join(outputs_folder, "top3_investment_targets.xlsx"), index=False)

# =========================
# Step 5: Visualizations
# =========================
# 1. GHI across Africa
fig1 = px.choropleth(
    africa,
    geojson=africa.geometry,
    locations=africa.index,
    color="avg_GHI",
    color_continuous_scale="YlOrRd",
    hover_name="Country",
    title="Solar Irradiation (GHI) Across Africa"
)
fig1.update_geos(fitbounds="locations", visible=False)
fig1.write_html(os.path.join(outputs_folder, "ghi_map.html"))
fig1.show()

# 2. Top 10 countries by GHI
fig2 = px.choropleth(
    top10,
    geojson=africa.set_index("Country").loc[top10["Country"]].geometry,
    locations=top10["Country"],
    color="avg_GHI",
    color_continuous_scale="YlOrRd",
    hover_name="Country",
    title="Top 10 Countries by Solar Irradiation (GHI)"
)
fig2.update_geos(fitbounds="locations", visible=False)
fig2.write_html(os.path.join(outputs_folder, "top10_ghi_map.html"))
fig2.show()

# 3. Top 3 investment targets
highlight = africa[africa["Country"].isin(top3_targets["Country"])]
fig3 = px.choropleth(
    highlight,
    geojson=highlight.geometry,
    locations=highlight.index,
    color="score",
    hover_data=["Country", "avg_GHI", "GDP_per_capita", "Electricity_Prodn_b_kwh", "score"],
    color_continuous_scale="Viridis",
    title="Top 3 Investment Targets (Smart Scoring Model)"
)
fig3.update_geos(fitbounds="locations", visible=False)
fig3.write_html(os.path.join(outputs_folder, "top3_score_map.html"))
fig3.show()

# 4. Scatter plot: GDP vs GHI
scatter = px.scatter(
    africa.dropna(subset=['avg_GHI','GDP_per_capita']),
    x='GDP_per_capita', y='avg_GHI',
    size='Electricity_Prodn_b_kwh', hover_name='Country',
    title='GDP per capita vs Avg GHI (size = Electricity Production)'
)
scatter.write_image(os.path.join(outputs_folder, "scatter_gdp_ghi.png"), scale=2)
scatter.show()

# 5. Histogram of avg GHI
hist = px.histogram(
    africa, x='avg_GHI', nbins=30,
    title='Distribution of Average GHI across African countries'
)
hist.write_image(os.path.join(outputs_folder, "hist_avg_ghi.png"), scale=2)
hist.show()

# =========================
# Step 6: Correlation matrix
# =========================
vars_of_interest = ['avg_GHI', 'GDP_per_capita', 'Electricity_Prodn_b_kwh']
num = africa[vars_of_interest].dropna()
corr = num.corr()

# Save correlation matrix to Excel
corr.to_excel(os.path.join(outputs_folder, "correlation_matrix.xlsx"))
print("\n✅ Correlation matrix saved.")

# Visualize correlation matrix with Plotly
heat = ff.create_annotated_heatmap(
    z=corr.values.round(2).tolist(),
    x=list(corr.columns),
    y=list(corr.index),
    colorscale='Viridis'
)
heat.update_layout(title_text='Correlation Matrix of GHI, GDP, and Electricity Production')
heat.write_html(os.path.join(outputs_folder, "correlation_matrix.html"))
heat.show()










