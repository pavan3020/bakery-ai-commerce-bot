from pydantic import BaseModel, Field

from enum import Enum
class OrderItemCreate(BaseModel):
  menu_item_id: int = Field(..., gt=0)
  quantity: int = Field(..., gt=0, le=50)


class OrderCreateRequest(BaseModel):
  customer_name: str = Field(..., min_length=1, max_length=100)
  customer_phone: str = Field(..., min_length=7, max_length=20)
  notes: str | None = Field(default=None, max_length=300)
  items: list[OrderItemCreate] = Field(..., min_length=1)


class OrderItemResponse(BaseModel):
  menu_item_id: int
  item_name: str
  unit_price: float
  quantity: int
  line_total: float


class OrderResponse(BaseModel):
  id: int
  order_code: str
  business_id: int
  customer_name: str
  customer_phone: str
  notes: str | None
  total_amount: float
  status: str
  items: list[OrderItemResponse]




class OrderStatus(str, Enum):
  PENDING = "PENDING"
  CONFIRMED = "CONFIRMED"
  PREPARING = "PREPARING"
  READY = "READY"
  COMPLETED = "COMPLETED"
  CANCELLED = "CANCELLED"


class OrderStatusUpdateRequest(BaseModel):
  status: OrderStatus
