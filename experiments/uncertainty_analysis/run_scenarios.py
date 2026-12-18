import csv
import shutil
from contextlib import ExitStack
from functools import partial

import os
import sys
import math
import argparse
import pickle
import subprocess
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from tqdm import tqdm

from .scenario_worker import run_one_scenario, ACTIVITY_PROFILE_COLUMNS


CURRENT_DIR = Path(__file__).resolve().parent
SCENARIO_GRID_PATH = CURRENT_DIR / "scenario_grid.pkl"


def load_scenario_grid():
    with open(SCENARIO_GRID_PATH, "rb") as f:
        return pickle.load(f)


def run_chunk(chunk_id, num_chunks, output_dir, output_activity_profiles=False):
    scenario_grid = load_scenario_grid()
    if output_activity_profiles:
        # Fuel prices do not affect demand. Filter the existing grid without
        # modifying its pickle or changing the default exploratory analysis.
        scenario_grid = [args for args in scenario_grid if args[5][1] == 1.0]

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    n = len(scenario_grid)
    chunk_size = math.ceil(n / num_chunks)

    start = chunk_id * chunk_size
    end = min(start + chunk_size, n)

    scenario_subset = scenario_grid[start:end]

    max_workers = min(os.cpu_count() or 1, 61)

    results = []

    profile_count = 0
    worker = partial(run_one_scenario, output_activity_profiles=output_activity_profiles)
    with ExitStack() as stack:
        profile_writer = None
        if output_activity_profiles:
            profile_path = output_dir / f"activity_load_profiles_chunk_{chunk_id}.csv"
            profile_file = stack.enter_context(profile_path.open("w", newline=""))
            profile_writer = csv.DictWriter(profile_file, fieldnames=ACTIVITY_PROFILE_COLUMNS)
            profile_writer.writeheader()
        executor = stack.enter_context(ProcessPoolExecutor(max_workers=max_workers))
        for result in tqdm(
            executor.map(worker, scenario_subset, chunksize=4),
            total=len(scenario_subset),
            desc=f"Chunk {chunk_id}",
        ):
            if output_activity_profiles:
                rows, profiles = result
                profile_writer.writerows(profiles)
                profile_count += len(profiles)
            else:
                rows = result
            results.extend(rows)

    if output_activity_profiles:
        print(f"Saved {profile_count:,} hourly rows to {profile_path}")

    results_df = pd.DataFrame(results)

    output_path = output_dir / f"results_chunk_{chunk_id}.csv"
    results_df.to_csv(output_path, index=False)

    print(f"Saved {len(results_df):,} rows to {output_path}")


def run_all_chunks(num_chunks=4, output_dir=None, output_activity_profiles=False):
    if output_dir is None:
        output_dir = CURRENT_DIR / ("energy_scenario_results" if output_activity_profiles else "scenario_results")

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    processes = []

    for chunk_id in range(num_chunks):
        cmd = [
            sys.executable,
            "-m",
            "experiments.uncertainty_analysis.run_scenarios",
            "--chunk-id",
            str(chunk_id),
            "--num-chunks",
            str(num_chunks),
            "--output-dir",
            str(output_dir),
        ]

        if output_activity_profiles:
            cmd.append("--output-activity-profiles")

        p = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        processes.append((chunk_id, p))

    failed = False

    for chunk_id, p in processes:
        stdout, stderr = p.communicate()

        print(f"\n========== Chunk {chunk_id} ==========")
        print("Return code:", p.returncode)

        if stdout:
            print("\nSTDOUT:")
            print(stdout)

        if stderr:
            print("\nSTDERR:")
            print(stderr)

        if p.returncode != 0:
            failed = True

    if failed:
        raise RuntimeError("At least one chunk failed. Check the error messages above.")

    dfs = []

    for chunk_id in range(num_chunks):
        file_path = output_dir / f"results_chunk_{chunk_id}.csv"

        if not file_path.exists():
            raise FileNotFoundError(f"Missing output file: {file_path}")

        dfs.append(pd.read_csv(file_path))

    results_df = pd.concat(dfs, ignore_index=True)

    combined_path = output_dir / "results_combined.csv"
    results_df.to_csv(combined_path, index=False)

    if output_activity_profiles:
        profile_combined_path = output_dir / "activity_load_profiles_combined.csv"
        # Concatenate without loading millions of hourly rows into memory.
        with profile_combined_path.open("w", newline="") as destination:
            csv.writer(destination).writerow(ACTIVITY_PROFILE_COLUMNS)
            for chunk_id in range(num_chunks):
                profile_path = output_dir / f"activity_load_profiles_chunk_{chunk_id}.csv"
                with profile_path.open(newline="") as source:
                    header = next(csv.reader(source))
                    if header != ACTIVITY_PROFILE_COLUMNS:
                        raise ValueError(f"Unexpected activity profile columns: {profile_path}")
                    shutil.copyfileobj(source, destination)
        print(f"Combined activity profiles saved to: {profile_combined_path}")

    print("\nDone.")
    print(f"Combined results saved to: {combined_path}")
    print(results_df.shape)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--run-all", action="store_true")
    parser.add_argument(
        "--output-activity-profiles", action="store_true",
        help="Export final-day hourly activity means; use baseline fuel prices only.",
    )
    parser.add_argument("--chunk-id", type=int)
    parser.add_argument("--num-chunks", type=int, default=4)
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
    )

    args = parser.parse_args()
    if args.num_chunks < 1:
        parser.error("--num-chunks must be positive")
    if args.chunk_id is not None and not 0 <= args.chunk_id < args.num_chunks:
        parser.error("--chunk-id must be between 0 and num-chunks - 1")
    if args.output_dir is None:
        args.output_dir = str(CURRENT_DIR / (
            "energy_scenario_results" if args.output_activity_profiles else "scenario_results"
        ))

    if args.run_all:
        run_all_chunks(
            num_chunks=args.num_chunks,
            output_dir=args.output_dir,
            output_activity_profiles=args.output_activity_profiles,
        )
    else:
        if args.chunk_id is None:
            raise ValueError("You must provide --chunk-id unless using --run-all.")

        run_chunk(
            chunk_id=args.chunk_id,
            num_chunks=args.num_chunks,
            output_dir=args.output_dir,
            output_activity_profiles=args.output_activity_profiles,
        )


if __name__ == "__main__":
    main()