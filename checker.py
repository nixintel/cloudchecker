"""
IP address validation and CIDR checking logic.
"""
import ipaddress
from typing import Dict, Optional
from datetime import datetime, timezone
import db
from logger import app_logger


class InvalidIPAddressError(Exception):
    """Raised when an invalid IP address is provided."""
    pass


def validate_ipv4(ip: str) -> ipaddress.IPv4Address:
    """
    Validate that the provided string is a valid IPv4 address.
    
    Args:
        ip: IP address string to validate
    
    Returns:
        IPv4Address object
    
    Raises:
        InvalidIPAddressError: If the IP is not a valid IPv4 address
    """
    try:
        ip_obj = ipaddress.ip_address(ip)
        
        # Ensure it's IPv4, not IPv6
        # Cloudflare also support IPv6 but currently I have limited use cases for this
        if not isinstance(ip_obj, ipaddress.IPv4Address):
            raise InvalidIPAddressError(f"{ip} is not a valid IPv4 address (appears to be IPv6)")
        
        return ip_obj
    except ValueError as e:
        app_logger.warning(f"Invalid IP address provided: {ip}")
        raise InvalidIPAddressError(f"Invalid IPv4 address: {ip}") from e


def check_ip(ip: str) -> Dict:
    """
    Check if an IP address belongs to any CIDR range in the database.
    
    Args:
        ip: IPv4 address string to check
    
    Returns:
        Dictionary with check results:
        {
            "ip": str,
            "is_cloudflare": bool,
            "org": str or None,
            "timestamp": str (UTC ISO format)
        }
    
    Raises:
        InvalidIPAddressError: If the IP is not a valid IPv4 address
    """
    app_logger.info(f"Checking IP address: {ip}")
    
    # Validate the IP address
    ip_obj = validate_ipv4(ip)
    
    # Get all CIDRs from database
    try:
        cidr_list = db.get_all_cidrs()
        app_logger.debug(f"Loaded {len(cidr_list)} CIDR ranges from database")
    except Exception as e:
        app_logger.error(f"Error loading CIDRs from database: {e}")
        raise
    
    # Check if IP belongs to any CIDR range
    matched_org = None
    for cidr_block, org in cidr_list:
        try:
            network = ipaddress.ip_network(cidr_block)
            if ip_obj in network:
                matched_org = org
                app_logger.info(f"IP {ip} matched CIDR {cidr_block} (org: {org})")
                break
        except ValueError as e:
            app_logger.warning(f"Invalid CIDR in database: {cidr_block} - {e}")
            continue
    
    # Generate result
    result = {
        "ip": ip,
        "is_cloudflare": matched_org == "cloudflare",
        "org": matched_org,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if matched_org:
        app_logger.info(f"IP {ip} belongs to {matched_org}")
    else:
        app_logger.info(f"IP {ip} does not belong to any known CIDR range")
    
    return result
