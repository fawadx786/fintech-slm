with events as (
    select * from {{ ref('stg_usage_events') }}
),
rates as (
    select * from {{ ref('stg_rate_card') }}
),
priced as (
    select
        e.event_id,
        e.tenant_id,
        e.customer_id,
        e.agent_id,
        e.event_ts,
        e.event_date,
        e.event_type,
        e.units,
        e.plan,
        r.unit_price,
        e.units * r.unit_price as billable_amount,
        row_number() over (
            partition by e.event_id
            order by r.effective_from desc
        ) as price_rank
    from events e
    join rates r
      on e.plan = r.plan
     and e.event_type = r.event_type
     and r.effective_from <= e.event_ts
)
select
    event_id,
    tenant_id,
    customer_id,
    agent_id,
    event_ts,
    event_date,
    event_type,
    units,
    plan,
    unit_price,
    billable_amount
from priced
where price_rank = 1
