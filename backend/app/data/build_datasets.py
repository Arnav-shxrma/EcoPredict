"""Merges the 4 raw datasets (2015-2025) into datasets/processed/state_environmental_data.csv"""
import os
import pandas as pd

RAW_DIR = os.path.join(os.path.dirname(__file__), "../../../datasets/raw")
OUT_PATH = os.path.join(os.path.dirname(__file__), "../../../datasets/processed/state_environmental_data.csv")

def build_processed_dataset() -> pd.DataFrame:
    df_fsi = pd.read_csv(os.path.join(RAW_DIR, "raw_fsi_forest_carbon_2015_2025.csv"))
    df_water = pd.read_csv(os.path.join(RAW_DIR, "raw_cgwb_cwc_water_resources_2015_2025.csv"))
    df_energy = pd.read_csv(os.path.join(RAW_DIR, "raw_mnre_moefcc_energy_emissions_2015_2025.csv"))
    df_climate = pd.read_csv(os.path.join(RAW_DIR, "raw_cpcb_imd_icar_air_soil_climate_2015_2025.csv"))
    merged = (
        df_fsi.merge(df_water, on=["state", "year"], validate="one_to_one")
        .merge(df_energy, on=["state", "year"], validate="one_to_one")
        .merge(df_climate, on=["state", "year"], validate="one_to_one")
        .sort_values(["state", "year"]).reset_index(drop=True)
    )
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    merged.to_csv(OUT_PATH, index=False)
    return merged

if __name__ == "__main__":
    df = build_processed_dataset()
    print(f"Built {len(df)} rows across {df['state'].nunique()} states ({df['year'].min()}-{df['year'].max()}).")
