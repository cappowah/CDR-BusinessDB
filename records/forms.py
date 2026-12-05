from django import forms
from decimal import Decimal
from .models import (
    Customer,
    GiftCertificate,
    HolidayOrder,
    HolidayOrderItem,
    HolidayMenuItem,
    Inventory,
    CateringMenuItem,
    CateringOrder,
    CateringOrderItem,
    BusinessDocument,)

class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields =[
            "full_name",
            "phone_number",
            "email",
            "notes",
        ]
        widgets = {
            "full_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter full name of customer"
            }),
            "phone_number": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter phone number",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "Enter email address",
            }),
            "notes": forms.Textarea(attrs={
                "class": "form-control",
                "placeholder": "Additional customer notes",
                "rows": 4,
            }),
        }

class GiftCertificateForm(forms.ModelForm):
    class Meta:
        model = GiftCertificate
        fields = [
            "assigned_name",
            "original_amount",
            "date_issued",
            "expiration_date",
            "is_applicable",
            "notes",
        ]

        widgets = {
            "assigned_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter assigned name or institution",
            }),
            "original_amount": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0.01",
            }),
            "date_issued": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "expiration_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "is_applicable": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "notes": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Additional notes",
            }),
        }
class GiftCertificateRedemptionForm(forms.Form):
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0.01",
            "placeholder": "Enter redemption amount",
        }),
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Optional redemption notes",
        }),
    )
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

class HolidayOrderForm(forms.Form):
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.all().order_by("full_name"),
        required=False,
        empty_label="Select an existing customer",
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    register_new_customer = forms.BooleanField(
        required=False,
        label="Register a new customer",
    )

    new_customer_name = forms.CharField(
        required=False,
        max_length=150,
        label="Customer Name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter customer's full name",
        }),
    )

    new_customer_phone = forms.CharField(
        required=False,
        max_length=30,
        label="Phone Number",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter phone number",
        }),
    )

    new_customer_email = forms.EmailField(
        required=False,
        label="Email Address",
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Enter email address",
        }),
    )

    new_customer_notes = forms.CharField(
        required=False,
        label="Customer Notes",
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
        }),
    )

    pickup_date = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={
            "class": "form-control",
            "type": "datetime-local",
        }),
    )

    payment_method = forms.ChoiceField(
        choices=HolidayOrder.PAYMENT_METHODS,
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    special_instructions = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 4,
            "placeholder": "Special order instructions",
        }),
    )

    def clean(self):
        cleaned_data = super().clean()

        register_new = cleaned_data.get("register_new_customer")
        customer = cleaned_data.get("customer")
        new_name = cleaned_data.get("new_customer_name")

        if register_new:
            if not new_name or not new_name.strip():
                self.add_error(
                    "new_customer_name",
                    "Enter the new customer's name.",
                )
        elif not customer:
            self.add_error(
                "customer",
                "Select an existing customer or register a new one.",
            )

        return cleaned_data

    def get_customer(self):
        if self.cleaned_data["register_new_customer"]:
            return Customer.objects.create(
                full_name=self.cleaned_data["new_customer_name"].strip(),
                phone_number=self.cleaned_data["new_customer_phone"],
                email=self.cleaned_data["new_customer_email"],
                notes=self.cleaned_data["new_customer_notes"],
            )

        return self.cleaned_data["customer"]


class HolidayOrderItemForm(forms.ModelForm):
    class Meta:
        model = HolidayOrderItem
        fields = ("product", "quantity")
        widgets = {
            "product": forms.Select(attrs={
                "class": "form-control",
            }),
            "quantity": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "1",
            }),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = (
            HolidayMenuItem.objects.filter(is_active=True).order_by("name")
        )

    def save(self, commit=True, order=None):
        instance = super().save(commit=False)

        if order is None:
            raise ValueError("An order must be provided for this order item.")

        instance.order = order
        instance.unit_price = instance.product.price

        if commit:
            instance.save()
            self.save_m2m()

        return instance

class OrderPaymentForm(forms.Form):

    TRANSACTION_TYPES = [
        ("payment", "Payment"),
        ("refund", "Refund"),
    ]

    transaction_type = forms.ChoiceField(
        choices=TRANSACTION_TYPES,
        widget=forms.Select(attrs={"class": "form-control"})
    )

    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0.01",
        })
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
        })
    )
class InventoryAdjustmentForm(forms.Form):
    TRANSACTION_TYPES = [
        ("received", "Stock Received"),
        ("increase", "Inventory Increase"),
        ("decrease", "Inventory Decrease"),
        ("damaged", "Damaged or Spoiled"),
    ]

    inventory = forms.ModelChoiceField(
        queryset=Inventory.objects.select_related("product").all(),
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    transaction_type = forms.ChoiceField(
        choices=TRANSACTION_TYPES,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "min": "1",
        }),
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
        }),
    )

class CateringOrderForm(forms.ModelForm):
    class Meta:
        model = CateringOrder
        fields = [
            "customer",
            "pickup_date",
            "pickup_time",
            "special_instructions",
        ]
        widgets = {
            "customer": forms.Select(attrs={"class": "form-control"}),
            "pickup_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "pickup_time": forms.TimeInput(attrs={
                "class": "form-control",
                "type": "time",
            }),
            "special_instructions": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
        }


class CateringOrderItemForm(forms.ModelForm):
    class Meta:
        model = CateringOrderItem
        fields = ["product", "quantity"]
        widgets = {
            "product": forms.Select(attrs={"class": "form-control"}),
            "quantity": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "step": "1",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = (
            CateringMenuItem.objects.filter(is_active=True).order_by("name")
        )

    def clean(self):
        cleaned_data = super().clean()
        product = cleaned_data.get("product")
        quantity = cleaned_data.get("quantity")

        if product and quantity:
            if quantity < product.minimum_quantity:
                self.add_error(
                    "quantity",
                    f"Minimum quantity for {product.name} is "
                    f"{product.minimum_quantity}.",
                )
            elif (
                quantity - product.minimum_quantity
            ) % product.quantity_increment != 0:
                self.add_error(
                    "quantity",
                    f"{product.name} must be ordered in increments of "
                    f"{product.quantity_increment}, starting at "
                    f"{product.minimum_quantity}.",
                )

        return cleaned_data

    def save(self, commit=True, order=None):
        instance = super().save(commit=False)

        if order is None:
            raise ValueError("A catering order must be provided.")

        instance.order = order
        instance.unit_price = instance.product.unit_price

        if commit:
            instance.save()

        return instance


class CateringPaymentForm(forms.Form):
    TRANSACTION_TYPES = [
        ("payment", "Payment"),
        ("refund", "Refund"),
    ]

    transaction_type = forms.ChoiceField(
        choices=TRANSACTION_TYPES,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    amount = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0.01",
        }),
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
        }),
    )

class BusinessDocumentForm(forms.ModelForm):

    class Meta:
        model = BusinessDocument
        fields = [
            "title",
            "category",
            "description",
            "file",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter document title",
            }),

            "category": forms.Select(attrs={
                "class": "form-control",
            }),

            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Enter document description",
            }),

            "file": forms.ClearableFileInput(attrs={
                "class": "form-control",
            }),
        }
