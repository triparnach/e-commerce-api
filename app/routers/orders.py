"""Order history for the authenticated customer."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Order, User
from app.schemas import OrderLineRead, OrderRead

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("", response_model=list[OrderRead])
def list_my_orders(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OrderRead]:
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
    ).all()
    return [
        OrderRead(
            id=order.id,
            status=order.status,
            total_paise=order.total_paise,
            created_at=order.created_at,
            items=[
                OrderLineRead(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    unit_price_paise=item.unit_price_paise,
                    quantity=item.quantity,
                    line_total_paise=item.unit_price_paise * item.quantity,
                )
                for item in order.items
            ],
        )
        for order in orders
    ]
