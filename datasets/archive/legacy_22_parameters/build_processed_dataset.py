"""LEGACY: aggregates the old district-level raw/data.csv (invasive-species project) into processed/legacy_district_aggregate.csv.
It no longer overwrites state_environmental_data.csv, which is built by backend/app/data/build_datasets.py."""
Run from anywhere:  python datasets/build_processed_dataset.py
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
raw = pd.read_csv(os.path.join(HERE, "raw", "data.csv"))

raw["_green"] = raw["Spread_Rate"].clip(lower=0)  # new hectares gained (ignore contraction)
raw["_energy_mwh"] = raw["Biomass_Yield_MT"] * 1000 * raw["Calorific_Value_MJ_kg"] / 3600  # MJ -> MWh

g = raw.groupby(["State", "Year"])
out = pd.DataFrame({
    "biomass_obtained": g["Biomass_Yield_MT"].sum(),
    "carbon_sequestration": g["Carbon_Seq_MT"].sum(),
    "green_cover_increase": g["_green"].sum(),
    "renewable_energy_generation": g["_energy_mwh"].sum(),
    "groundwater_depletion": g["Groundwater_Depth_m"].mean(),
    "land_degradation": g["Area_Invaded_ha"].sum(),
    "water_consumption": g["Water_Consumed_ML"].sum() / 1000,  # ML -> million m3
}).round(2).reset_index().rename(columns={"State": "state", "Year": "year"})

path = os.path.join(HERE, "processed", "legacy_district_aggregate.csv")
out.to_csv(path, index=False)
print(f"Wrote {len(out)} rows -> {path}")
