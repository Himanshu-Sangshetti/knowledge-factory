"""Run the knowledge review every night at 06:17 UTC.
"""

from managed_deepagents import define_schedule

schedule = define_schedule(
    cron="17 6 * * *",
    prompt="Run the knowledge review.",
)
