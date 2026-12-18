class Flow:
    def __init__(self, name, source, destination, func, flow_params=None):
        self.name = name
        self.source = source
        self.destination = destination
        self.func = func
        self.flow_params = flow_params or {}

    def evaluate(self, state, inputs, facility_context, params):
        return self.func(
            state,
            inputs,
            facility_context,
            params,
            self.flow_params
        )