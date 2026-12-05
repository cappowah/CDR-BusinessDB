from base64 import b64decode
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from records.models import (
    BusinessDocument,
    CateringMenuItem,
    CateringOrder,
    CateringOrderItem,
    Customer,
    GiftCertificate,
    HolidayMenuItem,
    HolidayOrder,
    HolidayOrderItem,
    HolidayStoreGood,
    Inventory,
    InventoryTransaction,
)
from records.services import (
    adjust_holiday_store_good,
    record_catering_transaction,
    record_order_transaction,
    redeem_giftcertificate,
)


class Command(BaseCommand):
    help = "Create fictional, repeatable sample data for the records application."

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            required=True,
            help="Existing Django username to attribute sample transactions to.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()

        try:
            user = User.objects.get(username=options["username"])
        except User.DoesNotExist:
            raise CommandError(
                f'User "{options["username"]}" does not exist. '
                "Create the user first, then run this command again."
            )

        today = timezone.localdate()
        pickup_datetime = timezone.now() + timedelta(days=30)
        pickup_date = today + timedelta(days=30)
        marker = "[SAMPLE DATA - repository demo]"

        # ---------------------------------------------------------
        # 1. Customers
        # ---------------------------------------------------------
        customer_one, _ = Customer.objects.get_or_create(
            full_name="Jordan Sample",
            defaults={
                "phone_number": "555-010-1001",
                "email": "jordan.sample@example.com",
                "notes": marker,
            },
        )

        customer_two, _ = Customer.objects.get_or_create(
            full_name="Taylor Example",
            defaults={
                "phone_number": "555-010-1002",
                "email": "taylor.example@example.com",
                "notes": marker,
            },
        )

        # ---------------------------------------------------------
        # 2. Gift certificate and sample redemption
        # ---------------------------------------------------------
        certificate, _ = GiftCertificate.objects.get_or_create(
            certificate_id="DEMO-GC-001",
            defaults={
                "assigned_name": "Sample Community Organization",
                "original_amount": Decimal("100.00"),
                "date_issued": today,
                "expiration_date": today + timedelta(days=365),
                "is_applicable": True,
                "notes": marker,
            },
        )

        redemption_note = f"{marker} Gift certificate demonstration"
        if not certificate.transactions.filter(
            notes=redemption_note
        ).exists():
            redeem_giftcertificate(
                certificate_id=certificate.pk,
                amount=Decimal("15.00"),
                user=user,
                notes=redemption_note,
            )

        # ---------------------------------------------------------
        # 3. Holiday menu and inventory
        # ---------------------------------------------------------
        ham, _ = HolidayMenuItem.objects.get_or_create(
            name="Sample Holiday Ham",
            defaults={
                "category": "ham",
                "description": "Fictional sample holiday menu item.",
                "holiday": "Christmas",
                "price": Decimal("59.99"),
                "is_active": True,
            },
        )

        turkey, _ = HolidayMenuItem.objects.get_or_create(
            name="Sample Holiday Turkey",
            defaults={
                "category": "turkey",
                "description": "Fictional sample holiday menu item.",
                "holiday": "Christmas",
                "price": Decimal("64.99"),
                "is_active": True,
            },
        )

        for product, starting_quantity in ((ham, 25), (turkey, 20)):
            inventory, _ = Inventory.objects.get_or_create(
                product=product,
                defaults={
                    "quantity_on_hand": starting_quantity,
                    "quantity_reserved": 0,
                },
            )

            inventory_note = f"{marker} Initial inventory"
            if not InventoryTransaction.objects.filter(
                product=product,
                notes=inventory_note,
            ).exists():
                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type="received",
                    quantity=starting_quantity,
                    processed_by=user,
                    notes=inventory_note,
                )

        # ---------------------------------------------------------
        # 4. Holiday order and payment
        # ---------------------------------------------------------
        holiday_order, _ = HolidayOrder.objects.get_or_create(
            customer=customer_one,
            special_instructions=f"{marker} Holiday order example",
            defaults={
                "pickup_date": pickup_datetime,
                "payment_method": "phone",
                "order_status": "pending",
                "created_by": user,
            },
        )

        HolidayOrderItem.objects.get_or_create(
            order=holiday_order,
            product=ham,
            defaults={
                "quantity": 1,
                "unit_price": ham.price,
            },
        )

        holiday_payment_note = f"{marker} Sample holiday payment"
        if not holiday_order.payments.filter(
            notes=holiday_payment_note
        ).exists():
            record_order_transaction(
                order_id=holiday_order.pk,
                transaction_type="payment",
                amount=Decimal("20.00"),
                user=user,
                notes=holiday_payment_note,
            )

        # ---------------------------------------------------------
        # 5. Holiday store goods and stock history
        # ---------------------------------------------------------
        chocolates, _ = HolidayStoreGood.objects.get_or_create(
            name="Sample Holiday Chocolates",
            defaults={
                "category": "Holiday Merchandise",
                "description": "Fictional sample retail item.",
                "quantity_in_stock": 0,
                "is_active": True,
            },
        )

        chocolate_adjustment_note = (
            f"{marker} Initial chocolate stock"
        )
        if not chocolates.adjustments.filter(
            notes=chocolate_adjustment_note
        ).exists():
            adjust_holiday_store_good(
                good_id=chocolates.pk,
                adjustment_type="received",
                quantity=40,
                user=user,
                notes=chocolate_adjustment_note,
            )

        # ---------------------------------------------------------
        # 6. Catering menu, order, and payment
        # ---------------------------------------------------------
        catering_item, _ = CateringMenuItem.objects.get_or_create(
            name="Sample Barbecue Catering Package",
            defaults={
                "description": "Fictional sample catering package.",
                "pricing_type": "per_person",
                "unit_price": Decimal("8.25"),
                "minimum_quantity": 4,
                "quantity_increment": 2,
                "is_active": True,
            },
        )

        catering_order, _ = CateringOrder.objects.get_or_create(
            customer=customer_two,
            pickup_date=pickup_date,
            pickup_time=time(12, 0),
            special_instructions=f"{marker} Catering order example",
            defaults={
                "order_status": "pending",
                "created_by": user,
            },
        )

        CateringOrderItem.objects.get_or_create(
            order=catering_order,
            product=catering_item,
            defaults={
                "quantity": 8,
                "unit_price": catering_item.unit_price,
            },
        )

        catering_payment_note = f"{marker} Sample catering payment"
        if not catering_order.payments.filter(
            notes=catering_payment_note
        ).exists():
            record_catering_transaction(
                order_id=catering_order.pk,
                transaction_type="payment",
                amount=Decimal("20.00"),
                user=user,
                notes=catering_payment_note,
            )

        # ---------------------------------------------------------
        # 7. Business document with a harmless sample PNG
        # ---------------------------------------------------------
        document_title = "Sample Business Record - Demo Only"

        if not BusinessDocument.objects.filter(
            title=document_title
        ).exists():
            # A tiny, valid 1x1 PNG. This is a placeholder, not a real
            # business document or customer record.
            sample_png = b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
                "/x8AAwMCAO+jXioAAAAASUVORK5CYII="
            )

            document = BusinessDocument(
                title=document_title,
                category="business",
                description=(
                    f"{marker} Placeholder upload used to demonstrate "
                    "the document listing and download workflow."
                ),
                uploaded_by=user,
            )
            document.file.save(
                "sample-business-record.png",
                ContentFile(sample_png),
                save=True,
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Sample data creation completed. "
                "Existing matching sample records were reused."
            )
        )
        self.stdout.write(
            "Created or checked: customers, gift certificate, holiday "
            "menu and inventory, holiday order, holiday store goods, "
            "catering menu and order, and a sample business document."
        )
        self.stdout.write(
            "All sample records are fictional and marked for demonstration."
        )
