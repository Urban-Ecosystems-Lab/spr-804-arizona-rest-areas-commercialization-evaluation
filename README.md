# SPR 804 Arizona Rest Areas Commercialization Evaluation

This repository contains the Arizona case study workflows for Arizona Department of Transportation (ADOT) research project SPR 804, *Potential Revenue Generation Through the Commercialization of Arizona Rest Areas*. The study evaluated how Arizona rest areas could be commercialized if federal restrictions on commercial activity along Interstate rights-of-way were removed ([23 U.S.C. § 111](https://uscode.house.gov/us/usc/t23/s111/)). It estimated a range of outcomes for demand, parking utilization, consumer spending, and revenue, and conducted a 25-year revenue and profit analysis for representative rest areas.

The study used a multifaceted approach combining national benchmarking, an Arizona rest area inventory, development of an integrated modeling framework, model estimation and calibration, and experiments on uncertainty and long-term financial performance. The framework integrates demand estimation with agent- and activity-based simulation to represent how passenger and truck travelers decide to stop, find parking, conduct activities, and spend during a visit. This repository includes the study's fixed simulation snapshot in `model/`. The companion [Rest Area Commercialization Evaluation](https://github.com/Urban-Ecosystems-Lab/rest-area-commercialization-evaluation) repository describes the reusable framework and its behavioral processes in more detail. The exact bundled source revision is [`2e65646`](https://github.com/Urban-Ecosystems-Lab/rest-area-commercialization-evaluation/tree/2e65646bf279783f8ea6cbd705500e288e4b515e), recorded in [`model/SNAPSHOT_COMMIT`](model/SNAPSHOT_COMMIT). The [snapshot overview](https://github.com/Urban-Ecosystems-Lab/rest-area-commercialization-evaluation/tree/spr804-snapshot) describes that version.

## Study approach

National benchmarking identified practices and site characteristics relevant to rest area commercialization. Those findings helped guide the Arizona inventory and the selection of characteristics used to compare and cluster sites. The inventory, traffic counts, and parking observations then informed demand estimation and behavioral calibration. The resulting model supported two linked analyses. The exploratory analysis examined how demand, parking utilization, and spending varied across uncertain conditions. The financial analysis combined simulated activity and spending with commercialization strategies, building typologies, and capital and operating cost assumptions to evaluate long-term outcomes.

<p align="center">
  <img src="docs/figures/study-workflow.png" alt="Study workflow linking national benchmarking, site inventory, integrated modeling, uncertainty analysis, and long-term financial evaluation">
</p>
<p align="center"><em>Figure 1. The study's multifaceted approach and the relationships among its empirical, modeling, and financial components.</em></p>

## National benchmarking

The national review examined how states and turnpike authorities manage rest areas and service plazas, the regulatory conditions under which they operate, and the activities they use to generate revenue. The research team compiled and processed public records, including financial reports from toll road and turnpike authorities. The [national benchmarking folder](national_benchmarking/) includes the compiled finance workbook, figure-generation notebook, and figures comparing concession revenue, total operating revenue, and changes over time. Technical Memorandum 1 describes the broader review of regulations and state practices.

## Data preparation

- **[Site inventory](data_preparation/site_inventory/)** combines quantitative characteristics such as traffic, parking supply, services, and surrounding land and population characteristics with qualitative measures drawn from manually reviewed Google Maps user reviews. Review observations were coded by theme as negative, neutral, or positive. The notebooks derive geographic measures from the bundled GIS layers and combine those measures with the site and review data.
- **[Site clustering](data_preparation/site_clustering/)** uses principal component analysis to reduce redundancy among correlated site characteristics. Comparisons among sites informed the selection of Bouse Wash, Hassayampa, Painted Cliffs, and Sacaton for the subsequent analyses. The archived notebook applies K-means to the principal components and reproduces the site assignments used downstream. The final report describes hierarchical clustering as part of the broader site selection analysis.
- **[Traffic and site fusion](data_preparation/traffic_and_site_fusion/)** joins processed ramp and mainline traffic counts with facility characteristics, geographic coordinates, and cluster assignments. The repository starts from processed traffic data. Raw database extracts are outside the publication snapshot.

Technical Memorandum 2 describes the inventory, review coding, and site selection in more detail.

## Calibration and model estimation

### Capture-rate estimation

The capture rate represents the share of mainline traffic that stops at a rest area. The study estimated the capture-rate model in Stata using the Arizona site, traffic, and parking data assembled for the inventory. The generalized structural equation model represents perceived parking availability as a latent measure informed by passenger and truck parking availability. It relates perceived availability and other site and corridor conditions to stopping behavior.

<p align="center">
  <img src="docs/figures/capture-rate-model.svg" width="620" alt="Stata capture-rate model showing the estimated coefficients and the perceived parking availability latent variable">
</p>
<p align="center"><em>Figure 2. Capture-rate model structure and estimated coefficients.</em></p>

The [capture-rate workflow](calibration_and_model_estimation/capture_rate/) contains the input preparation notebook, estimation dataset, Stata do-file, graphical model specification, and validation table. The notebook prepares the data for estimation and constructs a parking availability grid for scoring.

### Traveler behavior and calibration

The simulation generates passenger vehicles and trucks, samples their arrival times and traveler characteristics, and assigns activities, durations, and spending. When travelers arrive, parking availability determines which planned activities can be completed. Previously unmet demand can influence later stopping and arrival decisions. The companion [Rest Area Commercialization Evaluation](https://github.com/Urban-Ecosystems-Lab/rest-area-commercialization-evaluation) repository provides more detail on the simulation architecture and its feedback mechanisms.

<p align="center">
  <img src="docs/figures/integrated-model-framework.png" alt="Integrated demand estimation and agent- and activity-based simulation framework, including parking feedback and public finance">
</p>
<p align="center"><em>Figure 3. System-level overview of the integrated demand estimation and agent- and activity-based modeling framework.</em></p>

The project calibrated behavioral parameters against observed operations. The main targets included truck parking utilization by time of day at the eastbound and westbound Bouse Wash facilities and normalized entry-ramp volume profiles at Bouse Wash and Sacaton. The team adjusted truck activity and arrival assumptions and matched the combined passenger and truck entry patterns to the observed ramp profiles. Comparisons used simulation results after traveler responses had stabilized. The [activity calibration workflow](calibration_and_model_estimation/activity_calibration/) contains the processed observations, reference profiles, and notebooks for preparing targets and comparing simulation results. Technical Memorandum 3 explains the calibration procedure and targets.

### Arizona simulation inputs

[Simulation inputs](simulation_inputs/) contains the fitted activity and traveler sampling parameters, the parking availability lookup, system settings, facility characteristics, commercialization scenarios, and the run plan. Site inputs describe traffic and vehicle mix, baseline stopping rates, parking capacity, services, and arrival profiles. The run plan selects the facilities, scenario schedule, simulation duration, and output detail.

## Scenario experiments

### Uncertainty analysis

The final report describes an exploratory analysis of **more than 800,000 scenarios** covering uncertainty in rest area demand, parking utilization, and consumer spending. The study varied available amenities, parking capacity, nearby competition, fuel prices, and capture-rate assumptions to examine how results could change across conditions. Under full commercialization, the report shows higher median daily spending at Sacaton and Bouse Wash than at Painted Cliffs and Hassayampa. The range of results also differed substantially by site and parking capacity.

<p align="center">
  <img src="docs/figures/daily-consumer-spending.png" alt="Boxplots comparing daily consumer spending at four Arizona rest areas under three parking capacities">
</p>
<p align="center"><em>Figure 4. Average daily total consumer spending under full commercialization, by site and parking capacity.</em></p>

The [uncertainty workflow](experiments/uncertainty_analysis/) includes scenario generation, chunked execution, and results analysis. The default notebook uses a bundled sample of 15,417 records from the archived results. Its statistics describe that sample. The current grid generator creates 580,608 cases, and its relationship to the larger set reported in the study has yet to be reconciled. Use the archived full results for full-study statistics.

### Long-term financial analysis

The study evaluated commercial alternatives over **25 years**, combining modeled demand and spending with estimates of development, operations, and maintenance costs and assumptions about public revenue. The alternatives included Automated Micro Markets, State Route Public-Private Partnerships, and the Off-Right-of-Way Rest Area Oasis. The analysis tested how fuel service, nearby competition, and revenue-sharing arrangements could affect cost recovery and net present value.

<p align="center">
  <img src="docs/figures/25-year-net-present-value.png" alt="Boxplots of 25-year net present values for Arizona commercialization alternatives with and without competition">
</p>
<p align="center"><em>Figure 5. Twenty-five-year net present value of selected commercialization scenarios with and without competition. The dashed line marks zero net present value.</em></p>

The [long-term financial workflow](experiments/long_term_financial_analysis/) includes the revenue scenario runner, the processed annual cash-flow table, and the analysis notebook. The included table supports the default analysis. Regenerating it from simulation histories is an optional workflow documented in the reproduction guide.

## Repository structure

```text
├── national_benchmarking/
├── data_preparation/
│   ├── site_inventory/
│   ├── site_clustering/
│   └── traffic_and_site_fusion/
├── calibration_and_model_estimation/
│   ├── capture_rate/
│   └── activity_calibration/
├── simulation_inputs/
│   ├── config/
│   └── input/
├── experiments/
│   ├── uncertainty_analysis/
│   └── long_term_financial_analysis/
├── model/                  # Fixed study snapshot of the simulation framework
├── docs/
│   ├── figures/
│   └── reproduction.md
├── requirements-notebooks.txt
└── run_project.py
```

## Run the notebooks

Install the notebook dependencies from the repository root:

```sh
python -m pip install -r requirements-notebooks.txt
```

Open a notebook, select the Python environment where the dependencies were installed, and choose **Run All**. The default notebooks use the bundled data. Stata is required to refit the capture-rate model. The [reproduction guide](docs/reproduction.md) describes the workflow order, optional full-result inputs, and verification limits.

Run the standard Arizona simulation from the repository root with `python run_project.py`. The included study plan takes longer than a short demonstration. The [reproduction guide](docs/reproduction.md#github-publication) also explains how to publish the processed-data snapshot without the private development history.

## Contact

For questions or feedback regarding the study and simulation framework, contact [shamshiripour@arizona.edu](mailto:shamshiripour@arizona.edu), [danialchekani@arizona.edu](mailto:danialchekani@arizona.edu), or [pooria@arizona.edu](mailto:pooria@arizona.edu).

## Acknowledgements

This repository and its study workflows were developed for ADOT research project SPR 804, *Potential Revenue Generation Through the Commercialization of Arizona Rest Areas*, and funded by ADOT.
