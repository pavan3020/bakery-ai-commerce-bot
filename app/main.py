from collections.abc import Generator
from contextlib import asynccontextmanager
from database import fetch_business_orders, update_business_order_status
from app.schemas.orders import OrderCreateRequest, OrderResponse,OrderStatus, OrderStatusUpdateRequest,ChatOrderRequest, ChatOrderResponse
from app.services.ai_order_service import extract_order_from_message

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


@app.get(
    "/businesses/{business_id}/orders",
    response_model=list[OrderResponse],
)
def list_business_orders(
    business_id: int,
    status: OrderStatus | None = None,
    db=Depends(get_db),
):
  orders = fetch_business_orders(
      conn=db,
      business_id=business_id,
      status=status.value if status else None,
  )
  if orders is None:
    raise HTTPException(status_code=404, detail="Business not found")
  return orders


@app.patch(
    "/businesses/{business_id}/orders/{order_code}/status",
    response_model=OrderResponse,
)
def change_business_order_status(
    business_id: int,
    order_code: str,
    payload: OrderStatusUpdateRequest,
    db=Depends(get_db),
):
  try:
    updated_order = update_business_order_status(
        conn=db,
        business_id=business_id,
        order_code=order_code,
        new_status=payload.status.value,
    )
  except ValueError as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc

  if updated_order is None:
    raise HTTPException(status_code=404, detail="Order not found for business")

  return updated_order

@app.post(
    "/businesses/{business_id}/chat-order",
    response_model=ChatOrderResponse,
)
def place_business_chat_order(
    business_id: int,
    payload: ChatOrderRequest,
    db=Depends(get_db),
):
  menu = fetch_business_menu(db, business_id)
  if menu is None:
    raise HTTPException(status_code=404, detail="Business not found")

  try:
    extraction = extract_order_from_message(
        message=payload.message,
        menu_items=menu,
    )
  except RuntimeError as exc:
    raise HTTPException(status_code=503, detail=str(exc)) from exc

  if extraction.clarification_needed or not extraction.items:
    return ChatOrderResponse(
        clarification_needed=True,
        assistant_reply=extraction.assistant_reply,
        order=None,
    )

  try:
    created_order = create_business_order(
        conn=db,
        business_id=business_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        notes=extraction.notes,
        items=[item.model_dump() for item in extraction.items],
    )
  except ValueError as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc

  return ChatOrderResponse(
      clarification_needed=False,
      assistant_reply=extraction.assistant_reply,
      order=created_order,
  )
