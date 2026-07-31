"""
Pull last 3 months of daily weather for Southwest Harbor, ME from Open-Meteo's
ERA5 archive (no key needed) and land it in the harbor.swh_weather Iceberg table.

ERA5 reanalysis lags real time by ~5-7 days, so the range ends 7 days ago.
"""
import requests
import pyarrow as pa
from datetime import date, timedelta
from pyiceberg.catalog.sql import SqlCatalog

LAT, LON = 44.2705, -68.3178  # Southwest Harbor, ME

end_date = date.today() - timedelta(days=7)
start_date = end_date - timedelta(days=90)

resp = requests.get(
    "https://archive-api.open-meteo.com/v1/archive",
    params={
        "latitude": LAT,
        "longitude": LON,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily": ",".join([
            "temperature_2m_max",
            "temperature_2m_min",
            "temperature_2m_mean",
            "precipitation_sum",
            "wind_speed_10m_max",
            "wind_gusts_10m_max",
        ]),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "kn",
        "precipitation_unit": "inch",
        "timezone": "America/New_York",
    },
    timeout=30,
)
resp.raise_for_status()
daily = resp.json()["daily"]

tbl_arrow = pa.table({
    "obs_date": pa.array([date.fromisoformat(d) for d in daily["time"]], pa.date32()),
    "tmax_f": pa.array(daily["temperature_2m_max"], pa.float64()),
    "tmin_f": pa.array(daily["temperature_2m_min"], pa.float64()),
    "tmean_f": pa.array(daily["temperature_2m_mean"], pa.float64()),
    "precip_in": pa.array(daily["precipitation_sum"], pa.float64()),
    "wind_max_kn": pa.array(daily["wind_speed_10m_max"], pa.float64()),
    "gust_max_kn": pa.array(daily["wind_gusts_10m_max"], pa.float64()),
})

# Local SqlCatalog + file warehouse, same as the lakehouse notebook.
# Swap warehouse for "s3://warehouse" + S3 properties if writing through MinIO.
catalog = SqlCatalog(
    "local",
    uri="sqlite:////home/claude/lakehouse/catalog.db",
    warehouse="file:///home/claude/lakehouse/warehouse",
)

table = catalog.create_table_if_not_exists("harbor.swh_weather", schema=tbl_arrow.schema)
table.append(tbl_arrow)

print(f"Loaded {tbl_arrow.num_rows} rows: {start_date} -> {end_date}")
print(f"Snapshots: {len(list(table.snapshots()))}")
print(table.scan().to_arrow().to_pandas().tail())
