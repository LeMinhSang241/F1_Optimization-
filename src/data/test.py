"""Print the official race classification for the 2023 Italian Grand Prix."""

from pathlib import Path

import fastf1


DATA_DIR = Path(__file__).resolve().parent
CACHE_DIR = DATA_DIR / "f1_cache"


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(CACHE_DIR))

    session = fastf1.get_session(2023, "Italian Grand Prix", "Race")
    session.load(laps=False, telemetry=False, weather=False, messages=False)
    print(session.results)


if __name__ == "__main__":
    main()
