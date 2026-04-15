#!/usr/bin/env python3
"""
Database utility functions for connecting to and querying the PostgreSQL database.

This module provides reusable database connection and query functionality
used by all database browsing scripts.
"""

import os
import sys
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor


def get_db_connection():
    """
    Create and return a connection to the PostgreSQL database.
    
    Returns:
        psycopg2.connection: Database connection object
        
    Raises:
        SystemExit: If DATABASE_URL is not set or connection fails
    """
    # Load environment variables
    load_dotenv()
    
    database_url = os.getenv('DATABASE_URL')
    
    if not database_url:
        print("Error: DATABASE_URL not found in environment")
        print("Please ensure you have a .env file with DATABASE_URL set")
        sys.exit(1)
    
    try:
        conn = psycopg2.connect(database_url)
        return conn
    except Exception as e:
        print(f"Error: Could not connect to database: {e}")
        sys.exit(1)


def execute_query(query, params=None):
    """
    Execute a query and return results as a list of dictionaries.
    
    Args:
        query: SQL query string
        params: Optional tuple of query parameters
        
    Returns:
        list: List of dictionaries, one per row
        
    Raises:
        SystemExit: If query execution fails
    """
    conn = get_db_connection()
    
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            results = cur.fetchall()
            
            # Convert RealDictRow objects to plain dicts
            return [dict(row) for row in results]
    except Exception as e:
        print(f"Error executing query: {e}")
        sys.exit(1)
    finally:
        conn.close()


def execute_transaction(operations, conn=None):
    """
    Execute multiple database operations in a single atomic transaction.
    
    Args:
        operations: List of (query, params) tuples to execute
        conn: Optional existing connection. If None, creates new connection.
        
    Returns:
        bool: True if all operations succeeded and transaction committed
        
    Raises:
        Exception: If any operation fails (transaction is rolled back)
    """
    close_conn = False
    if conn is None:
        conn = get_db_connection()
        close_conn = True
    
    try:
        with conn.cursor() as cur:
            for query, params in operations:
                cur.execute(query, params)
        
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        if close_conn:
            conn.close()


def execute_write(query, params=None):
    """
    Execute a write operation (INSERT, UPDATE, DELETE) without returning results.
    
    Args:
        query: SQL query string
        params: Optional tuple of query parameters
        
    Returns:
        int: Number of rows affected
        
    Raises:
        Exception: If query execution fails
    """
    conn = get_db_connection()
    
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            affected = cur.rowcount
        conn.commit()
        return affected
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def test_connection():
    """
    Test the database connection by running a simple query.
    
    Returns:
        bool: True if connection successful, False otherwise
    """
    try:
        result = execute_query("SELECT 1 as test")
        return result[0]['test'] == 1
    except:
        return False


if __name__ == "__main__":
    # Test database connection when run directly
    print("Testing database connection...")
    if test_connection():
        print("✓ Database connection successful!")
        
        # Show some basic stats
        battery_groups = execute_query("SELECT COUNT(*) as count FROM battery_groups")
        batteries = execute_query("SELECT COUNT(*) as count FROM batteries")
        variables = execute_query("SELECT COUNT(*) as count FROM variables")
        
        print(f"  Battery Groups: {battery_groups[0]['count']}")
        print(f"  Batteries: {batteries[0]['count']}")
        print(f"  Variables: {variables[0]['count']}")
    else:
        print("✗ Database connection failed")
        sys.exit(1)
