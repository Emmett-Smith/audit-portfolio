"""Stream NYC yellow-taxi months, keep only daily counts, delete each file. About 2.6 GB passes through, under 1 MB stays."""
import concurrent.futures as cf, csv, pathlib, sys, tempfile, urllib.request
import numpy as np
import pyarrow.compute as pc, pyarrow.parquet as pq

D = pathlib.Path(__file__).parent / "data"; ZONE = [4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125, 137, 144, 148, 158, 161, 162, 163, 164, 170, 186, 209, 211, 224, 229, 230, 231, 232, 233, 234, 246, 249, 261]   # Manhattan south of 60th St
MONTHS = [f"{y}-{m:02d}" for y in (2022, 2023, 2024, 2025) for m in range(1, 13)][:42]


def month(m):
    out = D / f"m/{m}.csv"
    if out.exists(): return
    with tempfile.NamedTemporaryFile(suffix=".parquet", dir=D) as f:
        with urllib.request.urlopen(f"https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{m}.parquet", timeout=120) as r:
            while b := r.read(1 << 20): f.write(b)
        f.flush(); rows = {}
        for b in pq.ParquetFile(f.name).iter_batches(400_000, columns=["tpep_pickup_datetime", "PULocationID", "DOLocationID", "payment_type"], use_threads=False):
            day = b.column(0).cast("timestamp[us]").to_numpy(zero_copy_only=False).astype("datetime64[D]"); inside = np.isin(b.column(1).to_numpy(zero_copy_only=False), ZONE) | np.isin(b.column(2).to_numpy(zero_copy_only=False), ZONE); app = pc.fill_null(b.column(3), 0).to_numpy(zero_copy_only=False) == 0
            ok = day.astype("datetime64[M]") == np.datetime64(m)
            for i, a in ((0, 0), (0, 1), (1, 0), (1, 1)):
                u, n = np.unique(day[ok & (inside == i) & (app == a)], return_counts=True)
                for d, c in zip(u, n): rows[str(d), i, a] = rows.get((str(d), i, a), 0) + int(c)
    out.parent.mkdir(exist_ok=True); t = out.with_suffix(".tmp")
    with open(t, "w") as g: w = csv.writer(g); w.writerow(["day", "in_zone", "app_booked", "trips"]); w.writerows([*k, v] for k, v in sorted(rows.items()))
    t.rename(out); print(m, sum(rows.values()), flush=True)


if __name__ == "__main__":
    (D / "m").mkdir(parents=True, exist_ok=True)
    (D / "weather.csv").write_bytes(urllib.request.urlopen("https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations=USW00094728&startDate=2022-01-01&endDate=2025-06-30&dataTypes=TMAX,TMIN,PRCP,SNOW&format=csv&units=metric", timeout=60).read())
    with cf.ThreadPoolExecutor(2) as p: list(p.map(month, MONTHS))
    print("done", flush=True)
