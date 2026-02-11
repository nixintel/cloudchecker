"""
FastAPI application for Cloudflare IP checker.
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from contextlib import asynccontextmanager
import os
from typing import Optional, List, Dict

import db
import checker
import tasks
import config
import domain_checker
from logger import app_logger


# Request/Response models
class IPCheckRequest(BaseModel):
    ip: str = Field(..., description="IPv4 address to check")
    
    @validator('ip')
    def validate_ip(cls, v):
        # Strip whitespace
        v = v.strip()
        if not v:
            raise ValueError("IP address cannot be empty")
        return v


class IPCheckResponse(BaseModel):
    ip: str
    is_cloudflare: bool
    org: Optional[str]
    timestamp: str


class StatusResponse(BaseModel):
    status: str
    database_cidr_count: int
    last_check_time: Optional[str]
    last_check_updated: Optional[bool]
    last_successful_update: Optional[str]


class LogsResponse(BaseModel):
    logs: list
    count: int


class BulkIPCheckRequest(BaseModel):
    ips: List[str] = Field(..., max_items=config.bulk_ip_limit, min_items=1)
    
    @validator('ips')
    def validate_ips(cls, v):
        # Strip whitespace from each IP
        return [ip.strip() for ip in v if ip.strip()]


class BulkIPCheckResponse(BaseModel):
    results: List[IPCheckResponse]
    total: int
    successful: int
    failed: int
    errors: List[Dict[str, str]]


class DomainCheckRequest(BaseModel):
    domain: str = Field(..., description="Domain name or full URL to check")
    
    @validator('domain')
    def validate_domain(cls, v):
        # Strip whitespace
        v = v.strip()
        if not v:
            raise ValueError("Domain/URL cannot be empty")
        return v


class DomainCheckResponse(BaseModel):
    domain: str
    resolved_domain: str
    resolved_ip: str
    is_cloudflare: bool
    org: Optional[str]
    timestamp: str


# Lifespan context manager for startup/shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    app_logger.info("Starting Cloudflare IP Checker API")
    
    # Initialize database
    try:
        db.init_db()
        app_logger.info("Database initialized")
    except Exception as e:
        app_logger.error(f"Failed to initialize database: {e}")
        raise
    
    # Start background scheduler
    try:
        tasks.start_scheduler()
        app_logger.info("Background task scheduler started")
    except Exception as e:
        app_logger.error(f"Failed to start scheduler: {e}")
        raise
    
    yield
    
    # Shutdown
    app_logger.info("Shutting down Cloudflare IP Checker API")
    try:
        tasks.stop_scheduler()
        app_logger.info("Background task scheduler stopped")
    except Exception as e:
        app_logger.error(f"Error stopping scheduler: {e}")


# Create FastAPI app
app = FastAPI(
    title="Cloudflare IP Checker",
    description="Check if an IPv4 address belongs to Cloudflare's network",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/check", response_model=IPCheckResponse)
async def check_ip_endpoint(request: IPCheckRequest):
    """
    Designed to check if an IPv4 address belongs to Cloudflare's network.
    Retrieves a list of Cloudflare IPs from the database and checks if the given IP address is in the list.
    The list of Cloudflare CIDRs is updated periodically directly from Cloudflare's website.
    Cloudflare does not change its CIDR ranges very often, so this is a good way to check if an IP is owned by Cloudflare.
    
    
    Args:
        request: JSON body with 'ip' field containing the IPv4 address
    
    Returns:
        JSON with ip, is_cloudflare (boolean), org (string or null), and timestamp
    """
    app_logger.info(f"Received IP check request for: {request.ip}")
    
    try:
        result = checker.check_ip(request.ip)
        return IPCheckResponse(**result)
    except checker.InvalidIPAddressError as e:
        app_logger.warning(f"Invalid IP address: {request.ip}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        app_logger.error(f"Error checking IP {request.ip}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.post("/check/bulk", response_model=BulkIPCheckResponse)
async def check_bulk_ips_endpoint(request: BulkIPCheckRequest):
    """
    Check multiple IPv4 addresses at once.
    
    Args:
        request: JSON body with 'ips' field containing list of IPv4 addresses
    
    Returns:
        JSON with results array, total count, success/failure counts, and errors
    """
    app_logger.info(f"Received bulk IP check request for {len(request.ips)} IPs")
    
    results = []
    errors = []
    successful = 0
    failed = 0
    
    for ip in request.ips:
        try:
            result = checker.check_ip(ip)
            results.append(IPCheckResponse(**result))
            successful += 1
        except checker.InvalidIPAddressError as e:
            app_logger.warning(f"Invalid IP in bulk request: {ip}")
            errors.append({"ip": ip, "error": str(e)})
            failed += 1
        except Exception as e:
            app_logger.error(f"Error checking IP {ip} in bulk request: {e}")
            errors.append({"ip": ip, "error": "Internal server error"})
            failed += 1
    
    app_logger.info(f"Bulk check completed: {successful} successful, {failed} failed")
    
    return BulkIPCheckResponse(
        results=results,
        total=len(request.ips),
        successful=successful,
        failed=failed,
        errors=errors
    )


@app.post("/check/domain", response_model=DomainCheckResponse)
async def check_domain_endpoint(request: DomainCheckRequest):
    """
    Check if a domain (or URL) resolves to an IP that belongs to Cloudflare's network.
    
    This endpoint accepts domain names or full URLs, performs DNS lookup,
    and checks if the resolved IP belongs to Cloudflare.
    
    Args:
        request: JSON body with 'domain' field containing domain or URL
    
    Returns:
        JSON with original domain, resolved domain, resolved IP, 
        is_cloudflare (boolean), org (string or null), and timestamp
    """
    app_logger.info(f"Received domain check request for: {request.domain}")
    
    try:
        # Extract and validate domain, then perform DNS lookup
        resolved_domain, resolved_ip = domain_checker.resolve_domain_to_ip(request.domain)
        
        # Check if the resolved IP belongs to Cloudflare
        ip_check_result = checker.check_ip(resolved_ip)
        
        return DomainCheckResponse(
            domain=request.domain,
            resolved_domain=resolved_domain,
            resolved_ip=resolved_ip,
            is_cloudflare=ip_check_result['is_cloudflare'],
            org=ip_check_result['org'],
            timestamp=ip_check_result['timestamp']
        )
    
    except domain_checker.InvalidDomainError as e:
        app_logger.warning(f"Invalid domain: {request.domain}")
        raise HTTPException(status_code=400, detail=str(e))
    except domain_checker.DNSLookupError as e:
        app_logger.warning(f"DNS lookup failed for: {request.domain}")
        raise HTTPException(status_code=400, detail=str(e))
    except checker.InvalidIPAddressError as e:
        # This shouldn't normally happen since DNS returns valid IPs
        app_logger.error(f"DNS returned invalid IP for domain {request.domain}: {e}")
        raise HTTPException(status_code=500, detail="DNS returned invalid IP address")
    except Exception as e:
        app_logger.error(f"Error checking domain {request.domain}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/status", response_model=StatusResponse)
async def status_endpoint():
    """
    Get API health status and database information.
    
    Returns:
        JSON with status, database info, and last update information
    """
    app_logger.debug("Status endpoint called")
    
    try:
        cidr_count = db.get_cidr_count()
        last_update = db.get_last_update_info("cloudflare")
        last_successful = db.get_last_successful_update("cloudflare")
        
        return StatusResponse(
            status="healthy",
            database_cidr_count=cidr_count,
            last_check_time=last_update['check_time'] if last_update else None,
            last_check_updated=last_update['updated'] if last_update else None,
            last_successful_update=last_successful
        )
    except Exception as e:
        app_logger.error(f"Error getting status: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving status")


@app.get("/logs", response_model=LogsResponse)
async def logs_endpoint(lines: int = Query(default=100, ge=1, le=1000)):
    """
    Get the last N lines from the log file.
    
    Args:
        lines: Number of log lines to retrieve (default: 100, max: 1000)
    
    Returns:
        JSON with list of log lines and count
    """
    app_logger.debug(f"Logs endpoint called, requesting {lines} lines")
    
    try:
        if not os.path.exists(config.log_file_path):
            return LogsResponse(logs=[], count=0)
        
        with open(config.log_file_path, 'r') as f:
            # Read all lines
            all_lines = f.readlines()
            
            # Get last N lines
            last_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
            
            # Strip newlines
            log_entries = [line.rstrip('\n') for line in last_lines]
        
        return LogsResponse(logs=log_entries, count=len(log_entries))
    
    except Exception as e:
        app_logger.error(f"Error reading logs: {e}")
        raise HTTPException(status_code=500, detail="Error reading log file")


@app.get("/")
async def root():
    """
    Root endpoint with API information.
    """
    return {
        "name": "Cloudflare IP Checker API",
        "version": "1.0.0",
        "endpoints": {
            "POST /check": "Check if an IP belongs to Cloudflare",
            "POST /check/bulk": "Check multiple IPs at once (up to 100)",
            "POST /check/domain": "Check if a domain/URL resolves to Cloudflare IP",
            "GET /status": "Get API health and database status",
            "GET /logs": "Get recent log entries"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
