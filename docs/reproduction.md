# Reproduction guide

## Set up the pinned simulation

The fixed source snapshot is included in `model/`. The upstream revision is recorded in `model/SNAPSHOT_COMMIT`. A ZIP download includes the model and does not require the companion checkout.

## Workflow order

1. National benchmarking can be run independently using its workbook and plotting notebook. The plotting notebook also generates the two-panel concession and operating revenue chart.
2. Site inventory and clustering prepare site characteristics, review summaries, and cluster assignments. Data fusion combines site inputs with traffic records. The full source GIS layers and large spatial intermediates remain outside the repository.
3. Capture-rate estimation and calibration use processed traffic, site, and parking data. This repository includes the Stata input preparation notebook and estimation tables. The consolidated Stata workflow is `calibration_and_model_estimation/capture_rate/run_capture_rate_analysis.do`.
4. The Arizona model runner loads the staged settings under `simulation_inputs/` and writes into `runs/`.
5. The uncertainty runner can be launched as `python -m experiments.uncertainty_analysis.run_scenarios` from the root after generating the grid with `python -m experiments.uncertainty_analysis.create_scenario_grid`. See the runner's `--help` for chunking options. The analysis notebook uses the bundled sample by default. With an archive specified, it reads the combined results or assembles available chunk CSVs.
6. The financial analysis folder contains the revenue scenario runner, annual analysis notebook, and the processed annual table used by the plots. The complete histories and uncertainty outputs remain in the study archive. Running the full grid can generate large outputs.

## Current limits

Historical notebooks may still refer to original relative folders, machine-specific paths, or data and software outside this checkout, such as Stata. Open them with their workflow context and check their paths before execution. The pinned model and runner can be checked independently of those notebooks. This archive has not been verified end to end against the published report.

## File cleanup status

The site inventory owns the common site workbook and geometry. Site clustering owns the cluster assignments. The data fusion notebook reads those files from their respective folders. The calibration count data and archived ground-truth file live in `calibration_and_model_estimation/activity_calibration/data/`. The calibration builder writes a separate ignored output for comparison. `simulation_inputs/` contains only the files read by the standard simulation runner, including the fitted activity parameters and parking lookup. The calibration builder reads the included compressed AZ511 parking history unless `SPR804_PARKING_HISTORY` points to another file.

The Stata input preparation notebook recreates the retained estimation dataset, processed prediction rows, and 40,401-row parking grid. These three outputs were checked against their archived counterparts. The combined validation CSV retains both interval calculations alongside the original observed and fitted rates. The inventory builder computes its review means directly from the source review workbook.

### National benchmarking and site inventory

`national_benchmarking/Generate_Plots.ipynb` takes one workbook and produces the stacked bar chart, paired boxplot, and two trend figures. The cleaned notebook produced identical pixels to the previous notebook for all three generated figures.

`data_preparation/site_inventory/Build_Site_Inventory.ipynb` is the short path to rebuilding the study inventory. In that folder, run it with the original inventory workbook, selected geographic features workbook, and `Rest_Area_Reviews.xlsx`. The result was checked against the archived inventory. The archived workbook remains available for downstream workflows that start with the finished input.

`data_preparation/site_inventory/Build_Site_Geographic_Features.ipynb` is the upstream GIS path. It uses the bundled GIS inputs and exports the selected features workbook directly. The bundle retains the required nearest-feature layers and the 139 full ACS polygons intersecting the 18 ten-mile site buffers. No polygon is clipped, so area-weighted calculations are preserved. The GIS build was executed using the original input layers and checked against the archived 18-site feature table.

### Stata capture-rate workflow

From the repository root in Stata, run `do calibration_and_model_estimation/capture_rate/run_capture_rate_analysis.do`. Optional arguments specify the input workflow folder and an existing output location. By default, outputs go to `calibration_and_model_estimation/capture_rate/runs/`. The script prepares the estimation data, fits the beta-probit generalized structural equation model, exports observed and fitted capture rates, reports fit metrics and saves a comparison plot, and scores the parking grid. The standalone noise correlation diagnostic is outside this workflow.

The estimation command is transcribed from `model_builder/perceived_parking_availability_capture_rate.stsem`, which remains available as a graphical model reference. `SEM_3.stsem` is an earlier specification using `ServiceQ`, whereas the prediction scripts use the perceived parking availability latent variable from `SEM_4`. The cleaned script has not been verified with a licensed Stata session.

### Review inputs and site clustering

The inventory builder reads the coded review sheets in `data_preparation/site_inventory/Rest_Areas/Rest_Area_Reviews.xlsx` and calculates the selected review means in memory. Neither version of the intermediate review means workbook is needed.

Run `data_preparation/site_clustering/Build_Site_Clusters.ipynb` from its own folder with pandas, NumPy, openpyxl, and scikit-learn installed. It reads the finished inventory and rebuilds `pca_clusters.csv`, which is also kept as a ready-to-use input for data fusion. The cleaned inventory and cluster builds were checked against the 18 archived site records, including the PCA scores and cluster labels. Exploratory review and clustering cells are available in Git history.

## External experiment inputs

- For full-study uncertainty statistics, set `SPR804_SCENARIO_RESULTS` to the directory holding the archived results. The bundled sample contains 15,417 successful records from the study archive, including the baseline cases and a seeded sample of scenario IDs. Sample and full-study statistics can differ. The financial analysis can start from the included annual table. Regenerating that table starts from the revenue histories under `experiments/long_term_financial_analysis/runs/`.
- Traffic and site fusion starts from the joined and processed traffic counts in `data_preparation/traffic_and_site_fusion/data/processed_traffic_counts.csv`. It joins those counts to the processed site features and cluster assignments. The calibration workflow starts from `processed_ramp_counts.csv` and the bundled parking history. Neither workflow connects to a database.

## Run the notebooks

From the repository root, install the notebook dependencies with `python -m pip install -r requirements-notebooks.txt`. Select that Python environment as the notebook kernel and run each notebook from the directory containing it. The default workflows require no external paths or environment variables.

| Notebook workflow | Inputs and default behavior |
|---|---|
| Benchmarking, site inventory, site clustering, Stata input preparation | Use the tracked workbooks and study inputs. |
| Geographic feature build | Uses `gis_inputs/` and the archived site points. To use the full original layers, set `SPR804_GIS_LAYERS` to the directory containing the full GIS layers. |
| Traffic and site fusion | Uses the included processed traffic counts and the site and cluster data. |
| Calibration ground truths | Uses the bundled compressed parking history and ramp counts. The rebuilt ground truths go to an ignored run folder. |
| Traveler activity calibration | Uses the checked-in calibration observations and the pinned simulation. Set `SPR804_CALIBRATION_REPLICATES=1` for a faster notebook check. The default uses the archived replicate count. |
| Uncertainty analysis | Uses the bundled scenario sample. To calculate full-study statistics, set `SPR804_SCENARIO_RESULTS` to the directory containing the complete scenario result tables. |
| Annual cash-flow analysis | Uses the checked-in annual table by default. To rebuild it from saved simulation histories, set `SPR804_REBUILD_ANNUAL_CASH_FLOWS=1` and point `SPR804_REVENUE_RUNS` to their directory. |

## GitHub publication

The local development history contains earlier raw data extracts. The `github-release` branch starts from a single clean commit containing the processed-data checkout. Publish the clean snapshot as the GitHub repository’s `main` branch. Keep the private development history separate. The companion framework can publish its `spr804-snapshot` tag to make the upstream revision referenced in `model/SNAPSHOT_COMMIT` directly browsable on GitHub.
