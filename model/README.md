# Rest area simulation

Python source for demand estimation, activity-based simulation, system dynamics, and public finance. This repository is the home for future simulation research.

Install the runtime dependencies with `python -m pip install -r requirements.txt`. From this checkout, import `Simulation.main` and supply run configuration, model parameters, site data, scenario definitions, and the parking lookup to `run_single_simulation`. The companion SPR-804 repository supplies the Arizona inputs and a run entry point.

The `spr804-snapshot` tag identifies the source copied from the local SPR-804 working folder at the time of the split. Its correspondence to every published result still needs verification.
