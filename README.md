# Kindle weather & news dashboard

A GitHub Action runs `make_dashboard.py` about every 30 minutes, drawing Bloomfield, NY weather
(Open-Meteo) and NPR/BBC headlines into `dash.png`, published on the `output` branch.
The jailbroken Kindle runs `kindle/dashboard/run.sh` (started by tapping the
"Weather Dashboard" scriptlet), downloads the picture and shows it.

Return the Kindle to normal: hold the power button ~40 seconds to restart.
Settings: top of `make_dashboard.py` (place, feeds, screen size) and `kindle/dashboard/config.sh`.
