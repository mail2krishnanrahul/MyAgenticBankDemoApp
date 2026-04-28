from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    from starlette.exceptions import HTTPException as StarletteHTTPException
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except StarletteHTTPException:
            # HTTPExceptions are intentional flow control — rollback silently and let them propagate
            try:
                await session.rollback()
            except Exception:
                pass
            raise
        except Exception:
            try:
                await session.rollback()
            except Exception:
                pass
            raise
        finally:
            await session.close()


async def init_db():
    from app.models import customer, loan_application, decision_trace, policy, governance, workflow  # noqa
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
