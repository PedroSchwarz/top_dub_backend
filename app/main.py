from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import http
from app.jobs.router import router as jobs_router
from app.news.router import router as news_router
from app.places.router import router as places_router
from app.rentals.router import router as rentals_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await http.close()


app = FastAPI(
    title="top_dub",
    description="Rank Dublin rentals, search Irish job boards, read Irish news and find places to visit",
    lifespan=lifespan,
)
app.include_router(rentals_router)
app.include_router(jobs_router)
app.include_router(news_router)
app.include_router(places_router)


@app.get("/health")
async def health():
    return {"ok": True}
