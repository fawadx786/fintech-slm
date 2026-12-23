# Metric verification

Each governed metric is queried through MetricFlow and compared with hand-written SQL against the priced fact table.

## billable_units
- time_range: {'start': '2026-11-01', 'end': '2026-11-30', 'relative': 'last_month'}
- filters: {}
- group_by: []
- tool rows: [{'value': 4048117.0}]
- sql rows: [{'value': 4048117.0}]
- match: True

## billable_amount
- time_range: {'start': '2026-07-01', 'end': '2026-09-30', 'relative': 'last_quarter'}
- filters: {'customer': 'Acme'}
- group_by: ['month']
- tool rows: [{'month': '2026-09-01', 'value': 29.17559999999998}, {'month': '2026-07-01', 'value': 30.788881999999987}, {'month': '2026-08-01', 'value': 32.45887399999999}]
- sql rows: [{'month': '2026-07-01', 'value': 30.788881999999987}, {'month': '2026-08-01', 'value': 32.45887399999999}, {'month': '2026-09-01', 'value': 29.17559999999998}]
- match: True

## active_agents
- time_range: {'start': '2026-11-01', 'end': '2026-11-30', 'relative': 'last_month'}
- filters: {}
- group_by: []
- tool rows: [{'value': 92.0}]
- sql rows: [{'value': 92.0}]
- match: True

## avg_amount_per_agent
- time_range: {'start': '2026-11-01', 'end': '2026-11-30', 'relative': 'last_month'}
- filters: {}
- group_by: []
- tool rows: [{'value': 2.831488489130458}]
- sql rows: [{'value': 2.831488489130458}]
- match: True

## usage_growth_mom
- time_range: {'start': '2026-01-01', 'end': '2026-12-31', 'relative': 'last_12_months'}
- filters: {}
- group_by: ['month']
- tool rows: [{'month': '2026-05-01', 'value': -0.005254163146008528}, {'month': '2026-07-01', 'value': -0.7889013641171215}, {'month': '2026-04-01', 'value': 0.10040208743748515}, {'month': '2026-02-01', 'value': -0.14242017163595183}, {'month': '2026-03-01', 'value': -0.004115971932700665}, {'month': '2026-09-01', 'value': 0.005985009202340892}, {'month': '2026-08-01', 'value': -0.017473144598177396}, {'month': '2026-12-01', 'value': 0.014236248606450851}, {'month': '2026-10-01', 'value': 0.016962419837844436}, {'month': '2026-01-01', 'value': None}, {'month': '2026-06-01', 'value': 4.018197988199894}, {'month': '2026-11-01', 'value': -0.01426978568536099}]
- sql rows: [{'month': '2026-01-01', 'value': None}, {'month': '2026-02-01', 'value': -0.14242017163595183}, {'month': '2026-03-01', 'value': -0.004115971932700665}, {'month': '2026-04-01', 'value': 0.10040208743748515}, {'month': '2026-05-01', 'value': -0.005254163146008528}, {'month': '2026-06-01', 'value': 4.018197988199894}, {'month': '2026-07-01', 'value': -0.7889013641171215}, {'month': '2026-08-01', 'value': -0.017473144598177396}, {'month': '2026-09-01', 'value': 0.005985009202340892}, {'month': '2026-10-01', 'value': 0.016962419837844436}, {'month': '2026-11-01', 'value': -0.01426978568536099}, {'month': '2026-12-01', 'value': 0.014236248606450851}]
- match: True

All metrics matched.
