from collections import defaultdict
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from decimal import Decimal
from django.utils import timezone

from .models import (
    HolidayOrder,
    HolidayStoreGood,
    HolidayStoreGoodAdjustment,
    Inventory,
    InventoryTransaction,
    OrderPayment,
    GiftCertificate,
    GiftCertificateTransaction,
    CateringOrder,
    CateringPayment,
    Inventory,
    InventoryTransaction,
)

"""
Order status handler for the Django dashboard
"""

@transaction.atomic
def update_order_status(order_id, new_status, user):
    order = (
        HolidayOrder.objects
        .select_for_update()
        .get(pk=order_id)
    )

    old_status = order.order_status

    if old_status == new_status:
        return order

    allowed_transitions = {
        "pending": ["confirmed", "canceled"],
        "confirmed": ["ready", "canceled"],
        "ready": ["completed", "canceled"],
        "completed": [],
        "canceled": [],
    }

    if new_status not in allowed_transitions.get(old_status, []):
        raise ValidationError(
            f"Cannot change an order from {old_status} to {new_status}."
        )

    required_quantities = defaultdict(int)

    for item in order.items.all():
        required_quantities[item.product_id] += item.quantity

    inventories = list(
        Inventory.objects
        .select_for_update()
        .filter(product_id__in=required_quantities)
        .order_by("pk")
    )

    inventory_by_product = {
        inventory.product_id: inventory
        for inventory in inventories
    }

    # Confirm order: reserve inventory
    if new_status == "confirmed":

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product.get(product_id)

            if inventory is None:
                raise ValidationError(
                    f"Inventory has not been created for Product ID: {product_id}."
                )

            if inventory.quantity_available < quantity:
                raise ValidationError(
                    f"Not enough inventory for {inventory.product.name}. "
                    f"Available: {inventory.quantity_available}; "
                    f"Requested: {quantity}"
                )

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product[product_id]
            inventory.quantity_reserved += quantity
            inventory.save(
                update_fields=["quantity_reserved", "updated_at"]
            )

            InventoryTransaction.objects.create(
                product_id=product_id,
                order=order,
                transaction_type="reserved",
                quantity=quantity,
                processed_by=user,
                notes=f"Reserved for order {order.order_number}"
            )

    # Cancel confirmed or ready order: release inventory
    elif new_status == "canceled" and old_status in ["confirmed", "ready"]:

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product.get(product_id)

            if inventory is None or inventory.quantity_reserved < quantity:
                raise ValidationError(
                    "Inventory reservation is inconsistent. "
                    "The order cannot be canceled automatically."
                )

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product[product_id]
            inventory.quantity_reserved -= quantity
            inventory.save(
                update_fields=["quantity_reserved", "updated_at"]
            )

            InventoryTransaction.objects.create(
                product_id=product_id,
                order=order,
                transaction_type="released",
                quantity=quantity,
                processed_by=user,
                notes=f"Released reservation for order {order.order_number}"
            )

    # Complete order: reduce physical inventory
    elif new_status == "completed":

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product.get(product_id)

            if (
                inventory is None
                or inventory.quantity_reserved < quantity
                or inventory.quantity_on_hand < quantity
            ):
                raise ValidationError(
                    "Inventory reservation is inconsistent. "
                    "The order cannot be fulfilled automatically."
                )

        for product_id, quantity in required_quantities.items():
            inventory = inventory_by_product[product_id]
            inventory.quantity_reserved -= quantity
            inventory.quantity_on_hand -= quantity
            inventory.save(
                update_fields=[
                    "quantity_reserved",
                    "quantity_on_hand",
                    "updated_at"
                ]
            )

            InventoryTransaction.objects.create(
                product_id=product_id,
                order=order,
                transaction_type="fulfilled",
                quantity=quantity,
                processed_by=user,
                notes=f"Fulfilled order {order.order_number}"
            )

    order.order_status = new_status
    order.save(update_fields=["order_status"])

    return order

"""
Transaction handler for: HOLIDAY ORDERS
"""

@transaction.atomic
def record_order_transaction(
    order_id,
    transaction_type,
    amount,
    user,
    notes=""
):
    order = HolidayOrder.objects.select_for_update().get(
        pk=order_id
    )

    amount = Decimal(str(amount)).quantize(Decimal("0.01"))

    if amount <= Decimal("0.00"):
        raise ValidationError("Transaction amount must be greater than zero.")

    if order.order_status == "canceled" and transaction_type == "payment":
        raise ValidationError("Cannot accept payment for a canceled order.")

    payments = order.payments.all()

    total_payments = sum(
        (
            payment.amount
            for payment in payments
            if payment.transaction_type == "payment"
        ),
        Decimal("0.00")
    )

    total_refunds = sum(
        (
            payment.amount
            for payment in payments
            if payment.transaction_type == "refund"
        ),
        Decimal("0.00")
    )

    net_paid = total_payments - total_refunds

    if transaction_type == "payment":
        remaining = order.order_total - net_paid

        if amount > remaining:
            raise ValidationError(
                f"Payment exceeds the remaining balance of ${remaining}."
            )

    elif transaction_type == "refund":
        if amount > net_paid:
            raise ValidationError(
                f"Refund exceeds the available paid balance of ${net_paid}."
            )

    else:
        raise ValidationError("Invalid transaction type.")

    transaction_record = OrderPayment.objects.create(
        order=order,
        transaction_type=transaction_type,
        amount=amount,
        processed_by=user,
        notes=notes,
    )

    if transaction_type == "payment":
        net_paid += amount
    else:
        net_paid -= amount

    order.amount_paid = net_paid

    if net_paid == order.order_total:
        order.payment_status = "paid"
    elif net_paid > Decimal("0.00"):
        order.payment_status = "partial"
    elif total_payments > total_refunds:
        order.payment_status = "unpaid"
    elif total_payments > Decimal("0.00"):
        order.payment_status = "refunded"
    else:
        order.payment_status = "unpaid"

    order.save(
        update_fields=["amount_paid", "payment_status"]
    )

    return transaction_record

"""
Gift certificate handler
"""
@transaction.atomic
def redeem_giftcertificate(certificate_id, amount, user, notes=""):

    certificate = (
        GiftCertificate.objects.select_for_update()
        .get(pk=certificate_id)
    )

    amount = Decimal(str(amount)).quantize(
        Decimal("0.01")
    )

    if amount <= Decimal("0.00"):
        raise ValidationError(
            "Redemption amount must be greater than zero."
        )

    if not certificate.is_applicable:
        raise ValidationError(
            "This gift certificate is not currently active."
        )

    if (
        certificate.expiration_date
        and certificate.expiration_date < timezone.localdate()
    ):
        raise ValidationError(
            "This gift certificate has expired."
        )
    current_balance = certificate.remaining_balance
    if amount > current_balance:
        raise ValidationError(
            f"Redemption exceeds the remaining balance "
            f"of ${current_balance}."
        )
    redemption = GiftCertificateTransaction.objects.create(
        certificate=certificate,
        amount=amount,
        processed_by=user,
        notes=notes,
    )

    return redemption

"""
Stock adjustment service for holiday goods
"""
@transaction.atomic
def adjust_holiday_store_good(
    good_id,
    adjustment_type,
    quantity,
    user,
    notes="",
):
    good = (
        HolidayStoreGood.objects
        .select_for_update()
        .get(pk=good_id)
    )

    quantity = int(quantity)

    if quantity <= 0:
        raise ValidationError(
            "Adjustment quantity must be greater than zero."
        )

    increases = [
        "received",
        "correction_increase",
    ]

    decreases = [
        "damaged",
        "correction_decrease",
    ]

    if adjustment_type in increases:
        good.quantity_in_stock += quantity

    elif adjustment_type in decreases:
        if quantity > good.quantity_in_stock:
            raise ValidationError(
                "Adjustment exceeds the available stock."
            )

        good.quantity_in_stock -= quantity

    else:
        raise ValidationError(
            "Invalid inventory adjustment type."
        )

    good.save(update_fields=["quantity_in_stock", "updated_at"])

    adjustment = HolidayStoreGoodAdjustment.objects.create(
        good=good,
        adjustment_type=adjustment_type,
        quantity=quantity,
        processed_by=user,
        notes=notes,
    )

    return adjustment

"""
Transaction handler for: CATERING ORDERS
"""
@transaction.atomic
def record_catering_transaction(
    order_id,
    transaction_type,
    amount,
    user,
    notes="",
):
    order = (
        CateringOrder.objects
        .select_for_update()
        .get(pk=order_id)
    )

    amount = Decimal(str(amount)).quantize(
        Decimal("0.01")
    )

    if amount <= Decimal("0.00"):
        raise ValidationError(
            "Transaction amount must be greater than zero."
        )

    if transaction_type not in ["payment", "refund"]:
        raise ValidationError(
            "Invalid transaction type."
        )

    if order.order_status == "canceled":
        raise ValidationError(
            "Cannot process transactions on a canceled order."
        )

    total_paid = (
        order.payments.filter(
            transaction_type="payment"
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    total_refunded = (
        order.payments.filter(
            transaction_type="refund"
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    net_paid = total_paid - total_refunded

    if transaction_type == "payment":
        remaining = order.order_total - net_paid

        if amount > remaining:
            raise ValidationError(
                f"Payment exceeds the remaining balance "
                f"of ${remaining}."
            )

    elif transaction_type == "refund":
        if amount > net_paid:
            raise ValidationError(
                f"Refund exceeds the amount paid "
                f"of ${net_paid}."
            )

    record = CateringPayment.objects.create(
        order=order,
        transaction_type=transaction_type,
        amount=amount,
        processed_by=user,
        notes=notes,
    )

    updated_net_paid = net_paid

    if transaction_type == "payment":
        updated_net_paid += amount
    else:
        updated_net_paid -= amount

    order.amount_paid = updated_net_paid

    if updated_net_paid == Decimal("0.00") and total_refunded > Decimal("0.00") or (
        transaction_type == "refund"
        and updated_net_paid == Decimal("0.00")
    ):
        order.payment_status = "refunded"
    elif updated_net_paid >= order.order_total:
        order.payment_status = "paid"
    elif updated_net_paid > Decimal("0.00"):
        order.payment_status = "partial"
    else:
        order.payment_status = "unpaid"

    order.save(
        update_fields=["amount_paid", "payment_status"]
    )

    return record

@transaction.atomic
def update_catering_order_status(order_id, new_status, user):
    order = (
        CateringOrder.objects
        .select_for_update()
        .get(pk=order_id)
    )
    allowed_transitions = {
        "pending": ["confirmed", "canceled"],
        "confirmed": ["preparing", "canceled"],
        "preparing": ["ready", "canceled"],
        "ready": ["completed", "canceled"],
        "completed": [],
        "canceled": [],
    }
    if new_status not in allowed_transitions:
        raise ValidationError("Invalid order status.")
    if new_status not in allowed_transitions[order.order_status]:
        raise ValidationError(
            f"Cannot change order status from "
            f"{order.get_order_status_display()} to "
            f"{dict(CateringOrder.ORDER_STATUSES).get(new_status)}"
        )
    order.order_status = new_status
    order.save(update_fields=["order_status"])

    return order

@transaction.atomic
def adjust_inventory(
    product_id,
    transaction_type,
    quantity,
    user,
    notes=""
):
    inventory = (
        Inventory.objects
        .select_for_update()
        .get(product_id=product_id)
    )

    quantity = int(quantity)

    if quantity <= 0:
        raise ValidationError(
            "Adjustment quantity must be greater than zero."
        )

    if transaction_type not in [
        "received",
        "increase",
        "decrease",
        "damaged",
    ]:
        raise ValidationError("Invalid inventory transaction type.")

    if transaction_type in ["decrease", "damaged"]:
        if quantity > inventory.quantity_available:
            raise ValidationError(
                f"Cannot remove {quantity} units. "
                f"Only {inventory.quantity_available} units are available."
            )

        inventory.quantity_on_hand -= quantity

    elif transaction_type in ["received", "increase"]:
        inventory.quantity_on_hand += quantity

    inventory.save(
        update_fields=["quantity_on_hand", "updated_at"]
    )

    transaction_record = InventoryTransaction.objects.create(
        product_id=product_id,
        transaction_type=transaction_type,
        quantity=quantity,
        processed_by=user,
        notes=notes,
    )

    return transaction_record
