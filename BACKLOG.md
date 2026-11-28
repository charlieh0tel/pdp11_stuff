# Backlog

## Hourly `ntp -s moe` does nothing

Both machines' cron runs `ntp -s moe` hourly, and `moe` does not resolve, so
that job never sets the clock.
