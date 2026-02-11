"""
Database operations for storing CIDR ranges and update history.
"""
import sqlite3
import os
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import config
from logger import app_logger


def get_connection() -> sqlite3.Connection:
    """
    Get a database connection.
    
    Returns:
        SQLite connection object
    """
    # Create data directory if it doesn't exist
    db_dir = os.path.dirname(config.db_path)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir)
    
    conn = sqlite3.connect(config.db_path)
    conn.row_factory = sqlite3.Row  # Enable column access by name
    return conn


def init_db() -> None:
    """
    Initialize the database schema if tables don't exist.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Create cidr_ranges table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cidr_ranges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cidr_block TEXT NOT NULL,
                org TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create index on org for faster queries
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_org ON cidr_ranges(org)
        """)
        
        # Create update_history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS update_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                org TEXT NOT NULL,
                check_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated BOOLEAN NOT NULL,
                success BOOLEAN NOT NULL,
                error_message TEXT
            )
        """)
        
        conn.commit()
        app_logger.info("Database initialized successfully")
    except Exception as e:
        conn.rollback()
        app_logger.error(f"Error initializing database: {e}")
        raise
    finally:
        conn.close()


def get_all_cidrs(org: Optional[str] = None) -> List[Tuple[str, str]]:
    """
    Retrieve all CIDR ranges from the database.
    
    Args:
        org: Optional organization filter (e.g., "cloudflare")
    
    Returns:
        List of tuples (cidr_block, org)
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        if org:
            cursor.execute(
                "SELECT cidr_block, org FROM cidr_ranges WHERE org = ?",
                (org,)
            )
        else:
            cursor.execute("SELECT cidr_block, org FROM cidr_ranges")
        
        results = [(row['cidr_block'], row['org']) for row in cursor.fetchall()]
        return results
    except Exception as e:
        app_logger.error(f"Error retrieving CIDRs: {e}")
        raise
    finally:
        conn.close()


def update_cidrs(org: str, cidrs: List[str]) -> None:
    """
    Update CIDR ranges for a specific organization.
    Deletes old entries and inserts new ones.
    
    Args:
        org: Organization name (e.g., "cloudflare")
        cidrs: List of CIDR blocks to store
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Delete old CIDRs for this org
        cursor.execute("DELETE FROM cidr_ranges WHERE org = ?", (org,))
        app_logger.info(f"Deleted old CIDR entries for {org}")
        
        # Insert new CIDRs
        for cidr in cidrs:
            cursor.execute(
                "INSERT INTO cidr_ranges (cidr_block, org) VALUES (?, ?)",
                (cidr, org)
            )
        
        conn.commit()
        app_logger.info(f"Inserted {len(cidrs)} CIDR ranges for {org}")
    except Exception as e:
        conn.rollback()
        app_logger.error(f"Error updating CIDRs for {org}: {e}")
        raise
    finally:
        conn.close()


def log_update_attempt(
    org: str,
    updated: bool,
    success: bool,
    error_message: Optional[str] = None
) -> None:
    """
    Log an update attempt to the update_history table.
    
    Args:
        org: Organization name
        updated: Whether the database was updated (True if CIDRs changed)
        success: Whether the check/update was successful
        error_message: Optional error message if failed
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO update_history (org, updated, success, error_message)
            VALUES (?, ?, ?, ?)
        """, (org, updated, success, error_message))
        
        conn.commit()
        app_logger.debug(f"Logged update attempt for {org}: updated={updated}, success={success}")
    except Exception as e:
        conn.rollback()
        app_logger.error(f"Error logging update attempt: {e}")
        # Don't raise - logging failure shouldn't break the app
    finally:
        conn.close()


def get_last_update_info(org: str) -> Optional[Dict]:
    """
    Get information about the last update check for an organization.
    
    Args:
        org: Organization name
    
    Returns:
        Dictionary with last update info or None if no history exists
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT check_time, updated, success, error_message
            FROM update_history
            WHERE org = ?
            ORDER BY check_time DESC
            LIMIT 1
        """, (org,))
        
        row = cursor.fetchone()
        if row:
            return {
                'check_time': row['check_time'],
                'updated': bool(row['updated']),
                'success': bool(row['success']),
                'error_message': row['error_message']
            }
        return None
    except Exception as e:
        app_logger.error(f"Error retrieving last update info: {e}")
        return None
    finally:
        conn.close()


def get_last_successful_update(org: str) -> Optional[str]:
    """
    Get the timestamp of the last successful database update.
    
    Args:
        org: Organization name
    
    Returns:
        ISO format timestamp string or None
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT check_time
            FROM update_history
            WHERE org = ? AND updated = 1 AND success = 1
            ORDER BY check_time DESC
            LIMIT 1
        """, (org,))
        
        row = cursor.fetchone()
        return row['check_time'] if row else None
    except Exception as e:
        app_logger.error(f"Error retrieving last successful update: {e}")
        return None
    finally:
        conn.close()


def get_cidr_count(org: Optional[str] = None) -> int:
    """
    Get the count of CIDR ranges in the database.
    
    Args:
        org: Optional organization filter
    
    Returns:
        Number of CIDR ranges
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        if org:
            cursor.execute("SELECT COUNT(*) as count FROM cidr_ranges WHERE org = ?", (org,))
        else:
            cursor.execute("SELECT COUNT(*) as count FROM cidr_ranges")
        
        row = cursor.fetchone()
        return row['count'] if row else 0
    except Exception as e:
        app_logger.error(f"Error getting CIDR count: {e}")
        return 0
    finally:
        conn.close()
