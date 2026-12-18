from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "model"))

from Simulation import main as simulation_main


CONFIG_DIR = PROJECT_DIR / "simulation_inputs" / "config"
INPUT_DIR = PROJECT_DIR / "simulation_inputs" / "input"


def configure_model():
    simulation_main.CONFIG_DIR = CONFIG_DIR
    simulation_main.INPUT_DIR = INPUT_DIR
    simulation_main.RUNS_DIR = PROJECT_DIR / "runs"
    return simulation_main


def main():
    configure_model().main()


if __name__ == "__main__":
    main()
