# simulation/public_finance_model.py


class PublicFinanceModel:
    def __init__(
        self,
        financial_strategy=None,
        system_params=None,
        analysis_days=None
    ):
        self.financial_strategy = financial_strategy or {}
        self.system_params = system_params or {}
        self.analysis_days = analysis_days

        self.strategy_name = self.financial_strategy.get(
            "strategy_name",
            "unspecified"
        )

        self.initial_public_capital_cost = float(
            self.financial_strategy.get("initial_public_capital_cost", 0.0)
        )

        # --------------------------------------------------
        # Revenue inputs
        # --------------------------------------------------
        self.fuel_revenue_share_per_gallon = float(
            self.financial_strategy.get("fuel_revenue_share_per_gallon", 0.0)
        )

        self.nonfuel_gross_sales_share = float(
            self.financial_strategy.get("nonfuel_gross_sales_share", 0.0)
        )

        # --------------------------------------------------
        # Admin / oversight cost
        # --------------------------------------------------
        self.oversight_admin_cost_daily = float(
            self.financial_strategy.get("oversight_admin_cost_daily", 0.0)
        )

        self.annual_sponsorship_payment = float(
            self.financial_strategy.get("annual_sponsorship_payment", 0.0)
        )

        self.annual_lease_payment = float(
            self.financial_strategy.get("annual_lease_payment", 0.0)
        )

        self.daily_sponsorship_payment = (
            self.annual_sponsorship_payment / 365.0
        )

        self.daily_lease_payment = (
            self.annual_lease_payment / 365.0
        )

        # --------------------------------------------------
        # Capital recovery inputs
        # --------------------------------------------------
        self.capital_recovery_rate = float(
            self.financial_strategy.get("capital_recovery_rate", 0.05)
        )

        self.capital_recovery_years = self.get_capital_recovery_years()

        self.capital_recovery_factor = self.compute_crf(
            r=self.capital_recovery_rate,
            n=self.capital_recovery_years
        )

        self.annualized_public_capital_cost = (
            self.initial_public_capital_cost
            * self.capital_recovery_factor
        )

        self.daily_public_capital_cost = (
            self.annualized_public_capital_cost / 365.0
        )

    def get_capital_recovery_years(self):
        if "capital_recovery_years" in self.financial_strategy:
            return float(self.financial_strategy["capital_recovery_years"])

        if self.analysis_days is not None and self.analysis_days > 0:
            return float(self.analysis_days) / 365.0

        return float(
            self.financial_strategy.get("default_capital_recovery_years", 20.0)
        )

    def compute_crf(self, r, n):
        r = float(r)
        n = float(n)

        if n <= 0:
            return 0.0

        if abs(r) < 1e-12:
            return 1.0 / n

        numerator = r * ((1.0 + r) ** n)
        denominator = ((1.0 + r) ** n) - 1.0

        if abs(denominator) < 1e-12:
            return 0.0

        return numerator / denominator

    def compute_operations_cost(self, rest_area_context=None):
        """
        Computes daily operations and maintenance cost from current
        rest-area-level quantities.

        Unit costs come from:
            system_params["Operations_Maintenance_Cost"]["components"]

        Quantities come from:
            rest_area_context[quantity_key]
        """
        if rest_area_context is None:
            return {
                "total_operations_maintenance_cost": 0.0,
                "operations_maintenance_cost_by_component": {}
            }

        components = (
            self.system_params
            .get("Operations_Maintenance_Cost", {})
            .get("components", {})
        )

        total_om_cost = 0.0
        cost_by_component = {}

        for component_name, component_info in components.items():
            base_cost_daily = float(
                component_info.get("base_cost_daily", 0.0)
            )

            unit_cost = float(
                component_info.get("unit_cost", 0.0)
            )

            quantity_key = component_info.get("quantity_key")

            if quantity_key is None:
                quantity = 0.0
            else:
                quantity = float(
                    rest_area_context.get(quantity_key, 0.0)
                )

            if quantity <= 0:
                component_cost = 0.0
            else:
                component_cost = (
                    base_cost_daily
                    + unit_cost * quantity
                )

            cost_by_component[component_name] = {
                "base_cost_daily": float(base_cost_daily),
                "unit_cost": float(unit_cost),
                "quantity_key": quantity_key,
                "quantity": float(quantity),
                "cost": float(component_cost)
            }

            total_om_cost += component_cost

        return {
            "total_operations_maintenance_cost": float(total_om_cost),
            "operations_maintenance_cost_by_component": cost_by_component
        }

    def compute(
        self,
        total_consumer_spending,
        total_fuel_consumer_spending=0.0,
        total_nonfuel_consumer_spending=None,
        total_gasoline_gallons=0.0,
        total_diesel_gallons=0.0,
        total_fuel_gallons=None,
        rest_area_context=None
    ):
        total_consumer_spending = float(total_consumer_spending)
        total_fuel_consumer_spending = float(total_fuel_consumer_spending)

        if total_nonfuel_consumer_spending is None:
            total_nonfuel_consumer_spending = (
                total_consumer_spending
                - total_fuel_consumer_spending
            )

        total_nonfuel_consumer_spending = max(
            0.0,
            float(total_nonfuel_consumer_spending)
        )

        total_gasoline_gallons = float(total_gasoline_gallons)
        total_diesel_gallons = float(total_diesel_gallons)

        if total_fuel_gallons is None:
            total_fuel_gallons = (
                total_gasoline_gallons
                + total_diesel_gallons
            )

        total_fuel_gallons = float(total_fuel_gallons)

        # --------------------------------------------------
        # Public revenue
        # --------------------------------------------------
        fuel_public_revenue = (
            total_fuel_gallons
            * self.fuel_revenue_share_per_gallon
        )

        nonfuel_public_revenue = (
            total_nonfuel_consumer_spending
            * self.nonfuel_gross_sales_share
        )

        sponsorship_public_revenue = self.daily_sponsorship_payment
        lease_public_revenue = self.daily_lease_payment 

        total_public_revenue = (
            fuel_public_revenue
            + nonfuel_public_revenue
            + sponsorship_public_revenue
            + lease_public_revenue
        )

        # --------------------------------------------------
        # Public costs
        # --------------------------------------------------
        om_output = self.compute_operations_cost(
            rest_area_context=rest_area_context
        )

        total_operations_maintenance_cost = (
            om_output["total_operations_maintenance_cost"]
        )

        total_public_admin_cost = self.oversight_admin_cost_daily

        total_public_cost = (
            total_operations_maintenance_cost
            + total_public_admin_cost
            + self.daily_public_capital_cost
        )

        net_public_cashflow = (
            total_public_revenue
            - total_public_cost
        )

        return {
            "strategy_name": self.strategy_name,

            # --------------------------------------------------
            # Consumer spending inputs
            # --------------------------------------------------
            "total_consumer_spending": float(total_consumer_spending),
            "total_fuel_consumer_spending": float(
                total_fuel_consumer_spending
            ),
            "total_nonfuel_consumer_spending": float(
                total_nonfuel_consumer_spending
            ),

            # --------------------------------------------------
            # Fuel gallons inputs
            # --------------------------------------------------
            "total_gasoline_gallons": float(total_gasoline_gallons),
            "total_diesel_gallons": float(total_diesel_gallons),
            "total_fuel_gallons": float(total_fuel_gallons),

            # --------------------------------------------------
            # Revenue parameters
            # --------------------------------------------------
            "fuel_revenue_share_per_gallon": float(
                self.fuel_revenue_share_per_gallon
            ),
            "nonfuel_gross_sales_share": float(
                self.nonfuel_gross_sales_share
            ),

            # --------------------------------------------------
            # Public revenue
            # --------------------------------------------------
            "fuel_public_revenue": float(fuel_public_revenue),
            "nonfuel_public_revenue": float(nonfuel_public_revenue),
            "annual_sponsorship_payment": float(self.annual_sponsorship_payment),
            "annual_lease_payment": float(self.annual_lease_payment),
            "sponsorship_public_revenue": float(sponsorship_public_revenue),
            "lease_public_revenue": float(lease_public_revenue),
            "total_public_revenue": float(total_public_revenue),

            # --------------------------------------------------
            # Capital cost parameters
            # --------------------------------------------------
            "initial_public_capital_cost": float(
                self.initial_public_capital_cost
            ),
            "capital_recovery_rate": float(self.capital_recovery_rate),
            "capital_recovery_years": float(self.capital_recovery_years),
            "capital_recovery_factor": float(self.capital_recovery_factor),
            "annualized_public_capital_cost": float(
                self.annualized_public_capital_cost
            ),
            "daily_public_capital_cost": float(
                self.daily_public_capital_cost
            ),

            # --------------------------------------------------
            # Operations, maintenance, and admin costs
            # --------------------------------------------------
            "total_operations_maintenance_cost": float(
                total_operations_maintenance_cost
            ),
            "operations_maintenance_cost_by_component": (
                om_output["operations_maintenance_cost_by_component"]
            ),
            "oversight_admin_cost_daily": float(
                self.oversight_admin_cost_daily
            ),
            "total_public_admin_cost": float(total_public_admin_cost),

            # --------------------------------------------------
            # Total cost and net cashflow
            # --------------------------------------------------
            "total_public_cost": float(total_public_cost),
            "net_public_cashflow": float(net_public_cashflow),

            # --------------------------------------------------
            # Backward-compatible/simple aliases
            # --------------------------------------------------
            "state_revenue": float(total_public_revenue),
            "public_revenue": float(total_public_revenue),
            "public_cost": float(total_public_cost),
            "total_public_om_cost": float(
                total_operations_maintenance_cost
            )
        }