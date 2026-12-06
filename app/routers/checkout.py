"""Razorpay hosted Payment Links and signed webhook processing."""

import hashlib
import hmac
import json
import time

import razorpay
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import CartItem, Order, OrderItem, PaymentEvent, Product, User
from app.schemas import CheckoutPaymentLinkRead

router = APIRouter(prefix="/checkout", tags=["Checkout and payments"])
PAYMENT_LINK_LIFETIME_SECONDS = 30 * 60


def _get_razorpay_client() -> razorpay.Client:
    key_id = settings.razorpay_key_id
    key_secret = settings.razorpay_key_secret
    if (
        not key_id.startswith("rzp_test_")
        or "replace_me" in key_id.lower()
        or not key_secret
        or "replace_me" in key_secret.lower()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Add Razorpay test-mode credentials to your private .env file first.",
        )
    return razorpay.Client(auth=(key_id, key_secret))


def _valid_signature(body: bytes, signature: str, secret: str) -> bool:
    if len(signature) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in signature
    ):
        return False
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


@router.post("/session", response_model=CheckoutPaymentLinkRead)
def create_checkout_session(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> CheckoutPaymentLinkRead:
    client = _get_razorpay_client()
    cart_items = db.scalars(
        select(CartItem)
        .options(joinedload(CartItem.product))
        .where(CartItem.user_id == current_user.id)
        .order_by(CartItem.id)
    ).all()
    if not cart_items:
        raise HTTPException(status_code=400, detail="Your cart is empty.")

    for item in cart_items:
        if not item.product.is_active:
            raise HTTPException(
                status_code=409,
                detail=f"{item.product.name} is no longer available. Remove it from your cart.",
            )
        if item.quantity > item.product.stock:
            raise HTTPException(
                status_code=409,
                detail=f"Only {item.product.stock} of {item.product.name} remain in stock.",
            )

    total_paise = sum(item.product.price_paise * item.quantity for item in cart_items)
    if total_paise < 100:
        raise HTTPException(status_code=400, detail="The minimum Razorpay payment is ₹1.00.")

    order = Order(user_id=current_user.id, total_paise=total_paise, status="pending")
    db.add(order)
    db.flush()

    for item in cart_items:
        product = item.product
        product.stock -= item.quantity  # Reserve stock until the link is paid or expires.
        order.items.append(
            OrderItem(
                product_id=product.id,
                product_name=product.name,
                unit_price_paise=product.price_paise,
                quantity=item.quantity,
            )
        )
        db.delete(item)

    expires_at = int(time.time()) + PAYMENT_LINK_LIFETIME_SECONDS
    payment_link = None
    try:
        payment_link = client.payment_link.create(
            {
                "amount": total_paise,
                "currency": settings.razorpay_currency,
                "accept_partial": False,
                "expire_by": expires_at,
                "reference_id": f"ecommerce-{order.id}",
                "description": f"E-Commerce API order #{order.id}",
                "notify": {"sms": False, "email": False},
                "reminder_enable": False,
                "notes": {
                    "local_order_id": str(order.id),
                    "user_id": str(current_user.id),
                },
            }
        )
    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Razorpay could not create a payment link. Your cart and reserved stock were restored.",
        ) from error

    payment_link_id = payment_link.get("id") if isinstance(payment_link, dict) else None
    checkout_url = payment_link.get("short_url") if isinstance(payment_link, dict) else None
    if not payment_link_id or not checkout_url:
        db.rollback()
        if payment_link_id:
            try:
                client.payment_link.cancel(payment_link_id)
            except Exception:
                pass
        raise HTTPException(status_code=502, detail="Razorpay returned an incomplete payment link.")

    order.razorpay_payment_link_id = payment_link_id
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            client.payment_link.cancel(payment_link_id)
        except Exception:
            pass
        raise

    return CheckoutPaymentLinkRead(
        order_id=order.id,
        payment_link_id=payment_link_id,
        checkout_url=checkout_url,
        amount_paise=total_paise,
        currency=settings.razorpay_currency,
        expires_at=expires_at,
    )


@router.post("/webhook", include_in_schema=False)
async def razorpay_webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    event_id_header: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    webhook_secret = settings.razorpay_webhook_secret
    if not webhook_secret or "replace_me" in webhook_secret.lower():
        raise HTTPException(
            status_code=503,
            detail="Set RAZORPAY_WEBHOOK_SECRET before enabling webhooks.",
        )
    if not signature:
        raise HTTPException(status_code=400, detail="X-Razorpay-Signature header is required.")

    body = await request.body()
    if not _valid_signature(body, signature, webhook_secret):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook signature.")
    try:
        event = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook JSON.") from error
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook payload.")

    event_type = event.get("event", "unknown")
    stable_event_id = event_id_header or hashlib.sha256(body).hexdigest()
    if db.get(PaymentEvent, stable_event_id) is not None:
        return {"received": True}

    payload_data = event.get("payload")
    if not isinstance(payload_data, dict):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook payload.")
    payment_link_data = payload_data.get("payment_link")
    link_entity = (
        payment_link_data.get("entity") if isinstance(payment_link_data, dict) else None
    )
    handled_events = {
        "payment_link.paid",
        "payment_link.expired",
        "payment_link.cancelled",
    }
    if event_type in handled_events:
        if not isinstance(link_entity, dict):
            raise HTTPException(status_code=400, detail="Payment link details are missing.")
        remote_link_id = link_entity.get("id")
        order = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.razorpay_payment_link_id == remote_link_id)
        )
        if order is None:
            # A server error asks Razorpay to retry if the local transaction is not visible yet.
            raise HTTPException(
                status_code=500,
                detail="Order is not ready; Razorpay should retry this event.",
            )

        if event_type == "payment_link.paid" and order.status == "pending":
            payment_is_exact = (
                link_entity.get("status") == "paid"
                and link_entity.get("amount") == order.total_paise
                and link_entity.get("amount_paid") == order.total_paise
                and link_entity.get("currency", "").upper() == settings.razorpay_currency
            )
            order.status = "paid" if payment_is_exact else "payment_review"
        elif (
            event_type in {"payment_link.expired", "payment_link.cancelled"}
            and order.status == "pending"
        ):
            for order_item in order.items:
                product = db.get(Product, order_item.product_id)
                if product is not None:
                    product.stock += order_item.quantity
            order.status = "canceled"

    db.add(PaymentEvent(event_id=stable_event_id, event_type=event_type))
    db.commit()
    return {"received": True}
