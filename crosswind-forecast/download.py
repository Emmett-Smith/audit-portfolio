"""Public wind archives for 12 airports and 36 neighbours, one polite request at a time. Resumable."""
import csv, gzip, io, pathlib, sys, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).parent; DATA = ROOT / "data"
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/"
YEARS = range(2021, 2027)
NEAR = {"DEN": "BJC APA FNL", "DFW": "DAL AFW ACT", "EWR": "TEB LGA ABE", "ORD": "MDW RFD DPA",
        "SEA": "BFI OLM PAE", "SLC": "OGD PVU ENV", "OKC": "PWA GAG HBR", "SFO": "OAK HAF SJC",
        "LAS": "HND VGT DRA", "MCI": "MKC STJ TOP", "CLE": "BKL LPR CAK", "MSP": "STP FCM RST"}
UNSEEN = ("LAS", "MCI", "CLE", "MSP")


def get(url):
    for k in range(9):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-urllib research script"}), timeout=180).read()
            if not b.startswith(b"Too many"):
                time.sleep(0.6); return b.decode("utf-8", "replace")
        except OSError as e:
            print("retry", e, file=sys.stderr)
        time.sleep(2 + 2 ** k)
    raise SystemExit("gave up on " + url)


def save(path, text):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".part"); tmp.write_bytes(gzip.compress(text.encode(), 5)); tmp.rename(path)


def slim(text, cols, keep=lambda r: True):
    out = io.StringIO(); w = csv.writer(out); w.writerow(cols)
    w.writerows([r[c] for c in cols] for r in csv.DictReader(io.StringIO(text)) if keep(r))
    return out.getvalue()


def main():
    p = DATA / "runways.csv.gz"
    if not p.exists():
        save(p, get("https://davidmegginson.github.io/ourairports-data/runways.csv"))
    for a, near in NEAR.items():
        for s in [a, *near.split()]:
            p = DATA / f"asos/{s}.csv.gz"
            if not p.exists():
                q = [("station", s), *[("data", v) for v in ("drct", "sknt", "gust", "tmpf", "dwpf", "alti")], ("year1", 2021), ("month1", 1), ("day1", 1),
                     ("year2", 2026), ("month2", 12), ("day2", 1), ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "no"),
                     ("missing", "empty"), ("trace", "empty"), ("direct", "no"), ("report_type", 3)]
                save(p, get(IEM + "asos.py?" + urllib.parse.urlencode(q)))
    for y in YEARS:
        for a in NEAR:
            span = f"&sts={y}-01-01T00:00Z&ets={y + 1 if y < 2026 else y}-{'01' if y < 2026 else '12'}-01T00:00Z"
            p = DATA / f"taf/{a}-{y}.csv.gz"
            if not p.exists():
                save(p, slim(get(f"{IEM}taf.py?station=K{a}{span}&fmt=csv"), ["valid", "fx_valid", "fx_valid_end", "is_tempo", "sknt", "drct", "gust", "ftype"]))
            p = DATA / f"lamp/{a}-{y}.csv.gz"
            if not p.exists():
                from datetime import datetime as T
                lead = lambda r: (T.fromisoformat(r["ftime"]) - T.fromisoformat(r["runtime"])).total_seconds() / 3600
                text = get(f"{IEM}mos.py?station=K{a}&model=LAV{span}&format=csv")
                g = "wgs" if "wgs" in text.split("\n", 1)[0].split(",") else "wsp"
                save(p, slim(text, ["runtime", "ftime", "wdr", "wsp"] + (["wgs"] if g == "wgs" else []), lambda r: lead(r) <= 9))
            print(a, y, flush=True)
    print("done")


if __name__ == "__main__":
    main()
