select
    lower(trim(plan)) as plan,
    lower(trim(event_type)) as event_type,
    cast(unit_price as double) as unit_price,
    cast(effective_from as timestamp) as effective_from
from {{ source('billing', 'rate_card') }}
where plan is not null
  and event_type is not null
  and unit_price is not null
  and effective_from is not null
