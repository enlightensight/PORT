import os
import asyncio
import sys
import uvicorn

async def init_database():
    """Initialize database tables if they don't exist."""
    try:
        from app.core.database import engine
        from sqlalchemy import text
        from pathlib import Path
        
        # Check both locations: local dev (project root) and Railway (backend root)
        init_dir = Path(__file__).parent.parent / "database" / "init"
        if not init_dir.exists():
            init_dir = Path(__file__).parent / "database" / "init"
        
        if not init_dir.exists():
            print("⚠️  Database init scripts not found, skipping...")
            return
        
        sql_files = sorted(init_dir.glob("*.sql"))
        async with engine.begin() as conn:
            for sql_file in sql_files:
                try:
                    sql = sql_file.read_text(encoding='utf-8')
                    await conn.execute(text(sql))
                    print(f"✓ {sql_file.name}")
                except Exception as e:
                    # Tables might already exist - continue
                    if "already exists" in str(e) or "duplicate" in str(e).lower():
                        print(f"⊘ {sql_file.name} (skipped - tables exist)")
                    else:
                        print(f"⚠️  {sql_file.name}: {e}")
        
        print("✅ Database ready")
    except Exception as e:
        print(f"⚠️  DB init warning: {e}")

if __name__ == "__main__":
    # Initialize database before starting server
    print("Initializing database...")
    asyncio.run(init_database())
    
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        log_level="info",
    )
