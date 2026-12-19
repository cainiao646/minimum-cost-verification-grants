"""Rebuild figure coordinates and warm timing summaries from recorded trials."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1] / "data"


def logs(name):
    return json.loads((ROOT / "timing" / name).read_text(encoding="utf-8"))


def save(output, name, header, rows):
    with (output / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)
    observed = (output / name).read_text(encoding="utf-8")
    reference = (ROOT / "timing" / name).read_text(encoding="utf-8")
    assert observed == reference, name


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    public = defaultdict(dict)
    for r in logs("cold_public.json"):
        assert r["method"] not in public[r["id"]]
        assert r["status"] == "ok"
        public[r["id"]][r["method"]] = r
    assert len(public) == 87
    assert all(len(group) == 3 and len({r["minimum"] for r in group.values()}) == 1
               for group in public.values())
    cold = [round(1000 * median(group[method]["process_seconds"] for group in public.values()), 1)
            for method in ("structural", "z3_general", "z3_lazy")]
    assert cold == [130.6, 206.3, 231.5]
    print("Archived median milliseconds (batch, explicit, lazy):", cold)
    ratios = [(i+1, *(group[method]["process_seconds"] / group["structural"]["process_seconds"]
                      for method in ("z3_general", "z3_lazy")))
              for i, group in enumerate(public.values())]
    assert [round(median(row[j] for row in ratios), 2) for j in (1, 2)] == [1.60, 1.75]
    save(output, "figure_7a_ratios.csv", ("task", "explicit_over_batch", "lazy_over_batch"), ratios)

    stress = defaultdict(Counter)
    seen = set()
    for r in logs("cold_stress.json"):
        key = (r["id"], r["method"], r["repeat"])
        assert key not in seen
        seen.add(key)
        stress[int(r["id"].split("/")[1]), r["method"]][r["status"]] += 1
    assert len(seen) == 108 and len(stress) == 18
    assert all(sum(group.values()) == 6 for group in stress.values())
    save(output, "figure_7b_completions.csv", ("size", "method", "completed", "trials"),
         [(size, method, group["ok"], sum(group.values()))
          for (size, method), group in sorted(stress.items())])

    seven = logs("warm.json")
    first, repeat = logs("order1.json"), logs("order2.json")
    assert len(seven) == len(first) == len(repeat) == 201

    def medians(row, methods, samples):
        return [median(samples(row, method)) for method in methods]

    def rounds(subset):
        return [medians(row, ("endpoint", "batch"),
                        lambda r, m: r["samples"][m]) for row in subset]

    def blocks(subset):
        return [medians(row, ("endpoint", "batch", "grouped"),
                        lambda r, m: r["times_ms"][m]) for row in subset]

    def at_family(rows, family):
        return [r for r in rows if r["family"] == family]

    headline = []
    for family in ("public-hard", "kisti-soft", "layout-16", "layout-32", "layout-64", "layout-128"):
        seven_m = rounds(at_family(seven, family))
        six_m = blocks(at_family(first, family))
        headline.append((family, len(seven_m), median(e for e, b in seven_m),
                         median(b for e, b in seven_m), median(b / e for e, b in seven_m),
                         median(b / e for e, b, g in six_m), median(g / e for e, b, g in six_m)))
    save(output, "table_s6a.csv", ("workload", "n", "E_ms", "B_ms", "B/E_seven",
                                    "B/E_six", "G/E_six"), headline)

    with (ROOT / "kisti_costs.csv").open(encoding="utf-8-sig", newline="") as stream:
        cheaper = {f'{row["task"]}/d{row["d"]}' for row in csv.DictReader(stream)
                   if int(row["D1"]) < int(row["C1"])}
    groups = [
        ("Public", lambda r: r["family"] == "public-hard"),
        ("KISTI, h<=1", lambda r: r["family"] == "kisti-soft" and r["margin"] <= 1),
        ("KISTI, certification cheaper", lambda r: r.get("kisti_condition") in cheaper),
        ("KISTI, h>=2", lambda r: r["family"] == "kisti-soft" and r["margin"] >= 2),
        ("128 classes", lambda r: r["family"] == "layout-128"),
        ("128 classes, h<=1", lambda r: r["family"] == "layout-128" and r["margin"] <= 1),
        ("128 classes, h>=2", lambda r: r["family"] == "layout-128" and r["margin"] >= 2),
    ]
    details = []
    for title, select in groups:
        values = []
        for dataset in (first, repeat):
            selected = [row for row in dataset if select(row)]
            values.append(dict(zip((row["case"] for row in selected),
                                   (g / e for e, b, g in blocks(selected)), strict=True)))
        left, right = values
        assert left.keys() == right.keys()
        details.append((title, len(left), median(left.values()), median(right.values()),
                        sum(left[k] > 1 and right[k] > 1 for k in left)))
    assert [row[-1] for row in details] == [1, 6, 0, 44, 3, 1, 2]
    save(output, "table_s6b.csv", ("workload", "n", "G/E_first", "G/E_repeat", "E_faster_twice"), details)
    print("Rebuilt both Figure 7 panels and both parts of Table S6 from recorded trials.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results/timing"))
    main(parser.parse_args().output)
