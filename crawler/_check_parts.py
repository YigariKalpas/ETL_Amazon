import glob, gzip, os
bad = []
for p in sorted(glob.glob(r"data\\staging\\reviews\\part-*.csv.gz")):
    try:
        with gzip.open(p, "rb") as fh:
            while fh.read(1 << 20):
                pass
    except Exception as e:
        bad.append((os.path.basename(p), os.path.getsize(p), str(e)[:60]))
print("parts", len(glob.glob(r"data\\staging\\reviews\\part-*.csv.gz")))
for b in bad:
    print("BAD", b)
