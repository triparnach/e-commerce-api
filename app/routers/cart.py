"""Authenticated shopping-cart endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user
from app.models import CartItem, Product, User
from app.schemas import CartItemCreate, CartItemUpdate, CartLineRead, CartRead

router = APIRouter(prefix="/cart", tags=["Shopping cart"])


def _require_sellable_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


def _build_cart(db: Session, user_id: int) -> CartRead:
    cart_items = db.scalars(
        select(CartItem)
        .options(joinedload(CartItem.product))
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.id)
    ).all()
    lines = [
        CartLineRead(
            product_id=item.product.id,
            product_name=item.product.name,
            unit_price_paise=item.product.price_paise,
            quantity=item.quantity,
            line_total_paise=item.product.price_paise * item.quantity,
            available_stock=item.product.stock,
        )
        for item in cart_items
        if item.product.is_active
    ]
    return CartRead(items=lines, total_paise=sum(line.line_total_paise for line in lines))


@router.get("", response_model=CartRead)
def get_cart(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> CartRead:
    return _build_cart(db, current_user.id)


@router.post("/items", response_model=CartRead, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CartRead:
    product = _require_sellable_product(db, payload.product_id)
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == current_user.id,
            CartItem.product_id == payload.product_id,
        )
    )
    new_quantity = payload.quantity + (item.quantity if item else 0)
    if new_quantity > product.stock:
        raise HTTPException(
            status_code=409,
            detail=f"Only {product.stock} of this product are currently in stock.",
        )

    if item:
        item.quantity = new_quantity
    else:
        db.add(
            CartItem(
                user_id=current_user.id,
                product_id=product.id,
                quantity=payload.quantity,
            )
        )
    db.commit()
    return _build_cart(db, current_user.id)


@router.patch("/items/{product_id}", response_model=CartRead)
def update_cart_item(
    product_id: int,
    payload: CartItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CartRead:
    product = _require_sellable_product(db, product_id)
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == current_user.id,
            CartItem.product_id == product_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="This product is not in your cart.")
    if payload.quantity > product.stock:
        raise HTTPException(
            status_code=409,
            detail=f"Only {product.stock} of this product are currently in stock.",
        )
    item.quantity = payload.quantity
    db.commit()
    return _build_cart(db, current_user.id)


@router.delete("/items/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_cart_item(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == current_user.id,
            CartItem.product_id == product_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="This product is not in your cart.")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
