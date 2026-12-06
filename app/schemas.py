"""Request and response models used by the API."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class UserRead(ORMModel):
    id: int
    email: str
    is_admin: bool
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price_paise: int = Field(
        gt=0, description="Price in paise. For example, ₹19.99 is 1999."
    )
    stock: int = Field(default=0, ge=0)

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Product name cannot be blank.")
        return name


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price_paise: int | None = Field(default=None, gt=0)
    stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductRead(ORMModel):
    id: int
    name: str
    description: str | None
    price_paise: int
    stock: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CartItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=100)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=100)


class CartLineRead(BaseModel):
    product_id: int
    product_name: str
    unit_price_paise: int
    quantity: int
    line_total_paise: int
    available_stock: int


class CartRead(BaseModel):
    items: list[CartLineRead]
    total_paise: int


class OrderLineRead(BaseModel):
    product_id: int
    product_name: str
    unit_price_paise: int
    quantity: int
    line_total_paise: int


class OrderRead(BaseModel):
    id: int
    status: str
    total_paise: int
    created_at: datetime
    items: list[OrderLineRead]


class CheckoutPaymentLinkRead(BaseModel):
    order_id: int
    payment_link_id: str
    checkout_url: str
    amount_paise: int
    currency: str
    expires_at: int
