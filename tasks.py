"""
Background task for periodic checking and updating of Cloudflare CIDR ranges.
"""
import hashlib
import requests
from apscheduler.schedulers.background import BackgroundScheduler
import config
import db
from logger import app_logger


# Global scheduler instance
scheduler = None


def fetch_cloudflare_cidrs() -> list:
    """
    Fetch the current list of Cloudflare IPv4 CIDR ranges.
    
    Returns:
        List of CIDR blocks as strings
    
    Raises:
        Exception: If fetching fails
    """
    app_logger.info(f"Fetching Cloudflare IPv4 list from {config.cf_ipv4_url}")
    
    try:
        response = requests.get(config.cf_ipv4_url, timeout=30)
        response.raise_for_status()
        
        # Parse CIDR blocks from response (one per line)
        cidrs = [line.strip() for line in response.text.strip().split('\n') if line.strip()]
        
        # Filter out any comments or invalid lines
        valid_cidrs = []
        for cidr in cidrs:
            # Skip comments and empty lines
            if cidr.startswith('#') or not cidr:
                continue
            valid_cidrs.append(cidr)
        
        app_logger.info(f"Successfully fetched {len(valid_cidrs)} CIDR ranges")
        return valid_cidrs
    
    except requests.RequestException as e:
        app_logger.error(f"Error fetching Cloudflare CIDRs: {e}")
        raise


def compute_cidr_hash(cidrs: list) -> str:
    """
    Compute a hash of the CIDR list for change detection.
    
    Args:
        cidrs: List of CIDR blocks
    
    Returns:
        SHA256 hash as hex string
    """
    # Sort to ensure consistent hash regardless of order
    sorted_cidrs = sorted(cidrs)
    content = '\n'.join(sorted_cidrs)
    return hashlib.sha256(content.encode()).hexdigest()


def update_cloudflare_cidrs() -> None:
    """
    Check for updates to Cloudflare CIDR ranges and update database if changed.
    This function is called periodically by the scheduler.
    """
    org = "cloudflare"
    app_logger.info("Starting periodic Cloudflare CIDR update check")
    
    try:
        # Fetch current CIDRs from Cloudflare
        new_cidrs = fetch_cloudflare_cidrs()
        new_hash = compute_cidr_hash(new_cidrs)
        
        # Get existing CIDRs from database
        existing_cidrs = [cidr for cidr, _ in db.get_all_cidrs(org=org)]
        existing_hash = compute_cidr_hash(existing_cidrs) if existing_cidrs else None
        
        # Check if update is needed
        if new_hash != existing_hash:
            app_logger.info(f"CIDR list has changed. Updating database with {len(new_cidrs)} ranges")
            db.update_cidrs(org, new_cidrs)
            db.log_update_attempt(org, updated=True, success=True)
            app_logger.info("Database successfully updated with new CIDR ranges")
        else:
            app_logger.info("CIDR list unchanged, no database update needed")
            db.log_update_attempt(org, updated=False, success=True)
    
    except Exception as e:
        app_logger.error(f"Failed to update Cloudflare CIDRs: {e}")
        db.log_update_attempt(org, updated=False, success=False, error_message=str(e))


def start_scheduler() -> None:
    """
    Start the background scheduler for periodic CIDR updates.
    """
    global scheduler
    
    if scheduler is not None:
        app_logger.warning("Scheduler already running")
        return
    
    app_logger.info("Initializing background task scheduler")
    scheduler = BackgroundScheduler()
    
    # Schedule periodic updates
    scheduler.add_job(
        update_cloudflare_cidrs,
        'interval',
        hours=config.cf_ipv4_refresh_interval,
        id='cloudflare_update',
        name='Update Cloudflare CIDR ranges',
        replace_existing=True
    )
    
    scheduler.start()
    app_logger.info(f"Scheduler started. Updates will run every {config.cf_ipv4_refresh_interval} hours")
    
    # Run initial update immediately
    app_logger.info("Running initial CIDR update")
    update_cloudflare_cidrs()


def stop_scheduler() -> None:
    """
    Stop the background scheduler gracefully.
    """
    global scheduler
    
    if scheduler is not None:
        app_logger.info("Stopping background task scheduler")
        scheduler.shutdown()
        scheduler = None
        app_logger.info("Scheduler stopped")

