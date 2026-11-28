from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str
    image_url: str
    model_config = {"from_attributes": True}


class ProductImageOut(BaseModel):
    id: int
    url: str
    alt_text: str
    sort_order: int
    model_config = {"from_attributes": True}


class ProductVariantOut(BaseModel):
    id: int
    sku: str
    size: str
    color: str
    price_delta: Decimal
    stock_quantity: int
    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    id: int
    category_id: int
    category_name: str = ""
    category_slug: str = ""
    name: str
    slug: str
    sku: str
    description: str
    specifications: str
    price: Decimal
    compare_at_price: Optional[Decimal] = None
    stock_quantity: int
    reorder_point: int
    lead_time_days: int
    safety_stock: int
    inbound_stock: int
    is_active: bool
    is_featured: bool
    is_demo_data: bool
    images: List[ProductImageOut] = []
    variants: List[ProductVariantOut] = []


class ProductListResponse(BaseModel):
    items: List[ProductOut]
    total: int
    page: int
    page_size: int


class ProductCreate(BaseModel):
    category_id: int
    name: str = Field(min_length=2, max_length=200)
    sku: str = Field(min_length=2, max_length=64)
    description: str = ""
    specifications: str = ""
    price: Decimal = Field(gt=0)
    compare_at_price: Optional[Decimal] = None
    cost_price: Decimal = Field(ge=0, default=Decimal("0.00"))
    stock_quantity: int = Field(ge=0, default=0)
    reorder_point: int = Field(ge=0, default=15)
    lead_time_days: int = Field(ge=1, default=7)
    safety_stock: int = Field(ge=0, default=10)
    inbound_stock: int = Field(ge=0, default=0)
    is_active: bool = True
    is_featured: bool = False
    image_url: str = ""


class ProductUpdate(BaseModel):
    category_id: Optional[int] = None
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    specifications: Optional[str] = None
    price: Optional[Decimal] = Field(default=None, gt=0)
    compare_at_price: Optional[Decimal] = None
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    reorder_point: Optional[int] = Field(default=None, ge=0)
    lead_time_days: Optional[int] = Field(default=None, ge=1)
    safety_stock: Optional[int] = Field(default=None, ge=0)
    inbound_stock: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None
    is_featured: Optional[bool] = None
