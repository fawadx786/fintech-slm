select
    cast(event_id as integer) as event_id,
    trim(tenant_id) as tenant_id,
    trim(customer_id) as customer_id,
    trim(agent_id) as agent_id,
    cast(event_ts as timestamp) as event_ts,
    cast(event_ts as date) as event_date,
    lower(trim(event_type)) as event_type,
    cast(units as double) as units,
    lower(trim(plan)) as plan
from {{ source('billing', 'raw_usage_events') }}
where event_id is not null
  and tenant_id is not null
  and customer_id is not null
  and agent_id is not null
  and event_ts is not null
  and units is not null
