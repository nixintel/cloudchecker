"""
Domain and URL processing with DNS lookup capabilities.
"""
import re
from typing import Optional
from urllib.parse import urlparse
import dns.resolver
import config
from logger import app_logger


class InvalidDomainError(Exception):
    """Raised when an invalid domain is provided."""
    pass


class DNSLookupError(Exception):
    """Raised when DNS lookup fails."""
    pass


def extract_domain_from_url(url: str) -> str:
    """
    Extract domain from a URL or return the domain if already a domain.
    
    Handles:
    - Full URLs: https://www.example.com/path -> www.example.com
    - URLs without scheme: www.example.com/path -> www.example.com
    - Plain domains: example.com -> example.com
    
    Args:
        url: URL or domain string
    
    Returns:
        Extracted domain name
    
    Raises:
        InvalidDomainError: If domain cannot be extracted
    """
    url = url.strip()
    
    if not url:
        raise InvalidDomainError("Domain/URL cannot be empty")
    
    # If it doesn't have a scheme, add one for parsing
    if not url.startswith(('http://', 'https://')):
        # Check if it looks like a domain (has dots but no path indicators at start)
        if '/' not in url or url.index('.') < url.index('/'):
            url = 'http://' + url
    
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path.split('/')[0]
        
        # Remove port if present
        if ':' in domain:
            domain = domain.split(':')[0]
        
        if not domain:
            raise InvalidDomainError(f"Could not extract domain from: {url}")
        
        app_logger.debug(f"Extracted domain '{domain}' from URL '{url}'")
        return domain
    
    except Exception as e:
        app_logger.warning(f"Failed to extract domain from '{url}': {e}")
        raise InvalidDomainError(f"Invalid URL/domain format: {url}") from e


def validate_domain(domain: str) -> bool:
    """
    Validate that a string is a properly formatted domain name.
    
    Supports:
    - Standard domains: example.com
    - Subdomains: www.example.com, api.v2.example.com
    - Internationalized domains (basic support)
    
    Args:
        domain: Domain string to validate
    
    Returns:
        True if valid
    
    Raises:
        InvalidDomainError: If domain format is invalid
    """
    domain = domain.strip().lower()
    
    if not domain:
        raise InvalidDomainError("Domain cannot be empty")
    
    # Check length
    if len(domain) > 253:
        raise InvalidDomainError("Domain name too long (max 253 characters)")
    
    # Domain regex pattern
    # Allows: letters, numbers, hyphens, dots
    # Must have at least one dot (TLD required)
    # Labels can't start or end with hyphen
    domain_pattern = re.compile(
        r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$',
        re.IGNORECASE
    )
    
    if not domain_pattern.match(domain):
        raise InvalidDomainError(
            f"Invalid domain format: {domain}. "
            "Domain must contain valid characters and at least one dot (TLD required)."
        )
    
    # Check each label length (max 63 chars per label)
    labels = domain.split('.')
    for label in labels:
        if len(label) > 63:
            raise InvalidDomainError(f"Domain label '{label}' too long (max 63 characters)")
    
    app_logger.debug(f"Domain '{domain}' validated successfully")
    return True


def dns_lookup(domain: str, dns_server: Optional[str] = None) -> str:
    """
    Perform DNS A record lookup for a domain.
    
    Args:
        domain: Domain name to look up
        dns_server: Optional DNS server IP to use (uses system default if None)
    
    Returns:
        First IPv4 address from DNS response
    
    Raises:
        DNSLookupError: If lookup fails or no A records found
    """
    app_logger.info(f"Performing DNS lookup for domain: {domain}")
    
    try:
        # Create resolver
        resolver = dns.resolver.Resolver()
        
        # Configure custom DNS server if specified
        if dns_server:
            resolver.nameservers = [dns_server]
            app_logger.debug(f"Using custom DNS server: {dns_server}")
        else:
            app_logger.debug("Using system default DNS servers")
        
        # Set timeout
        resolver.timeout = 5.0
        resolver.lifetime = 10.0
        
        # Perform A record lookup
        try:
            answers = resolver.resolve(domain, 'A')
        except dns.resolver.NXDOMAIN:
            app_logger.warning(f"Domain not found: {domain}")
            raise DNSLookupError(f"Domain does not exist: {domain}")
        except dns.resolver.NoAnswer:
            app_logger.warning(f"No A records found for domain: {domain}")
            raise DNSLookupError(f"No IPv4 address found for domain: {domain}")
        except dns.resolver.Timeout:
            app_logger.error(f"DNS lookup timeout for domain: {domain}")
            raise DNSLookupError(f"DNS lookup timeout for domain: {domain}")
        except dns.exception.DNSException as e:
            app_logger.error(f"DNS error for domain {domain}: {e}")
            raise DNSLookupError(f"DNS lookup failed for domain: {domain}")
        
        # Get first IPv4 address
        if not answers:
            raise DNSLookupError(f"No IPv4 addresses returned for domain: {domain}")
        
        ip_address = str(answers[0])
        app_logger.info(f"DNS lookup successful: {domain} -> {ip_address}")
        
        if len(answers) > 1:
            app_logger.debug(
                f"Multiple IPs found for {domain}, using first: {ip_address}. "
                f"Other IPs: {[str(ans) for ans in answers[1:]]}"
            )
        
        return ip_address
    
    except DNSLookupError:
        # Re-raise our custom errors
        raise
    except Exception as e:
        app_logger.error(f"Unexpected error during DNS lookup for {domain}: {e}")
        raise DNSLookupError(f"DNS lookup failed: {str(e)}") from e


def resolve_domain_to_ip(domain_or_url: str) -> tuple[str, str]:
    """
    Complete domain resolution: extract, validate, and lookup.
    
    This is a convenience function that combines all steps.
    
    Args:
        domain_or_url: Domain name or full URL
    
    Returns:
        Tuple of (resolved_domain, ip_address)
    
    Raises:
        InvalidDomainError: If domain is invalid
        DNSLookupError: If DNS lookup fails
    """
    # Extract domain from URL if needed
    domain = extract_domain_from_url(domain_or_url)
    
    # Validate domain format
    validate_domain(domain)
    
    # Perform DNS lookup
    dns_server = config.dns_server if hasattr(config, 'dns_server') else None
    ip_address = dns_lookup(domain, dns_server)
    
    return domain, ip_address
