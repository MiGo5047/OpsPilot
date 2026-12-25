# Starts PostgreSQL 18 and Redis inside WSL Ubuntu and keeps the distro running.
# Leave this window open while developing; close it (Ctrl+C) to stop the services.
wsl -d Ubuntu -u root -- bash -c "service postgresql start && (service redis-server start || redis-server --daemonize yes) && echo 'PostgreSQL and Redis are running. Press Ctrl+C to stop.' && sleep infinity"
