from app.models.user import Role, User, Address
from app.models.catalog import Category, Product, ProductVariant, ProductImage
from app.models.commerce import Cart, CartItem, Order, OrderItem, Payment, InventoryMovement
from app.models.intelligence import (
    ReturnRequest,
    ReturnItem,
    ImportBatch,
    SalesAggregate,
    ForecastRun,
    ForecastResult,
    ReturnPrediction,
    InventoryRecommendation,
)
from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.competitor import CompetitorListing
from app.models.dashboard import SavedDashboard
from app.models.phase5 import (
    CustomerEvent,
    PriceChangeLog,
    ShoppingConversation,
    ShoppingMessage,
    MarketingCampaign,
)

__all__ = [
    "Role",
    "User",
    "Address",
    "Category",
    "Product",
    "ProductVariant",
    "ProductImage",
    "Cart",
    "CartItem",
    "Order",
    "OrderItem",
    "Payment",
    "InventoryMovement",
    "ReturnRequest",
    "ReturnItem",
    "ImportBatch",
    "SalesAggregate",
    "ForecastRun",
    "ForecastResult",
    "ReturnPrediction",
    "InventoryRecommendation",
    "AssistantConversation",
    "AssistantMessage",
    "CompetitorListing",
    "SavedDashboard",
    "CustomerEvent",
    "PriceChangeLog",
    "ShoppingConversation",
    "ShoppingMessage",
    "MarketingCampaign",
]
