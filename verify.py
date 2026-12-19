"""Run offline checks from any working directory, using the active interpreter."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parent
QUICK = ("example", "checks.verify_single_grant", "checks.summarize_timings")
FULL = QUICK + ("checks.reproduce", "checks.verify_abt", "checks.check_criterion",
                "checks.check_count_lemma", "checks.verify_lemma_s2", "checks.table_iv")


def verify_inputs():
    data = ROOT / "data"
    manifest = (data / "SHA256SUMS").read_text(encoding="ascii")
    for line in manifest.splitlines():
        expected, name = line.split("  ", 1)
        actual = hashlib.sha256((data / name).read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"Input checksum mismatch: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true",
                        help="Check Fig. 2, the residual planner, masks and timing summaries.")
    args = parser.parse_args()
    if sys.version_info < (3, 10) or not __debug__:
        raise SystemExit("Use Python 3.10 or later, with assertions enabled.")
    verify_inputs()
    modules = QUICK if args.quick else FULL
    start = monotonic()
    for index, name in enumerate(modules, 1):
        print(f"\n[{index}/{len(modules)}] {name}", flush=True)
        subprocess.run([sys.executable, "-B", "-m", name], cwd=ROOT, check=True)
    print(f"\nAll {len(modules)} checks passed in {monotonic() - start:.1f} s.")


if __name__ == "__main__":
    main()
