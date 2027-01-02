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


class AIChatOrderExtraction(BaseModel):
  items: list[OrderItemCreate] = Field(
      default_factory=list,
      description="Matched menu items and quantities from the provided menu",
  )
  notes: str | None = Field(
      default=None,
      description="Special instructions like message on cake or spice level",
  )
  clarification_needed: bool = Field(
      description=(
          "True if user only asked a question, message is ambiguous, or"
          " requested items are not on the menu"
      )
  )
  assistant_reply: str = Field(
      description=(
          "Friendly, concise confirmation or clarification message to the"
          " customer"
      )
  )


class ChatOrderRequest(BaseModel):
  customer_name: str = Field(..., min_length=1, max_length=100)
  customer_phone: str = Field(..., min_length=7, max_length=20)
  message: str = Field(..., min_length=1, max_length=1000)


class ChatOrderResponse(BaseModel):
  clarification_needed: bool
  assistant_reply: str
  order: OrderResponse | None = None
