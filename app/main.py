from collections.abc import Generator
from contextlib import asynccontextmanager

from app.schemas.orders import OrderCreateRequest, OrderResponse
from database import (
    create_business_order,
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


@app.post(
    "/businesses/{business_id}/orders",
    response_model=OrderResponse,
    status_code=201,
)
def place_business_order(
    business_id: int,
    payload: OrderCreateRequest,
    db=Depends(get_db),
):
  try:
    order = create_business_order(
        conn=db,
        business_id=business_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        notes=payload.notes,
        items=[item.model_dump() for item in payload.items],
    )
  except ValueError as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc

  if order is None:
    raise HTTPException(status_code=404, detail="Business not found")

  return order
