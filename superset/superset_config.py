"""This file holds Superset's settings for the dashboard. The image puts /app/pythonpath on Python's
path, and Superset reads superset_config.py from there.

No secrets live here: start.sh hands Superset its secret key, and the compose
file gives the bulletin database's address.

Superset's own records (the admin, the charts, the dashboard) stay in its
default SQLite file, in the superset_home volume. Assumption: one person or a
small team uses this prototype at a time; a shared server would keep them in
PostgreSQL instead.
"""

from superset.config import THEME_DEFAULT as SUPERSET_THEME

# Superset's line chart leaves out the first month's label unless it's told to
# show it, and a line that starts at an unnamed month looks like a mistake.
THEME_DEFAULT = {
    **SUPERSET_THEME,
    "token": {
        **SUPERSET_THEME["token"],
        "echartsOptionsOverridesByChartType": {
            "echarts_timeseries_line": {"xAxis": {"axisLabel": {"showMinLabel": True}}}
        },
    },
}

# I picked the dashboard's colours on a light page, as in the bulletin, so
# everyone gets the light theme. Without this line Superset follows the
# computer's dark mode.
THEME_DARK = None
