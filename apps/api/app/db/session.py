from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker,AsyncSession
from app.core.config import settings
engine=create_async_engine(settings.database_url,pool_pre_ping=True,pool_recycle=1800)
SessionLocal=async_sessionmaker(engine,expire_on_commit=False,class_=AsyncSession)
async def get_db():
    async with SessionLocal() as s:
        try: yield s
        finally: await s.close()
