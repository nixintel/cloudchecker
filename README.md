# Cloudflare IP Checker

A FastAPI-based application that checks if IPv4 addresses belong to Cloudflare's network. The application periodically updates its database with the latest CIDR ranges from Cloudflare and provides a RESTful API for IP checking. Users can pass an IP address, domain, or URL via the REST API and the app will check whether it is hosted on Cloudflare's CDN infrastructure.

Cloudflare's published CIDR ranges are saved to the app database and are checked locally. Cloudflare does not update these very often at all, but the app will [check the list](https://www.cloudflare.com/ips-v4/#) on initial startup. It will check periodically for new updates and amend the datbase accordingly but in reality this does not change regularly at all. The update frequency can be customised in `config.py`.

## Useful Features

- **IP Address Checks** Checks IPv4 addresses against Cloudflare's CIDR ranges
- **Bulk IP Checking**: Check up to 100 IPs in a single request (configurable limit via `config.py`)
- **Domain/URL Checking**: Resolve domains to IPs and check if they belong to Cloudflare
- **Custom DNS Support**: Configure custom DNS servers for domain resolution (will use system defaults if not)
- **Automatic Updates**: Periodically fetches and updates CIDR ranges from Cloudflare
- **Comprehensive Logging**: Rotating log files with configurable size limits
- **RESTful API**: Simple HTTP endpoints for checking IPs and monitoring status
- **Docker Deployment**: Easy deployment with Docker Compose
- **Health Monitoring**: Built-in health checks and status endpoints

## Requirements

- Docker and Docker Compose installed.

## Quick Start with Docker

1. **Clone the repository**:
   ```bash
   git clone https://github.com/nixintel/cloudchecker
   cd cloudchecker
   ```

2. **Build and start the container**:
   ```bash
   docker-compose up -d --build
   ```

   Note: to avoid port conflicts, edit the `docker-compose.yml` file to change to a different port (left hand port number, leave the right one). So `5555:8000` to run on port 5555. 

3. **Check the status**:
   ```bash
   curl http://localhost:8000/status
   ```

The API will be available at `http://localhost:8000`.

## Quick Examples

```bash
# Check a single IP
curl -X POST http://localhost:8000/check \
  -H "Content-Type: application/json" \
  -d '{"ip": "172.67.195.160"}'

# Check multiple IPs at once
curl -X POST http://localhost:8000/check/bulk \
  -H "Content-Type: application/json" \
  -d '{"ips": ["104.21.21.6, "8.8.8.8", "104.16.0.1"]}'

# Check a domain
curl -X POST http://localhost:8000/check/domain \
  -H "Content-Type: application/json" \
  -d '{"domain": "nixintel.info"}'

# Check a URL
curl -X POST http://localhost:8000/check/domain \
  -H "Content-Type: application/json" \
  -d '{"domain": "https://www.cloudflare.com/products"}'
```

## API Endpoints

### POST /check

Check if an IPv4 address belongs to Cloudflare's network.

**Request**:
```bash
curl -X POST http://localhost:8000/check \
  -H "Content-Type: application/json" \
  -d '{"ip": "1.1.1.1"}'
```

**Response**:
```json
{
  "ip": "1.1.1.1",
  "is_cloudflare": true,
  "org": "cloudflare",
  "timestamp": "2026-02-11T10:30:00.123456+00:00"
}
```

**Response Fields**:
- `ip`: The IP address that was checked
- `is_cloudflare`: Boolean indicating if the IP belongs to Cloudflare
- `org`: Organization name ("cloudflare") if matched, `null` if not
- `timestamp`: UTC timestamp of the check

**Error Responses**:
- `400 Bad Request`: Invalid IPv4 address format
- `500 Internal Server Error`: Server error

### POST /check/bulk

Check multiple IPv4 addresses at once (up to 100 by default, configurable in `config.py`).

**Request**:

Bulk IPs need to be passed in Python list format.

```bash
curl -X POST http://localhost:8000/check/bulk \
  -H "Content-Type: application/json" \
  -d '{
    "ips": ["1.1.1.1", "8.8.8.8", "104.16.0.1", "192.168.1.1"]
  }'
```

**Response**:
```json
{
  "results": [
    {
      "ip": "1.1.1.1",
      "is_cloudflare": true,
      "org": "cloudflare",
      "timestamp": "2026-02-11T10:30:00.123456+00:00"
    },
    {
      "ip": "8.8.8.8",
      "is_cloudflare": false,
      "org": null,
      "timestamp": "2026-02-11T10:30:00.123456+00:00"
    },
    {
      "ip": "104.16.0.1",
      "is_cloudflare": true,
      "org": "cloudflare",
      "timestamp": "2026-02-11T10:30:00.123456+00:00"
    },
    {
      "ip": "192.168.1.1",
      "is_cloudflare": false,
      "org": null,
      "timestamp": "2026-02-11T10:30:00.123456+00:00"
    }
  ],
  "total": 4,
  "successful": 4,
  "failed": 0,
  "errors": []
}
```

**Response Fields**:
- `results`: Array of IP check results (same format as single `/check` endpoint)
- `total`: Total number of IPs submitted
- `successful`: Number of successfully checked IPs
- `failed`: Number of failed checks
- `errors`: Array of error objects with `ip` and `error` message

**Error Handling**:
- Invalid IPs in the batch are logged in the `errors` array
- Valid IPs are still processed and returned in `results`
- The endpoint returns 200 OK even if some IPs fail validation

**Configuration**:
Set the maximum number of IPs per request in `config.py`:
```python
bulk_ip_limit = 100  # Default
```

### POST /check/domain

Check if a domain or URL resolves to an IP address that belongs to Cloudflare's network. This endpoint performs DNS lookup and IP checking in one request.

**Request (Domain)**:
```bash
curl -X POST http://localhost:8000/check/domain \
  -H "Content-Type: application/json" \
  -d '{"domain": "cloudflare.com"}'
```

**Request (Subdomain)**:
```bash
curl -X POST http://localhost:8000/check/domain \
  -H "Content-Type: application/json" \
  -d '{"domain": "www.cloudflare.com"}'
```

**Request (Full URL)**:
```bash
curl -X POST http://localhost:8000/check/domain \
  -H "Content-Type: application/json" \
  -d '{"domain": "https://www.cloudflare.com/products/"}'
```

**Response**:
```json
{
  "domain": "https://www.cloudflare.com/products/",
  "resolved_domain": "www.cloudflare.com",
  "resolved_ip": "104.16.132.229",
  "is_cloudflare": true,
  "org": "cloudflare",
  "timestamp": "2026-02-11T10:30:00.123456+00:00"
}
```

**Response Fields**:
- `domain`: Original domain/URL provided in the request
- `resolved_domain`: Extracted domain name (without path or scheme)
- `resolved_ip`: IPv4 address from DNS lookup (first A record)
- `is_cloudflare`: Boolean indicating if the IP belongs to Cloudflare
- `org`: Organization name ("cloudflare") if matched, `null` if not
- `timestamp`: UTC timestamp of the check

**Features**:
- Accepts plain domains: `example.com`
- Accepts subdomains: `www.example.com`, `api.v2.example.com`
- Accepts full URLs: `https://example.com/path`
- Extracts domain from URLs automatically
- Validates domain format
- Performs DNS A record lookup
- Uses first IPv4 address if multiple are returned


**DNS Configuration**:
Set a custom DNS server in `config.py` (optional):
```python
dns_server = "8.8.8.8"  # Use Google DNS
dns_server = "1.1.1.1"  # Use Cloudflare DNS
dns_server = None       # Use system default (default)
```

### GET /status

Get API health status and database information.

**Request**:
```bash
curl http://localhost:8000/status
```

**Response**:
```json
{
  "status": "healthy",
  "database_cidr_count": 14,
  "last_check_time": "2026-02-11T10:00:00",
  "last_check_updated": false,
  "last_successful_update": "2026-02-11T09:30:00"
}
```

**Response Fields**:
- `status`: Health status ("healthy" or error message)
- `database_cidr_count`: Number of CIDR ranges in the database
- `last_check_time`: Timestamp of the last CIDR update check from Cloudflare website
- `last_check_updated`: Whether the last check resulted in a database update
- `last_successful_update`: Timestamp of the last successful database update

### GET /logs

Retrieve recent log entries.

**Request**:
```bash
# Get last 100 log lines (default)
curl http://localhost:8000/logs

# Get last 50 log lines
curl http://localhost:8000/logs?lines=50
```

**Query Parameters**:
- `lines`: Number of log lines to retrieve (default: 100, min: 1, max: 1000)

**Response**:
```json
{
  "logs": [
    "2026-02-11 10:30:00 - cloudchecker - INFO - Checking IP address: 1.1.1.1",
    "2026-02-11 10:30:00 - cloudchecker - INFO - IP 1.1.1.1 belongs to cloudflare"
  ],
  "count": 2
}
```

### GET /

Root endpoint with API information.

**Request**:
```bash
curl http://localhost:8000/
```

## Configuration

Configuration is managed in `config.py`:

```python
# Cloudflare IPv4 list URL
cf_ipv4_url = "https://www.cloudflare.com/ips-v4/"

# Update check interval (hours)
cf_ipv4_refresh_interval = 72

# Database path
db_path = "data/cloudchecker.db"

# Logging configuration
log_file_path = "logs/cloudchecker.log"
log_file_max_size_mb = 10  # Max log file size in MB
log_backup_count = 3  # Number of backup log files

# Bulk checking configuration
bulk_ip_limit = 100  # Maximum IPs per bulk request

# DNS configuration
dns_server = None  # Use system default DNS, or specify like "8.8.8.8"
```

### Configuration Options

- `cf_ipv4_url`: URL to fetch Cloudflare's IPv4 CIDR list
- `cf_ipv4_refresh_interval`: How often to check for updates (in hours, default: 72)
- `db_path`: SQLite database file location
- `log_file_path`: Log file location
- `log_file_max_size_mb`: Maximum size of log file before rotation (in MB)
- `log_backup_count`: Number of rotated log files to keep
- `bulk_ip_limit`: Maximum number of IPs allowed in a single bulk check request (default: 100)
- `dns_server`: Custom DNS server IP address for domain lookups (default: None uses system DNS)

## Local Development

### Setup

1. **Create a virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**:
   ```bash
   python app.py
   ```

The API will be available at `http://localhost:8000`

### Running with uvicorn directly

```bash
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

## Docker Commands

### Build and start the container
```bash
docker-compose up -d --build
```

### View logs
```bash
docker-compose logs -f
```

### Stop the container
```bash
docker-compose down
```

### Restart the container
```bash
docker-compose restart
```

### View container status
```bash
docker-compose ps
```

## Data Persistence

The application uses Docker volumes to persist data:

- `./data`: SQLite database storage
- `./logs`: Application log files

These directories are created automatically and persist between container restarts.

## Database Schema

### cidr_ranges table
Stores CIDR ranges with organization information:
- `id`: Primary key
- `cidr_block`: CIDR notation (e.g., "1.1.1.0/24")
- `org`: Organization name (e.g., "cloudflare")
- `created_at`: Timestamp when added

### update_history table
Tracks update attempts:
- `id`: Primary key
- `org`: Organization name
- `check_time`: When the check was performed
- `updated`: Whether the database was updated
- `success`: Whether the check was successful
- `error_message`: Error details if failed

## How It Works

1. **Startup**: On startup, the application initializes the database and starts a background scheduler
2. **Initial Update**: The scheduler immediately fetches Cloudflare's CIDR list and stores it in the database
3. **Periodic Updates**: Every X hours (configured in `config.py`), the application:
   - Fetches the current CIDR list from Cloudflare
   - Compares it with the stored list (using hash comparison)
   - Updates the database only if the list has changed
   - Logs all update attempts
4. **IP Checking**: When an IP is checked via the API:
   - The IP is validated as a proper IPv4 address
   - The application queries all CIDRs from the database
   - Checks if the IP falls within any CIDR range
   - Returns the result with organization info and timestamp

## Future Enhancements

The application is designed to support multiple CDN/cloud providers in the future:
- Database schema includes an `org` field to identify providers
- Easy to add Akamai, AWS CloudFront, Google Cloud, etc.
- Each provider can have its own update schedule and URL

## Troubleshooting

### Container won't start
- Check Docker logs: `docker-compose logs`
- Ensure port 8000 is not already in use
- Verify Docker and Docker Compose are installed correctly

### Database not updating
- Check the `/status` endpoint for last update information
- Review logs: `curl http://localhost:8000/logs?lines=500`
- Verify network connectivity to Cloudflare's website

### API returns errors
- Check if the database is populated: `curl http://localhost:8000/status`
- Review logs for error messages
- Ensure the IP address format is valid IPv4

## License

This project is provided as-is for checking IP addresses against Cloudflare's published CIDR ranges.

## Support

For issues or questions, please check the logs first:
```bash
curl http://localhost:8000/logs?lines=200
```
