from .stock import Stock
from .flow import Flow


class SDModel:
    def __init__(self, params):
        self.stocks = {}
        self.flows = {}
        self.params = params

    def add_stock(self, name, initial):
        self.stocks[name] = Stock(name, initial)

    def add_flow(self, name, source, destination, func, flow_params=None):
        flow = Flow(name, source, destination, func, flow_params)
        self.flows[flow.name] = flow

    def get_state(self):
        return {k: v.value for k, v in self.stocks.items()}

    def update_stock(self, name, delta):
        if name not in self.stocks:
            raise ValueError(f"Stock not found: {name}")
        self.stocks[name].value += delta

    def has_flow(self, name):
        return name in self.flows

    def step(self, inputs, facility_context=None, dt=1.0):
        if facility_context is None:
            facility_context = {}

        state = self.get_state()

        flow_values = {}
        external_outputs = {}

        for name, flow in self.flows.items():
            value = flow.evaluate(
                state=state,
                inputs=inputs,
                facility_context=facility_context,
                params=self.params
            )

            flow_values[name] = value

            if flow.destination not in self.stocks:
                external_outputs[flow.destination] = (
                    external_outputs.get(flow.destination, 0.0) + value
                )

        for stock_name, stock in self.stocks.items():
            net_change = sum(
                value for name, value in flow_values.items()
                if self.flows[name].destination == stock_name
            )

            stock.value += net_change * dt

        return {
            "stocks": self.get_state(),
            "flow_values": flow_values,
            "external_outputs": external_outputs
        }