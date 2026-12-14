import pandas as pd

# Load completed duration observations
df = pd.read_csv("src/data/sc_vsc_data/distributions/sc_vsc_durations_samples.csv")

# Keep SC and VSC separate
SC_DURATIONS = (
    df.loc[df["Type"] == "SC", "DurationSeconds"]
    .dropna()
    .to_numpy()
)

VSC_DURATIONS = (
    df.loc[df["Type"] == "VSC", "DurationSeconds"]
    .dropna()
    .to_numpy()
)

# Sample sizes
DURATION_SAMPLE_SIZES = {
    "SC": len(SC_DURATIONS),
    "VSC": len(VSC_DURATIONS),
}