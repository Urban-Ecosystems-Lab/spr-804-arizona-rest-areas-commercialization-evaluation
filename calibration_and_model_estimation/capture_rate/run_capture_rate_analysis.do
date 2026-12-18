* Run from the repository root: do calibration_and_model_estimation/capture_rate/run_capture_rate_analysis.do
clear all
set more off
args workflow output
if "`workflow'" == "" local workflow "calibration_and_model_estimation/capture_rate"
if "`output'" == "" local output "`workflow'/runs"
capture mkdir "`output'"

* Prepare estimation data and append the prediction rows.
use "`workflow'/Processed_Data/capture_rate_estimation.dta", clear

capture drop truck_parking_pressure
gen double truck_parking_pressure = Truck_Share * Mainline_AADT / Truck_Parking_Spaces

capture drop tc_0_5mi
gen byte tc_0_5mi = (Updated_closest_tc_dist_m <= 8046.72)

capture drop tc_5_10mi
gen byte tc_5_10mi = (Updated_closest_tc_dist_m > 8046.72 & Updated_closest_tc_dist_m <= 16093.44)

capture drop tc_under_10mi
gen byte tc_under_10mi = (Updated_closest_tc_dist_m <= 16093.44)

capture drop tc_over_10mi
gen byte tc_over_10mi = (Updated_closest_tc_dist_m > 16093.44)

capture drop tc_under_30mi
gen byte tc_under_30mi = (Updated_closest_tc_dist_m <= 48280.32)

capture drop tc_under_20mi
gen byte tc_under_20mi = (Updated_closest_tc_dist_m <= 32186.88)

capture drop tc_under_40mi
gen byte tc_under_40mi = (Updated_closest_tc_dist_m <= 67373.76)

capture drop tc_over_40mi
gen byte tc_over_40mi = (Updated_closest_tc_dist_m > 67373.76)

capture drop tc_under_40mi_x_dist
gen double tc_under_40mi_x_dist = (tc_under_40mi * Updated_closest_tc_dist_mi)

capture drop major_city_under_125mi
gen byte major_city_under_125mi = (closest_Major_city_dist_mi <= 125)

capture drop major_city_dist_under_125mi
gen byte major_city_dist_under_125mi = (major_city_under_125mi * closest_Major_city_dist_mi)

capture drop tc_dist_under40
capture drop tc_dist_over40
gen tc_dist_under40 = min(Updated_closest_tc_dist_mi, 40)
gen tc_dist_over40  = max(Updated_closest_tc_dist_mi - 40, 0)

capture drop size_x_busy
gen byte size_x_busy = (Size_of_Rest_Area * Busy_Rest_Area_busy_1)

tempfile main newrows
save `main', replace

import delimited "`workflow'/Stata_prediction_data_processed.csv", clear varnames(1) case(preserve)
save `newrows', replace

use `main', clear
append using `newrows', force


capture confirm numeric variable closest_Major_city_dist_mi
if _rc {
    destring closest_Major_city_dist_mi, replace ignore(",") force
}

capture confirm numeric variable pop_density
if _rc {
    destring pop_density, replace ignore(",") force
}
* Major city distance bins
capture drop majcity_0_50mi
gen byte majcity_0_50mi = (closest_Major_city_dist_mi >= 0 & closest_Major_city_dist_mi <= 50)

capture drop majcity_50_100mi
gen byte majcity_50_100mi = (closest_Major_city_dist_mi > 50 & closest_Major_city_dist_mi <= 100)

capture drop majcity_100_150mi
gen byte majcity_100_150mi = (closest_Major_city_dist_mi > 100 & closest_Major_city_dist_mi <= 150)

capture drop majcity_150_200mi
gen byte majcity_150_200mi = (closest_Major_city_dist_mi > 150 & closest_Major_city_dist_mi <= 200)

capture drop majcity_over_200mi
gen byte majcity_over_200mi = (closest_Major_city_dist_mi > 200)


* Major city bins x population density
capture drop popden_majcity_0_50mi
gen double popden_majcity_0_50mi = majcity_0_50mi * pop_density

capture drop popden_majcity_50_100mi
gen double popden_majcity_50_100mi = majcity_50_100mi * pop_density

capture drop popden_majcity_100_150mi
gen double popden_majcity_100_150mi = majcity_100_150mi * pop_density

capture drop popden_majcity_150_200mi
gen double popden_majcity_150_200mi = majcity_150_200mi * pop_density

capture drop popden_majcity_over200mi
gen double popden_majcity_over200mi = majcity_over_200mi * pop_density

capture drop popden_majcitymi
gen double popden_majcitymi = closest_Major_city_dist_mi * pop_density

capture drop log_truck_parking_pressure
gen double log_truck_parking_pressure = ln(1 + truck_parking_pressure)

capture drop log_truck_parking_pressure2
gen double log_truck_parking_pressure2 = ln(Truck_Parking_Spaces_Avail + 1)

capture drop truck_parking_pressure3
gen double truck_parking_pressure3 = 1 / Truck_Parking_Spaces_Avail

capture drop truck_share_over_06
gen double truck_share_over_06 = Truck_Share * (Truck_Share > 0.6)

capture drop truck_share_over_06_bin
gen byte truck_share_over_06_bin = (Truck_Share > 0.6)

capture drop truck_share_under_06
gen double truck_share_under_06 = Truck_Share * (Truck_Share <= 0.6)

capture drop truck_space_avail_x_p_exist
gen double truck_space_avail_x_p_exist = (Truck_Parking_Spaces_Avail) * (Truck_Parking_Spaces > 0)

capture drop truck_space_avail_over_0
gen double truck_space_avail_over_0 = (Truck_Parking_Spaces_Avail) * (Truck_Parking_Spaces_Avail > 0)

capture drop truck_space_avail_under_0
gen double truck_space_avail_under_0 = (Truck_Parking_Spaces_Avail) * (Truck_Parking_Spaces_Avail <= 0)

capture drop truck_space_avail_over_0_2
gen byte truck_space_avail_over_0_2 = (Truck_Parking_Spaces_Avail > 0)

capture drop truck_share_x_parking
gen double truck_share_x_parking = Truck_Share * Truck_Parking_Spaces


save "`output'/rest_area_combined_for_stata.dta", replace

* Fit the specification documented in the perceived parking availability model diagram.
gsem (truck_share_over_06_bin -> Capture_Rate, family(beta) link(probit)) ///
    (tc_0_5mi -> Capture_Rate, family(beta) link(probit)) ///
    (TPAS -> Capture_Rate, family(beta) link(probit)) ///
    (truck_space_avail_over_0 -> Perceived_Parking_Avail) ///
    (Perceived_Parking_Avail -> Capture_Rate, family(beta) link(probit)) ///
    (Car_Parking_Spaces_Avail -> Perceived_Parking_Avail) ///
    (log_closest_Major_city_dist_mi -> Capture_Rate, family(beta) link(probit)), latent(Perceived_Parking_Avail) nocapslatent
estimates save "`output'/capture_rate_model.ster", replace

* Export fitted values for observations with a measured capture rate.
capture drop capture_rate_hat Perceived_Parking_Avail_hat

predict capture_rate_hat, mu marginal
predict Perceived_Parking_Avail_hat, latent(Perceived_Parking_Avail) ebmode


preserve
keep if !missing(Capture_Rate)

keep Capture_Rate capture_rate_hat Perceived_Parking_Avail_hat

export delimited using "`output'/predictions_vs_actual.csv", replace

restore

* Report fit metrics and save the observed-versus-predicted plot.
capture drop ape1 sq_error total_sq_error

* MAPE
gen double ape1 = abs((Capture_Rate - capture_rate_hat) / Capture_Rate) ///
    if Capture_Rate != 0 & !missing(Capture_Rate, capture_rate_hat)

summ ape1
display "MAPE = " r(mean)*100 "%"

* R-squared
summ Capture_Rate if !missing(Capture_Rate, capture_rate_hat)
local ybar = r(mean)

gen double sq_error = (Capture_Rate - capture_rate_hat)^2 ///
    if !missing(Capture_Rate, capture_rate_hat)

gen double total_sq_error = (Capture_Rate - `ybar')^2 ///
    if !missing(Capture_Rate, capture_rate_hat)

summ sq_error
local sse = r(sum)

summ total_sq_error
local sst = r(sum)

display "R2 = " 1 - (`sse' / `sst')

twoway ///
(scatter Capture_Rate capture_rate_hat) ///
(function y=x, range(0 .3)), ///
legend(off) ///
xtitle("Predicted capture rate") ///
ytitle("Observed capture rate") ///
xscale(range(0 .3)) ///
yscale(range(0 .3)) ///
xlabel(0(.05).3, nogrid) ///
ylabel(0(.05).3, nogrid) ///
aspectratio(1)
graph export "`output'/capture_rate_fit.png", replace

* Score the expanded parking grid with the same fitted model.
import delimited "`workflow'/Prediction_data_stata_expanded.csv", clear varnames(1) case(preserve)

gen Capture_Rate = .
gen log_closest_Major_city_dist_mi = .
gen truck_share_over_06_bin = .
gen tc_0_5mi = .
gen TPAS = .

predict Perceived_Parking_Avail_hat, latent(Perceived_Parking_Avail)

drop Capture_Rate log_closest_Major_city_dist_mi truck_share_over_06_bin tc_0_5mi TPAS

export delimited using "`output'/Prediction_data_stata_expanded_with_Parking_Avail.csv", replace
