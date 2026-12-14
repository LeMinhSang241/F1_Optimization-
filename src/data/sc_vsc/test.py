import pandas as pd

summary = pd.read_parquet(
    "src/data/sc_vsc_data/processed/race_sc_vsc_summary.parquet"
)

events = pd.read_parquet(
    "src/data/sc_vsc_data/processed/sc_vsc_events.parquet"
)

summary.to_csv("race_sc_vsc_summary.csv", index=False)
events.to_csv("sc_vsc_events.csv", index=False)