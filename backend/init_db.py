"""
Database initialization script for Railway deployment.
Run once after PostgreSQL is provisioned to create all tables.

Usage:
    python -m backend.init_db
    or
    cd backend && python init_db.py
"""
import asyncio
import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from app.core.database import engine


async def init_database():
    """Run all SQL initialization scripts."""
    init_dir = Path(__file__).parent.parent / "database" / "init"
    
    if not init_dir.exists():
        print(f"ERROR: Init directory not found at {init_dir}")
        return False
    
    sql_files = sorted(init_dir.glob("*.sql"))
    
    if not sql_files:
        print("No SQL files found in database/init/")
        return False
    
    print(f"Found {len(sql_files)} initialization scripts")
    
    try:
        async with engine.begin() as conn:
            for sql_file in sql_files:
                print(f"Running {sql_file.name}...")
                sql = sql_file.read_text(encoding='utf-8')
                await conn.execute(text(sql))
                print(f"  ✓ {sql_file.name} completed")
        
        print("\n✅ Database initialization complete!")
        return True
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return False


if __name__ == "__main__":
    success = asyncio.run(init_database())
    sys.exit(0 if success else 1)
