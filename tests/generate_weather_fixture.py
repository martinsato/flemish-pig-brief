"""TEST ONLY: use synthetic weather for automated browser tests; never deploy."""
from datetime import datetime, timezone
from pathlib import Path
from test_weather import fixture
from weather import refresh

if __name__ == "__main__":
    now=datetime.now(timezone.utc)
    def synthetic(key,coords):
        p=fixture(key,coords,now)
        # Unique values ensure the location selector actually changes the output.
        p["daily"]["temperature_2m_max"]=[{"roeselare":8,"ghent":12,"turnhout":10}[key]]*14
        return p
    if Path("data/clean/weather_forecast.csv").exists():
        raise RuntimeError("Refusing to replace existing weather data with a fixture")
    refresh(Path("data/clean/weather_forecast.csv"),synthetic,now)
    print("SYNTHETIC test weather created; not for publication")
