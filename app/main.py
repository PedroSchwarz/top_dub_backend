from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import http
from app.jobs.router import router as jobs_router
from app.rentals.router import router as rentals_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await http.close()


app = FastAPI(title="top_dub", description="Rank Dublin rentals and search Irish job boards", lifespan=lifespan)
app.include_router(rentals_router)
app.include_router(jobs_router)


@app.get("/health")
async def health():
    return {"ok": True}
