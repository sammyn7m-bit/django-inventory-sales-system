from django.db import transaction
from django.core.exceptions import ValidationError

from inventory.models import Product, StockMovement


def validate_quantity(qty):
    """
    Validate stock quantities.

    Inventory quantities must be whole positive numbers.
    Boolean values and fractional quantities are rejected.
    """
    if isinstance(qty, bool):
        raise ValidationError(
            "Quantity must be a whole number."
        )

    if isinstance(qty, int):
        parsed = qty

    elif isinstance(qty, str):
        value = qty.strip()

        if not value.isdigit():
            raise ValidationError(
                "Quantity must be a valid whole number."
            )

        parsed = int(value)

    else:
        raise ValidationError(
            "Quantity must be a valid whole number."
        )

    if parsed <= 0:
        raise ValidationError(
            "Quantity must be greater than zero."
        )

    return parsed


@transaction.atomic
def add_stock(product, qty, note=""):
    qty = validate_quantity(qty)

    # Lock the product row to serialize stock operations
    # that follow the same locking strategy.
    product = Product.objects.select_for_update().get(
        pk=product.pk
    )

    return StockMovement.objects.create(
        product=product,
        movement_type=StockMovement.RECEIPT,
        qty_change=qty,
        note=note,
    )


@transaction.atomic
def sell_stock(product, qty, note=""):
    qty = validate_quantity(qty)

    # Lock the product before checking its available stock.
    product = Product.objects.select_for_update().get(
        pk=product.pk
    )

    if not product.is_active:
        raise ValidationError(
            "Inactive products cannot be sold."
        )

    current_stock = product.stock_on_hand

    if qty > current_stock:
        raise ValidationError(
            f"Insufficient stock. Available stock: {current_stock}."
        )

    return StockMovement.objects.create(
        product=product,
        movement_type=StockMovement.SALE,
        qty_change=-qty,
        note=note,
    )


@transaction.atomic
def adjust_stock(product, new_quantity, note):
    """
    Adjust inventory to match a verified physical count.
    """
    if not note.strip():
        raise ValidationError(
            "An adjustment reason is required."
        )

    if isinstance(new_quantity, bool):
        raise ValidationError(
            "Quantity must be a whole number."
        )

    if isinstance(new_quantity, str):
        value = new_quantity.strip()

        if not value.isdigit():
            raise ValidationError(
                "Quantity must be a valid whole number."
            )

        new_quantity = int(value)

    if not isinstance(new_quantity, int) or new_quantity < 0:
        raise ValidationError(
            "Physical stock cannot be negative."
        )

    product = Product.objects.select_for_update().get(
        pk=product.pk
    )

    current_stock = product.stock_on_hand

    difference = new_quantity - current_stock

    if difference == 0:
        return None

    return StockMovement.objects.create(
        product=product,
        movement_type=StockMovement.ADJUSTMENT,
        qty_change=difference,
        note=note,
    )
