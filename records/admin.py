from django.contrib import admin, messages
from django import forms
from decimal import Decimal
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.urls import reverse
from django.utils.html import format_html

from .services import (
    update_order_status,
    adjust_holiday_store_good,
    record_order_transaction,
    record_catering_transaction,
    update_catering_order_status,
    redeem_giftcertificate,
)

from .models import (
    Customer,
    GiftCertificate,
    GiftCertificateTransaction,
    HolidayMenuItem,
    HolidayStoreGood,
    HolidayStoreGoodAdjustment,
    Inventory,
    InventoryTransaction,
    HolidayOrder,
    HolidayOrderItem,
    CateringOrder,
    CateringMenuItem,
    CateringOrderItem,
    OrderPayment,
    CateringPayment,
    BusinessDocument,
)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("display_customer_number", "full_name", "phone_number", "email")
    search_fields = ("full_name", "phone_number", "email")

    @admin.display(description="Customer Number")
    def display_customer_number(self, obj):
        return obj.customer_number


@admin.register(GiftCertificate)
class GiftCertificateAdmin(admin.ModelAdmin):
    list_display = (
        "certificate_id",
        "assigned_name",
        "original_amount",
        "remaining_balance",
        "date_issued",
        "is_applicable",
    )
    search_fields = ("certificate_id", "assigned_name")
    list_filter = ("is_applicable", "date_issued")

class GiftCertificateTransactionForm(forms.ModelForm):

    class Meta:
        model = GiftCertificateTransaction
        fields = (
            "certificate",
            "amount",
            "notes",
        )
    def clean(self):
        cleaned_data = super().clean()

        certificate = cleaned_data.get("certificate")
        amount = cleaned_data.get("amount")

        if not certificate or amount is None:
            return cleaned_data

        if amount <= Decimal("0.00"):
            raise forms.ValidationError(
                "Redemption amount must be greater than zero."
            )

        if not certificate.is_applicable:
            raise forms.ValidationError(
                "This certificate is not applicable."
            )

        if (
            certificate.expiration_date
            and certificate.expiration_date < timezone.localdate()
        ):
            raise forms.ValidationError(
                "This certificate has expired."
            )

        if amount > certificate.remaining_balance:
            raise forms.ValidationError(
                "Redemption exceeds the available certificate balance."
            )

        return cleaned_data

@admin.register(GiftCertificateTransaction)
class GiftCertificateTransactionAdmin(admin.ModelAdmin):
    form = GiftCertificateTransactionForm

    list_display = (
        "certificate",
        "amount",
        "transaction_date",
        "processed_by",
    )
    search_fields = (
        "certificate__certificate_id",
        "certificate__assigned_name",
        "processed_by__username",
    )
    list_filter = (
        "transaction_date",
        )
    readonly_fields = (
        "transaction_date",
        "processed_by",
    )
    ordering = ("-transaction_date",)

    def save_model(self,request,obj,form,change):
        if change:
            raise forms.ValidationError(
                "Cannot edit redemption transactions!"
            )
        try:
            record = redeem_giftcertificate(
                certificate_id=obj.certificate_id,
                amount=obj.amount,
                user=request.user,
                notes=obj.notes,
            )
        except ValidationError as error:
            raise forms.ValidationError(str(error))

        obj.pk = record.pk
        obj.transaction_date = record.transaction_date
        obj.processed_by = record.processed_by
    def has_delete_permission(self,request,obj=None):
        return False



@admin.register(HolidayMenuItem)
class HolidayMenuItemAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "holiday", "price", "is_active")
    search_fields = ("name", "holiday")
    list_filter = ("category", "holiday", "is_active")

@admin.register(HolidayStoreGood)
class HolidayStoreGoodAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "quantity_in_stock",
        "is_active",
        "updated_at",
    )

    search_fields = (
        "name",
        "category",
    )

    list_filter = (
        "category",
        "is_active",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    ordering = ("name",)

class HolidayStoreGoodAdjustmentForm(forms.ModelForm):

    class Meta:
        model = HolidayStoreGoodAdjustment
        fields = (
            "good",
            "adjustment_type",
            "quantity",
            "notes",
        )

    def clean(self):
        cleaned_data = super().clean()

        good = cleaned_data.get("good")
        adjustment_type = cleaned_data.get("adjustment_type")
        quantity = cleaned_data.get("quantity")

        if not good or not adjustment_type or quantity is None:
            return cleaned_data

        if quantity <= 0:
            raise forms.ValidationError(
                "Adjustment quantity must be greater than zero."
            )

        decreases = [
            "damaged",
            "correction_decrease",
        ]

        if (
            adjustment_type in decreases
            and quantity > good.quantity_in_stock
        ):
            raise forms.ValidationError(
                f"Insufficient stock. Only "
                f"{good.quantity_in_stock} units are available."
            )

        return cleaned_data

@admin.register(HolidayStoreGoodAdjustment)
class HolidayStoreGoodAdjustmentAdmin(admin.ModelAdmin):

    form = HolidayStoreGoodAdjustmentForm

    list_display = (
        "good",
        "adjustment_type",
        "quantity",
        "processed_at",
        "processed_by",
    )

    list_filter = (
        "adjustment_type",
        "processed_at",
    )

    search_fields = (
        "good__name",
        "processed_by__username",
    )

    fields = (
        "good",
        "adjustment_type",
        "quantity",
        "notes",
        "processed_at",
        "processed_by",
    )

    readonly_fields = (
        "processed_at",
        "processed_by",
    )

    ordering = ("-processed_at",)

    def save_model(self, request, obj, form, change):
        if change:
            raise forms.ValidationError(
                "Inventory adjustment records cannot be edited."
            )

        adjustment = adjust_holiday_store_good(
            good_id=obj.good_id,
            adjustment_type=obj.adjustment_type,
            quantity=obj.quantity,
            user=request.user,
            notes=obj.notes,
        )

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = (
        "product",
        "quantity_on_hand",
        "quantity_reserved",
        "quantity_available",
    )
    search_fields = ('product__name'),


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "product",
        "transaction_type",
        "quantity",
        "transaction_date",
        "processed_by",
    )
    list_filter = ("transaction_type", "transaction_date")
    search_fields = ("product__name", "notes")


class HolidayOrderItemForm(forms.ModelForm):

    class Meta:
        model = HolidayOrderItem
        fields = ("product", "quantity")

    def save(self, commit=True):
        instance = super().save(commit=False)

        # Automatically assign the menu item's current price
        # when creating a new order item.
        if instance._state.adding and instance.product_id:
            instance.unit_price = instance.product.price

        if commit:
            instance.save()
            self.save_m2m()

        return instance

class HolidayOrderItemInline(admin.TabularInline):
    model = HolidayOrderItem
    form = HolidayOrderItemForm
    extra = 1

    fields = ("product", "quantity", "unit_price")
    readonly_fields = ("unit_price",)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.order_status != "pending":
            return ("product", "quantity", "unit_price")

        return ("unit_price",)

    def has_add_permission(self, request, obj=None):
        return obj is None or obj.order_status == "pending"

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.order_status == "pending"


@admin.register(HolidayOrder)
class HolidayOrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "customer",
        "pickup_date",
        "order_status",
        "payment_method",
        "payment_status",
    )
    search_fields = (
        "order_number",
        "customer__full_name",
    )
    list_filter = (
        "order_status",
        "payment_method",
        "payment_status",
        "pickup_date",
    )
    readonly_fields = (
        "display_order_total",
        "display_amount_remaining",
        "order_status",
        "amount_paid",
        "payment_status",
    )
    actions = [
        "confirm_selected_orders",
        "mark_orders_as_ready",
        "cancel_selected_orders",
        "complete_selected_orders",
    ]
    inlines = [HolidayOrderItemInline]
    ordering = ("pickup_date",)

    @admin.display(description="Order Total")
    def display_order_total(self, obj):
        if obj is None or not obj.pk:
            return "Please save this order for a calculation."
        return obj.order_total

    @admin.display(description="Amount Remaining")
    def display_amount_remaining(self, obj):
        if obj is None or not obj.pk:
            return "Please save this order for a calculation."
        return obj.amount_remaining

    def process_status_change(self, request, queryset, new_status):
        for order in queryset:
            try:update_order_status(
                order.pk,
                new_status,
                request.user,
            )
            except ValidationError as error:
                self.message_user(
                    request,
                    f"{order.order_number}: {error}",
                    level = messages.ERROR,
                )
            else:
                self.message_user(
                    request,
                    f"{order.order_number} updated successfully.",
                    level = messages.SUCCESS,
                )
    @admin.action(description="Confirm selected orders and reserve inventory")
    def confirm_selected_orders(self, request, queryset):
        self.process_status_change(request, queryset, "confirmed")

    @admin.action(description="Mark selected orders as ready for pickup")
    def mark_orders_as_ready(self, request, queryset):
        self.process_status_change(request, queryset, "ready")

    @admin.action(description="Cancel selected orders and reserve inventory")
    def cancel_selected_orders(self, request, queryset):
        self.process_status_change(request, queryset, "canceled")

    @admin.action(description="Complete selected orders and reserve inventory")
    def complete_selected_orders(self, request, queryset):
        self.process_status_change(request, queryset, "completed")


@admin.register(HolidayOrderItem)
class HolidayOrderItemAdmin(admin.ModelAdmin):
    list_display = ("order", "product", "quantity", "unit_price")
    search_fields = ("order__order_number", "product__name")

class CateringOrderItemForm(forms.ModelForm):

    class Meta:
        model = CateringOrderItem
        fields = (
            "product",
            "quantity",
        )

    def clean(self):
        cleaned_data = super().clean()

        product = cleaned_data.get("product")
        quantity = cleaned_data.get("quantity")

        if not product or quantity is None:
            return cleaned_data

        if quantity < product.minimum_quantity:
            raise forms.ValidationError(
                f"{product.name} requires a minimum "
                f"quantity of {product.minimum_quantity}."
            )

        if (
            (quantity - product.minimum_quantity)
            % product.quantity_increment != 0
        ):
            raise forms.ValidationError(
                f"{product.name} must be ordered in "
                f"increments of {product.quantity_increment} "
                f"starting at {product.minimum_quantity}."
            )

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)

        if instance._state.adding and instance.product_id:
            instance.unit_price = instance.product.unit_price

        if commit:
            instance.save()
            self.save_m2m()

        return instance

class CateringOrderItemInline(admin.TabularInline):
    model = CateringOrderItem
    form = CateringOrderItemForm
    extra = 1

    fields = (
        "product",
        "quantity",
        "unit_price",
    )
    readonly_fields=(
        "unit_price",
    )

def process_catering_status_change(self, request, queryset, new_status):
            success_count = 0
            error_count = 0

            for order in queryset:
                try:
                    update_catering_order_status(
                        order_id=order.pk,
                        new_status=new_status,
                        user=request.user,
                    )
                    success_count += 1

                except ValidationError as error:
                    error_count += 1
                    messages.error(
                        request,
                        f"Order {order.order_number}: {error}",
                    )

            if success_count:
                messages.success(
                    request,
                    f"Successfully updated {success_count} catering order(s).",
                )

            if error_count:
                messages.warning(
                    request,
                    f"{error_count} catering order(s) could not be updated.",
                )

@admin.register(CateringOrder)
class CateringOrderAdmin(admin.ModelAdmin):
    list_display=(
        "order_number",
        "customer",
        "pickup_date",
        "pickup_time",
        "order_status",
        "payment_status",
    )
    search_fields=(
        "order_number",
        "customer__full_name",
        "customer__phone_number",
    )
    list_filter=(
        "order_status",
        "payment_status",
        "pickup_date",
    )
    readonly_fields=(
        "order_number",
        "order_date",
        "created_by",
        "display_order_total",
        "display_amount_remaining",
        "amount_paid",
        "payment_status",
    )
    actions=[
        "confirm_catering_orders",
        "prepare_catering_orders",
        "ready_catering_orders",
        "complete_catering_orders",
        "cancel_catering_orders",
    ]

    inlines = [CateringOrderItemInline]

    ordering = ("pickup_date", "pickup_time")

    @admin.display(description="Order Total")
    def display_order_total(self,obj):
        if obj is None or not obj.pk:
            return "Please save before calculating total."
        return obj.order_total

    @admin.display(description="Amount Remaining")
    def display_amount_remaining(self,obj):
        if obj is None or not obj.pk:
            return "Please save before calculating balance."
        return obj.amount_remaining

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request,obj,form,change)

    @admin.action(description="Confirm selected catering orders")
    def confirm_catering_orders(self, request, queryset):
        process_catering_status_change(
            self, request, queryset, "confirmed"
        )
    @admin.action(description="Mark selected orders as preparing")
    def prepare_catering_orders(self, request, queryset):
        process_catering_status_change(
            self, request, queryset, "preparing"
        )
    @admin.action(description="Mark selected orders ready for pickup")
    def ready_catering_orders(self, request, queryset):
        process_catering_status_change(
            self, request, queryset, "ready"
        )
    @admin.action(description="Complete selected catering orders")
    def complete_catering_orders(self, request, queryset):
        process_catering_status_change(
            self, request, queryset, "completed"
        )
    @admin.action(description="Cancel selected catering orders")
    def cancel_catering_orders(self, request, queryset):
        process_catering_status_change(
            self, request, queryset, "canceled"
        )

@admin.register(CateringMenuItem)
class CateringMenuItemAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "pricing_type",
        "unit_price",
        "minimum_quantity",
        "quantity_increment",
        "is_active",
    )

    search_fields = (
        "name",
        "description",
    )

    list_filter = (
        "pricing_type",
        "is_active",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    ordering = ("name",)

class OrderPaymentForm(forms.ModelForm):

    class Meta:
        model = OrderPayment
        fields = (
            "order",
            "transaction_type",
            "amount",
            "notes",
        )

    def clean(self):
        cleaned_data = super().clean()

        order = cleaned_data.get("order")
        transaction_type = cleaned_data.get("transaction_type")
        amount = cleaned_data.get("amount")

        if not order or not transaction_type or not amount:
            return cleaned_data

        if amount <= Decimal("0.00"):
            raise forms.ValidationError(
                "Transaction amount must be greater than zero."
            )

        existing_payments = order.payments.all()

        total_payments = sum(
            (
                p.amount for p in existing_payments
                if p.transaction_type == "payment"
            ),
            Decimal("0.00")
        )

        total_refunds = sum(
            (
                p.amount for p in existing_payments
                if p.transaction_type == "refund"
            ),
            Decimal("0.00")
        )

        net_paid = total_payments - total_refunds

        if transaction_type == "payment":
            if order.order_status == "canceled":
                raise forms.ValidationError(
                    "Cannot accept payment for a canceled order."
                )

            remaining = order.order_total - net_paid

            if amount > remaining:
                raise forms.ValidationError(
                    f"Payment exceeds the remaining balance of ${remaining}."
                )

        elif transaction_type == "refund":
            if amount > net_paid:
                raise forms.ValidationError(
                    f"Refund exceeds the available paid balance of ${net_paid}."
                )

        return cleaned_data

class CateringPaymentForm(forms.ModelForm):
    class Meta:
        model = CateringPayment
        fields = (
            "order",
            "transaction_type",
            "amount",
            "notes",
        )
    def clean(self):
        cleaned_data = super().clean()

        order = cleaned_data.get("order")
        transaction_type=cleaned_data.get("transaction_type")
        amount = cleaned_data.get("amount")

        if not order or not transaction_type or amount is None:
            return cleaned_data
        if amount <= Decimal("0.00"):
            raise forms.ValidationError(
                "Transaction amount must be greater than zero."
            )
        if order.order_status == "canceled":
            raise forms.ValidationError(
                "Cannot process transactions on a canceled order."
            )
        total_paid = (
            order.payments.filter(transaction_type="payment").aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        total_refunded = (
            order.payments.filter(transaction_type="refund").aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        net_paid = total_paid - total_refunded

        if transaction_type == "payment":
            remaining = order.order_total - net_paid

            if amount > remaining:
                raise forms.ValidationError(
                    f"Payment exceeds the remaining balance of ${remaining}."
                )
        elif transaction_type == "refund":
            if amount > net_paid:
                raise forms.ValidationError(
                    f"Refund exceeds the amount paid of ${net_paid}."
                )
        return cleaned_data

@admin.register(OrderPayment)
class OrderPaymentAdmin(admin.ModelAdmin):

    form = OrderPaymentForm

    list_display = (
        "order",
        "transaction_type",
        "amount",
        "processed_at",
        "processed_by",
    )

    list_filter = (
        "transaction_type",
        "processed_at",
    )

    search_fields = (
        "order__order_number",
        "processed_by__username",
    )

    readonly_fields = (
        "processed_at",
        "processed_by",
    )

    ordering = ("-processed_at",)

    def save_model(self, request, obj, form, change):
        if change:
            raise forms.ValidationError(
                "Payment transactions cannot be edited."
            )

        record = record_order_transaction(
            order_id=obj.order_id,
            transaction_type=obj.transaction_type,
            amount=obj.amount,
            user=request.user,
            notes=obj.notes,
        )

        obj.pk = record.pk
        obj.processed_at = record.processed_at
        obj.processed_by = record.processed_by

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(CateringPayment)
class CateringPaymentAdmin(admin.ModelAdmin):

    form = CateringPaymentForm

    list_display = (
        "order",
        "transaction_type",
        "amount",
        "processed_at",
        "processed_by",
    )

    list_filter = (
        "transaction_type",
        "processed_at",
    )

    search_fields = (
        "order__order_number",
        "processed_by__username",
    )

    fields = (
        "order",
        "transaction_type",
        "amount",
        "notes",
        "processed_at",
        "processed_by",
    )

    readonly_fields = (
        "processed_at",
        "processed_by",
    )

    ordering = ("-processed_at",)

    def save_model(self, request, obj, form, change):
        record = record_catering_transaction(
            order_id=obj.order_id,
            transaction_type=obj.transaction_type,
            amount=obj.amount,
            user=request.user,
            notes=obj.notes,
        )

        obj.pk = record.pk
        obj.processed_at = record.processed_at
        obj.processed_by = record.processed_by

    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

class BusinessDocumentAdminForm(forms.ModelForm):
    class Meta:
        model = BusinessDocument
        fields = "__all__"
        widgets = {
            "file": forms.FileInput(),
        }

@admin.register(BusinessDocument)
class BusinessDocumentAdmin(admin.ModelAdmin):
    form = BusinessDocumentAdminForm
    list_display = (
        "title",
        "category",
        "uploaded_at",
        "uploaded_by",
    )

    list_filter = (
        "category",
        "uploaded_at",
    )

    search_fields = (
        "title",
        "description",
    )

    fields = (
        "title",
        "category",
        "description",
        "file",
        "download_document",
        "uploaded_at",
        "uploaded_by",
    )

    readonly_fields = (
        "download_document",
        "uploaded_at",
        "uploaded_by",
    )

    ordering = ("-uploaded_at",)

    @admin.display(description="Download document")
    def download_document(self,obj):
        if not obj or not obj.pk:
            return "Save this document first."
        url = reverse(
            "download_business_document",
            args=[obj.pk],
        )
        return format_html(
            '<a href="{}">Download document</a>',
            url,
        )
    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user

        super().save_model(request, obj, form, change)
