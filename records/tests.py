
from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from .forms import CateringOrderItemForm, BusinessDocumentForm
from .models import (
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
)
from .services import (
    adjust_holiday_store_good,
    adjust_inventory,
    record_catering_transaction,
    record_order_transaction,
    redeem_giftcertificate,
    update_catering_order_status,
    update_order_status,
)


User = get_user_model()


class RecordsServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testemployee",
            password="TestPassword123!"
        )

        self.customer = Customer.objects.create(
            full_name="Test Customer",
            phone_number="555-010-1234",
            email="test@example.com",
        )

        # Gift certificate
        self.certificate = GiftCertificate.objects.create(
            certificate_id="TEST-GC-001",
            assigned_name="Test Customer",
            original_amount=Decimal("100.00"),
            date_issued=timezone.localdate(),
            expiration_date=timezone.localdate() + timedelta(days=30),
            is_applicable=True,
        )

        # Holiday menu item and inventory
        self.holiday_product = HolidayMenuItem.objects.create(
            name="Test Holiday Ham",
            category="ham",
            holiday="Christmas",
            price=Decimal("25.00"),
            is_active=True,
        )

        self.inventory = Inventory.objects.create(
            product=self.holiday_product,
            quantity_on_hand=10,
            quantity_reserved=0,
        )

        # Holiday order
        self.holiday_order = HolidayOrder.objects.create(
            customer=self.customer,
            pickup_date=timezone.now() + timedelta(days=7),
            payment_method="phone",
            created_by=self.user,
        )

        HolidayOrderItem.objects.create(
            order=self.holiday_order,
            product=self.holiday_product,
            quantity=2,
            unit_price=Decimal("25.00"),
        )

        # Holiday store good
        self.store_good = HolidayStoreGood.objects.create(
            name="Test Holiday Chocolates",
            category="Candy",
            quantity_in_stock=10,
        )

        # Catering menu item and order
        self.catering_product = CateringMenuItem.objects.create(
            name="Test Catering Package",
            pricing_type="per_person",
            unit_price=Decimal("8.25"),
            minimum_quantity=4,
            quantity_increment=2,
            is_active=True,
        )

        self.catering_order = CateringOrder.objects.create(
            customer=self.customer,
            pickup_date=timezone.localdate() + timedelta(days=7),
            pickup_time="12:00",
            created_by=self.user,
        )

        CateringOrderItem.objects.create(
            order=self.catering_order,
            product=self.catering_product,
            quantity=4,
            unit_price=Decimal("8.25"),
        )

    # Gift certificate tests

    def test_gift_certificate_redemption_succeeds(self):
        redeem_giftcertificate(
            certificate_id=self.certificate.pk,
            amount=Decimal("25.00"),
            user=self.user,
        )

        self.certificate.refresh_from_db()

        self.assertEqual(
            self.certificate.remaining_balance,
            Decimal("75.00"),
        )

    def test_gift_certificate_rejects_excessive_redemption(self):
        with self.assertRaises(ValidationError):
            redeem_giftcertificate(
                certificate_id=self.certificate.pk,
                amount=Decimal("150.00"),
                user=self.user,
            )

    def test_inactive_gift_certificate_cannot_be_redeemed(self):
        self.certificate.is_applicable = False
        self.certificate.save()

        with self.assertRaises(ValidationError):
            redeem_giftcertificate(
                certificate_id=self.certificate.pk,
                amount=Decimal("10.00"),
                user=self.user,
            )

    # Holiday order payment tests

    def test_holiday_order_payment_updates_balance(self):
        record_order_transaction(
            order_id=self.holiday_order.pk,
            transaction_type="payment",
            amount=Decimal("20.00"),
            user=self.user,
        )

        self.holiday_order.refresh_from_db()

        self.assertEqual(
            self.holiday_order.amount_paid,
            Decimal("20.00"),
        )
        self.assertEqual(self.holiday_order.payment_status, "partial")

    def test_holiday_order_rejects_overpayment(self):
        with self.assertRaises(ValidationError):
            record_order_transaction(
                order_id=self.holiday_order.pk,
                transaction_type="payment",
                amount=Decimal("100.00"),
                user=self.user,
            )

    # Holiday order inventory tests

    def test_confirming_order_reserves_inventory(self):
        update_order_status(
            order_id=self.holiday_order.pk,
            new_status="confirmed",
            user=self.user,
        )

        self.inventory.refresh_from_db()

        self.assertEqual(self.inventory.quantity_reserved, 2)
        self.assertEqual(self.inventory.quantity_available, 8)

    def test_completing_order_reduces_physical_inventory(self):
        update_order_status(
            self.holiday_order.pk,
            "confirmed",
            self.user,
        )
        update_order_status(
            self.holiday_order.pk,
            "ready",
            self.user,
        )
        update_order_status(
            self.holiday_order.pk,
            "completed",
            self.user,
        )

        self.inventory.refresh_from_db()

        self.assertEqual(self.inventory.quantity_on_hand, 8)
        self.assertEqual(self.inventory.quantity_reserved, 0)

    def test_cannot_confirm_order_without_enough_inventory(self):
        self.inventory.quantity_on_hand = 1
        self.inventory.save()

        with self.assertRaises(ValidationError):
            update_order_status(
                self.holiday_order.pk,
                "confirmed",
                self.user,
            )

    # Holiday store goods tests

    def test_receiving_store_goods_increases_stock(self):
        adjust_holiday_store_good(
            good_id=self.store_good.pk,
            adjustment_type="received",
            quantity=5,
            user=self.user,
        )

        self.store_good.refresh_from_db()

        self.assertEqual(self.store_good.quantity_in_stock, 15)

    def test_store_goods_cannot_be_reduced_below_zero(self):
        with self.assertRaises(ValidationError):
            adjust_holiday_store_good(
                good_id=self.store_good.pk,
                adjustment_type="damaged",
                quantity=20,
                user=self.user,
            )

    # Catering tests

    def test_catering_payment_updates_balance(self):
        record_catering_transaction(
            order_id=self.catering_order.pk,
            transaction_type="payment",
            amount=Decimal("10.00"),
            user=self.user,
        )

        self.catering_order.refresh_from_db()

        self.assertEqual(
            self.catering_order.amount_paid,
            Decimal("10.00"),
        )
        self.assertEqual(self.catering_order.payment_status, "partial")

    def test_catering_order_rejects_excessive_refund(self):
        with self.assertRaises(ValidationError):
            record_catering_transaction(
                order_id=self.catering_order.pk,
                transaction_type="refund",
                amount=Decimal("10.00"),
                user=self.user,
            )

    def test_catering_order_status_transition(self):
        update_catering_order_status(
            self.catering_order.pk,
            "confirmed",
            self.user,
        )

        self.catering_order.refresh_from_db()

        self.assertEqual(self.catering_order.order_status, "confirmed")

    def test_catering_order_rejects_invalid_status_transition(self):
        with self.assertRaises(ValidationError):
            update_catering_order_status(
                self.catering_order.pk,
                "completed",
                self.user,
            )

    # Inventory adjustment tests

    def test_inventory_adjustment_increases_stock(self):
        adjust_inventory(
            product_id=self.holiday_product.pk,
            transaction_type="received",
            quantity=5,
            user=self.user,
        )

        self.inventory.refresh_from_db()

        self.assertEqual(self.inventory.quantity_on_hand, 15)

    def test_inventory_cannot_be_reduced_below_available_stock(self):
        self.inventory.quantity_reserved = 4
        self.inventory.save()

        with self.assertRaises(ValidationError):
            adjust_inventory(
                product_id=self.holiday_product.pk,
                transaction_type="decrease",
                quantity=7,
                user=self.user,
            )


class RecordsFormAndPermissionTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="formtestuser",
            password="TestPassword123!"
        )

        self.customer = Customer.objects.create(
            full_name="Form Test Customer",
            phone_number="555-010-2222",
            email="formtest@example.com",
        )

        self.catering_product = CateringMenuItem.objects.create(
            name="Test Catering Package",
            pricing_type="per_person",
            unit_price=Decimal("8.25"),
            minimum_quantity=4,
            quantity_increment=2,
            is_active=True,
        )

    # Catering quantity validation

    def test_catering_accepts_valid_quantity(self):
        form = CateringOrderItemForm(data={
            "product": self.catering_product.pk,
            "quantity": 8,
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_catering_rejects_quantity_below_minimum(self):
        form = CateringOrderItemForm(data={
            "product": self.catering_product.pk,
            "quantity": 2,
        })

        self.assertFalse(form.is_valid())
        self.assertIn("quantity", form.errors)

    def test_catering_rejects_invalid_quantity_increment(self):
        form = CateringOrderItemForm(data={
            "product": self.catering_product.pk,
            "quantity": 5,
        })

        self.assertFalse(form.is_valid())
        self.assertIn("quantity", form.errors)

    # Business document validation

    def test_document_form_accepts_allowed_file_type(self):
        upload = SimpleUploadedFile(
            "sample.png",
            b"sample image content",
            content_type="image/png",
        )

        form = BusinessDocumentForm(data={
            "title": "Sample Test Document",
            "category": "business",
            "description": "Automated test document",
        }, files={
            "file": upload,
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_document_form_rejects_disallowed_extension(self):
        upload = SimpleUploadedFile(
            "sample.txt",
            b"This file should be rejected.",
            content_type="text/plain",
        )

        form = BusinessDocumentForm(data={
            "title": "Invalid Test Document",
            "category": "business",
            "description": "Testing invalid extension",
        }, files={
            "file": upload,
        })

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    def test_document_form_rejects_file_over_10mb(self):
        upload = SimpleUploadedFile(
            "large.png",
            b"x" * (10 * 1024 * 1024 + 1),
            content_type="image/png",
        )

        form = BusinessDocumentForm(data={
            "title": "Oversized Test Document",
            "category": "business",
            "description": "Testing file size limit",
        }, files={
            "file": upload,
        })

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    # Employee permission tests

    def test_user_without_customer_permission_is_denied(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("customer_list")
        )

        self.assertEqual(response.status_code, 403)

    def test_user_with_customer_permission_can_view_customers(self):
        from django.contrib.auth.models import Permission

        permission = Permission.objects.get(
            codename="view_customer",
            content_type__app_label="records",
        )

        self.user.user_permissions.add(permission)
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("customer_list")
        )

        self.assertEqual(response.status_code, 200)

    def test_user_without_inventory_permission_cannot_adjust_stock(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("inventory_adjustment")
        )

        self.assertEqual(response.status_code, 403)
