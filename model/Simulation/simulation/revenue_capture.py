# simulation/revenue_capture.py


class RevenueCaptureModel:
    def __init__(self, state_revenue_share):
        if not 0 <= state_revenue_share <= 1:
            raise ValueError("state_revenue_share must be between 0 and 1.")

        self.state_revenue_share = state_revenue_share

    def compute(self, total_consumer_spending):
        total_consumer_spending = max(0.0, float(total_consumer_spending))

        state_revenue = total_consumer_spending * self.state_revenue_share
        service_provider_revenue = total_consumer_spending - state_revenue

        return {
            "total_consumer_spending": total_consumer_spending,
            "state_revenue": state_revenue,
            "service_provider_revenue": service_provider_revenue
        }