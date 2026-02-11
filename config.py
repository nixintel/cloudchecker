# Cloudflare IPv4 list base URL
cf_ipv4_url = "https://www.cloudflare.com/ips-v4/"

# IP list refresh interval in hours
# Cloudflare updates their IP list very infrequently (as in multiple years) so it does not need to be checked too often
cf_ipv4_refresh_interval = 72

# Database configuration
db_path = "data/cloudchecker.db"

# Logging configuration
log_file_path = "logs/cloudchecker.log"
log_file_max_size_mb = 10  # Maximum size of log file in MB before rotation
log_backup_count = 3  # Number of backup log files to keep

# Bulk checking configuration
bulk_ip_limit = 100  # Maximum IPs per bulk request

# DNS configuration
dns_server = None  # Use system default DNS if None, or specify like "8.8.8.8" or "1.1.1.1"