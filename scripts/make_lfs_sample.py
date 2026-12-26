"""Cut the full Statistics Canada extract down to a file small enough to keep in
the repository for tests.

Keeps every Ontario row, plus Canada and one Quebec region so the tests can prove
that the province filter works. Usage:

    python scripts/make_lfs_sample.py <path to 14100462.csv> <output .csv.gz>
"""
import csv
import gzip
import sys

KEEP_OTHER = {"Canada", "Montréal, Quebec"}


def main(source: str, target: str) -> None:
    kept = 0
    with open(source, newline="", encoding="utf-8-sig") as src, gzip.open(target, "wt", newline="", encoding="utf-8") as out:
        reader = csv.reader(src)
        writer = csv.writer(out, quoting=csv.QUOTE_ALL)
        writer.writerow(next(reader))
        for row in reader:
            geo = row[1]
            if geo == "Ontario" or geo.endswith(", Ontario") or geo in KEEP_OTHER:
                writer.writerow(row)
                kept += 1
    print(f"kept {kept} rows -> {target}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
