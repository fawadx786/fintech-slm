{{ config(materialized='table') }}

with days as (
    {{ dbt.date_spine(
        'day',
        "cast('2025-01-01' as date)",
        "cast('2027-12-31' as date)"
    ) }}
)
select cast(date_day as date) as date_day
from days
