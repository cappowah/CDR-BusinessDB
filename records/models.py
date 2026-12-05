from django.db import models
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, FileExtensionValidator
from django.db.models import Sum
from django.core.exceptions import ValidationError
import uuid

class Customer(models.Model):
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=25, blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name

    @property
    def customer_number(self):
        return f"CUST-{self.pk:06d}" if self.pk else ""

class GiftCertificate(models.Model):
    certificate_id = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
    )
    assigned_name = models.CharField(
        max_length=150,
        blank=True
    )
    original_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))]
    )
    date_issued = models.DateField()
    expiration_date = models.DateField(
        null=True,
        blank=True
    )
    is_applicable = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.certificate_id or f"Certificate #{self.pk}"

    def save(self, *args, **kwargs):
        if not self.certificate_id and self.pk is None:
            super().save(*args, **kwargs)
            generated_id = f"APP-GC-{self.pk:06d}"
            candidate = generated_id
            suffix = 1
            while GiftCertificate.objects.filter(
                certificate_id=candidate
            ).exclude(pk=self.pk).exists():
                 suffix += 1
                 candidate = f"{generated_id}-{suffix}"
            self.certificate_id = candidate
            super().save(update_fields=["certificate_id"])
        else:
            super().save(*args, **kwargs)

    @property
    def remaining_balance(self):
        total_redeemed = (
            self.transactions.aggregate(
                total=Sum("amount")
            )["total"] or Decimal("0.00")
        )

        return self.original_amount - total_redeemed


class GiftCertificateTransaction(models.Model):
    certificate = models.ForeignKey(
        GiftCertificate,
        on_delete=models.PROTECT,
        related_name="transactions"
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))]
    )
    transaction_date = models.DateTimeField(auto_now_add=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    notes = models.TextField(blank=True)

    def __str__(self):
        return (
            f"{self.certificate.certificate_id} "
            f"- ${self.amount}"
        )

class HolidayMenuItem(models.Model):
    CATEGORIES = [
        ("ham", "Ham"),
        ("turkey", "Turkey"),
        ("dressing", "Dressing"),
        ("casserole", "Casserole"),
        ("gravy", "Gravy"),
        ("pie", "Pie"),
    ]

    name = models.CharField(max_length=150)
    category = models.CharField(
    max_length=30,
    choices=CATEGORIES
    )
    description = models.TextField(blank=True)
    holiday = models.CharField(max_length=100, blank=True)
    price = models.DecimalField(
    max_digits=10,
    decimal_places=2,
    validators=[MinValueValidator(Decimal("0.00"))]
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Inventory(models.Model):
    product = models.OneToOneField(
        HolidayMenuItem,
        on_delete=models.PROTECT,
        related_name="inventory"
    )
    quantity_on_hand = models.PositiveIntegerField(default=0)
    quantity_reserved = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def quantity_available(self):
        return self.quantity_on_hand - self.quantity_reserved

    def __str__(self):
        return self.product.name

class InventoryTransaction(models.Model):
    TRANSACTION_TYPES = [
        ("received", "Stock Received"),
        ("increase", "Inventory Increase"),
        ("decrease", "Inventory Decrease"),
        ("damaged", "Damaged or Spoiled"),
        ("reserved", "Reserved for Order"),
        ("released", "Reservation Released"),
        ("fulfilled", "Order Picked Up"),
    ]

    product = models.ForeignKey(
        HolidayMenuItem,
        on_delete=models.PROTECT,
        related_name="inventory_transactions"
    )
    order = models.ForeignKey(
        "HolidayOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="inventory_transactions"
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TRANSACTION_TYPES
    )
    quantity = models.PositiveIntegerField()
    transaction_date = models.DateTimeField(auto_now_add=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    notes = models.TextField(blank=True)

    def __str__(self):
        return f"{self.product.name} - {self.transaction_type}"

class HolidayOrder(models.Model):
    ORDER_STATUSES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("ready", "Ready for Pickup"),
        ("completed", "Completed"),
        ("canceled", "Canceled"),
    ]

    PAYMENT_METHODS = [
        ("phone", "Paid Over the Phone"),
        ("pickup", "Pay on Pickup"),
    ]

    PAYMENT_STATUSES = [
        ("unpaid", "Unpaid"),
        ("partial", "Partially Paid"),
        ("paid", "Paid"),
        ("refunded", "Refunded"),
    ]

    order_number = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="holiday_orders"
    )
    order_date = models.DateTimeField(auto_now_add=True)
    pickup_date = models.DateTimeField()
    order_status = models.CharField(
        max_length=20,
        choices=ORDER_STATUSES,
        default="pending"
    )
    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUSES,
        default="unpaid"
    )
    amount_paid = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )
    special_instructions = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_holiday_orders"
    )
    def save(self, *args, **kwargs):
        if not self.order_number:
            if self.pk is None:
                self.order_number = f"TEMP-{uuid.uuid4().hex[:25]}"
                super().save(*args, **kwargs)

            self.order_number = f"APP-HO-{self.pk:06d}"
            super().save(update_fields=["order_number"])
        else:
             super().save(*args, **kwargs)

    def __str__(self):
        return self.order_number

    @property
    def order_total(self):
        return sum(
            (item.line_total for item in self.items.all()),
            Decimal("0.00")
        )

    @property
    def amount_remaining(self):
        return self.order_total - self.amount_paid

class HolidayStoreGood(models.Model):
    name = models.CharField(
        max_length=150
    )
    category = models.CharField(
        max_length=100,
        blank=True
    )
    description = models.TextField(
        blank=True
    )
    quantity_in_stock = models.PositiveIntegerField(
        default=0
    )
    is_active = models.BooleanField(
        default=True
    )
    created_at = models.DateTimeField(
        auto_now_add=True
    )
    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_in_stock__gte=0),
                name="store_good_quantity_nonnegative",
            )
        ]
        ordering = ["name"]

    def __str__(self):
        return self.name

class HolidayStoreGoodAdjustment(models.Model):

    ADJUSTMENT_TYPES = [
        ("received", "Stock Received"),
        ("damaged", "Damaged Merchandise"),
        ("correction_increase", "Inventory Correction (+)"),
        ("correction_decrease", "Inventory Correction (-)"),
    ]

    good = models.ForeignKey(
        HolidayStoreGood,
        on_delete=models.PROTECT,
        related_name="adjustments",
    )

    adjustment_type = models.CharField(
        max_length=25,
        choices=ADJUSTMENT_TYPES,
    )

    quantity = models.PositiveIntegerField()

    processed_at = models.DateTimeField(
        auto_now_add=True
    )

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
    )

    notes = models.TextField(
        blank=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="store_good_adjustment_quantity_positive",
            )
        ]
        ordering = ["-processed_at"]

    def __str__(self):
        return (
            f"{self.good.name} - "
            f"{self.get_adjustment_type_display()} - "
            f"{self.quantity}"
        )

class HolidayOrderItem(models.Model):
    order = models.ForeignKey(
        HolidayOrder,
        on_delete=models.PROTECT,
        related_name="items"
    )
    product = models.ForeignKey(
        HolidayMenuItem,
        on_delete=models.PROTECT
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    @property
    def line_total(self):
        return self.quantity * self.unit_price

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"

class CateringMenuItem(models.Model):

    PRICING_TYPES = [
        ("per_item", "Per Item"),
        ("per_person", "Per Person"),
    ]

    name = models.CharField(
        max_length=150
    )

    description = models.TextField(
        blank=True
    )

    pricing_type = models.CharField(
        max_length=20,
        choices=PRICING_TYPES,
        default="per_item",
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"))
        ],
    )

    minimum_quantity = models.PositiveIntegerField(
        default=1
    )

    quantity_increment = models.PositiveIntegerField(
        default=1
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(minimum_quantity__gt=0),
                name="catering_minimum_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_increment__gt=0),
                name="catering_increment_positive",
            ),
        ]
        ordering = ["name"]

    def __str__(self):
        return self.name

class CateringOrder(models.Model):

    ORDER_STATUSES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("preparing", "Preparing"),
        ("ready", "Ready for Pickup"),
        ("completed", "Completed"),
        ("canceled", "Canceled"),
    ]

    order_number = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="catering_orders",
    )

    order_date = models.DateTimeField(
        auto_now_add=True
    )

    pickup_date = models.DateField()

    pickup_time = models.TimeField()

    order_status = models.CharField(
        max_length=20,
        choices=ORDER_STATUSES,
        default="pending",
    )

    special_instructions = models.TextField(
        blank=True
    )

    amount_paid = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    payment_status = models.CharField(
        max_length=20,
        choices=[
            ("unpaid", "Unpaid"),
            ("partial", "Partially Paid"),
            ("paid", "Paid"),
            ("refunded", "Refunded"),
        ],
        default="unpaid",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_catering_orders",
    )

    def __str__(self):
        return self.order_number or f"Catering Order #{self.pk}"

    @property
    def order_total(self):
        return sum(
            (item.line_total for item in self.items.all()),
            Decimal("0.00"),
        )

    @property
    def amount_remaining(self):
        return self.order_total - self.amount_paid

    def save(self, *args, **kwargs):
        if not self.order_number and self.pk is None:
            self.order_number = f"TEMP-CO-{uuid.uuid4().hex[:20]}"
            super().save(*args, **kwargs)

            self.order_number = f"APP-CO-{self.pk:06d}"
            super().save(update_fields=["order_number"])
        else:
            super().save(*args, **kwargs)

class CateringOrderItem(models.Model):

    order = models.ForeignKey(
        CateringOrder,
        on_delete=models.PROTECT,
        related_name="items",
    )

    product = models.ForeignKey(
        CateringMenuItem,
        on_delete=models.PROTECT,
        related_name="order_items",
    )

    quantity = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1)
        ]
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"))
        ],
    )

    @property
    def line_total(self):
        return self.quantity * self.unit_price

    def __str__(self):
        return (
            f"{self.product.name} "
            f"- {self.quantity}"
        )

class CateringPayment(models.Model):
    TRANSACTION_TYPES = [
        ("payment", "Payment"),
        ("refund", "Refund"),
    ]

    order = models.ForeignKey(
        CateringOrder,
        on_delete=models.PROTECT,
        related_name="payments",
    )

    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPES,
        default="payment",
    )

    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"))
        ],
    )

    processed_at = models.DateTimeField(
        auto_now_add=True
    )

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
    )

    notes = models.TextField(blank=True)

    def __str__(self):
        return (
            f"{self.get_transaction_type_display()} "
            f"- {self.order.order_number} "
            f"- ${self.amount}"
        )

class OrderPayment(models.Model):

    TRANSACTION_TYPES = [
        ("payment", "Payment"),
        ("refund", "Refund"),
    ]

    order = models.ForeignKey(
        HolidayOrder,
        on_delete=models.PROTECT,
        related_name="payments"
    )

    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPES,
        default="payment"
    )

    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))]
    )

    processed_at = models.DateTimeField(
        auto_now_add=True
    )

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )

    notes = models.TextField(
        blank=True
    )

    def __str__(self):
        return (
            f"{self.get_transaction_type_display()} "
            f"- {self.order.order_number} "
            f"- ${self.amount}"
        )

def validate_document_file(file):
    max_size = 10*1024*1024
    if file.size > max_size:
        raise ValidationError(
            "File size cannot exceed 10 MB."
        )

class BusinessDocument(models.Model):
    DOCUMENT_CATEGORIES = [
        ("business", "Business Documents"),
        ("Licenses", "Licenses and Permits"),
        ("gift_certificates", "Gift Certificates"),
        ("tax_exemption", "Tax-Exemption Forms"),
        ("catering", "Catering Records"),
        ("holiday", "Holiday Records"),
        ("vendors", "Vendor and Supplier Documents"),
        ("insurance", "Insurance Documents"),
    ]
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=30, choices=DOCUMENT_CATEGORIES,)
    description = models.TextField(blank=True)
    file=models.FileField(

        upload_to="business_documents/",

        validators = [
            FileExtensionValidator(
                allowed_extensions = [
                    "pdf",
                    "docx",
                    "jpg",
                    "jpeg",
                    "png",
                ]
            ),
            validate_document_file,
        ],
        )
    uploaded_at = models.DateTimeField(auto_now_add = True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
    )
    def __str__(self):
        return self.title
    class Meta:
        ordering = ["-uploaded_at"]
