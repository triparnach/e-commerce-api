"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # Import models before creating the database tables.
from app.database import Base, engine
from app.routers import auth, cart, checkout, orders, products


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="E-Commerce API",
    version="1.0.0",
    description=(
        "An e-commerce REST API for customer accounts, searchable products, "
        "inventory-managed carts and orders, and Razorpay hosted payments "
        "verified through signed webhooks."
    ),
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(cart.router)
app.include_router(checkout.router)
app.include_router(orders.router)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
