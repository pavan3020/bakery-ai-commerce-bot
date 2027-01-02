from collections.abc import Generator
from contextlib import asynccontextmanager
from database import (
    fetch_business_menu,
    get_connection,
    init_db,
    seed_sample_businesses_and_menus,
)
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel


@asynccontextmanager
async def lifespan(app: FastAPI):
  init_db()
  seed_sample_businesses_and_menus()
  yield


app = FastAPI(
    title="AI-Powered Food Commerce Platform",
    description="Backend API for AI-powered food businesses",
    version="1.0.0",
    lifespan=lifespan,
)


def get_db() -> Generator:
  conn = get_connection()
  try:
    yield conn
  finally:
    conn.close()


class HealthResponse(BaseModel):
  status: str
  service: str


class MenuItemResponse(BaseModel):
  id: int
  name: str
  price: float
  category: str


@app.get("/health", response_model=HealthResponse)
def health_check():
  return HealthResponse(status="healthy", service="food-commerce-backend")


@app.get(
    "/businesses/{business_id}/menu",
    response_model=list[MenuItemResponse],
)
def get_business_menu(business_id: int, db=Depends(get_db)):
  menu = fetch_business_menu(db, business_id)
  if menu is None:
    raise HTTPException(status_code=404, detail="Business not found")
  return menu
