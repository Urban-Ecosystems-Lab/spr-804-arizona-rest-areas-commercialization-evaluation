# sd/flow_functions.py


def net_public_cashflow_to_budget_flow(
    state,
    inputs,
    facility_context,
    params,
    flow_params
):
    """
    Updates the public budget stock using the net daily public cashflow.

    Expected input from PublicFinanceModel:
        net_public_cashflow = total_public_revenue - total_public_cost

    Positive value increases the budget.
    Negative value decreases the budget.
    """
    return float(inputs.get("net_public_cashflow", 0.0))