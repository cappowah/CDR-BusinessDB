from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST

from .models import ( BusinessDocument,
    Customer,
    GiftCertificate,
    HolidayOrder,
    Inventory,
    InventoryTransaction,
    CateringOrder,
    CateringMenuItem,
    BusinessDocument,)

from .services import (redeem_giftcertificate,
    update_order_status,
    record_order_transaction,
    adjust_inventory,
    update_catering_order_status,
    record_catering_transaction,)
from django.forms import formset_factory
from .forms import (
    CustomerForm,
    GiftCertificateForm,
    GiftCertificateRedemptionForm,
    HolidayOrderForm,
    HolidayOrderItemForm,
    OrderPaymentForm,
    InventoryAdjustmentForm,
    CateringOrderItemForm,
    CateringOrderForm,
    BusinessDocumentForm,
    CateringPaymentForm,
    )
from django.db import transaction
from django.db.models import Q

HolidayOrderItemFormSet = formset_factory(
    HolidayOrderItemForm,
    extra = 3,
    min_num = 1,
    validate_min=True,
)

CateringOrderItemFormSet = formset_factory(
    CateringOrderItemForm,
    extra=3,
    min_num=1,
    validate_min=True,
)

@login_required
def download_business_document(request, document_id):
    if not request.user.has_perm(
        "records.view_businessdocument"
    ):
        raise PermissionDenied

    document = get_object_or_404(
        BusinessDocument,
        pk=document_id,
    )

    try:
        file_handle = document.file.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404("The document file could not be found.")

    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=document.file.name.rsplit("/", 1)[-1],
    )
    response["X-Content-Type-Options"] = "nosniff"

    return response

@login_required
def dashboard(request):
    return render(
        request,
        "records/dashboard.html",
        {
            "username": request.user.get_full_name()
            or request.user.username,
            "groups": request.user.groups.all(),
        }
    )

@login_required
@permission_required("records.view_customer", raise_exception=True)
def customer_list(request):
    search_query = request.GET.get("q", "").strip()
    customers = Customer.objects.all().order_by("full_name")
    if search_query:
        customers = customers.filter(
            Q(full_name__icontains=search_query)
           | Q(phone_number__icontains=search_query)
           | Q(email__icontains=search_query)
        )
    return render(
        request,
        "records/customer_list.html",
        {
            "customers": customers,
            "search_query": search_query
        },
    )

@login_required
@permission_required("records.add_customer", raise_exception=True)
def customer_create(request):
    if request.method == "POST":
        form = CustomerForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect("customer_list")
    else:
        form = CustomerForm()

    return render(
        request,
        "records/customer_form.html",
        {
            "form": form,
            "page_title": "Add Customer",
        },
    )

@login_required
@permission_required("records.change_customer", raise_exception=True)
def customer_update(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)

    if request.method == "POST":
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            return redirect("customer_list")
    else:
        form = CustomerForm(instance=customer)

    return render(
        request,
        "records/customer_form.html",
        {
            "form": form,
            "page_title": "Edit Customer",
        },
    )

@login_required
@permission_required("records.view_giftcertificate", raise_exception=True)
def giftcertificate_list(request):
    search_query= request.GET.get("q", "")
    certificates = GiftCertificate.objects.all()

    if search_query:
        certificates= certificates.filter(
            Q(certificate_id__icontains=search_query)
            | Q(assigned_name__icontains=search_query)
        )

    return render(
        request,
        "records/giftcertificate_list.html",
        {
            "certificates": certificates,
            "search_query": search_query,
        },
    )

@login_required
@permission_required("records.add_giftcertificate", raise_exception=True)
def giftcertificate_create(request):
    if request.method == "POST":
        form = GiftCertificateForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("giftcertificate_list")
    else: form = GiftCertificateForm()
    return render(
        request,
        "records/giftcertificate_form.html",
        {
            "form": form,
            "page_title": "Add Gift Certificate",
        },
    )

@login_required
@permission_required(
    "records.view_giftcertificate",
    raise_exception=True,
)
@permission_required(
    "records.add_giftcertificate",
    raise_exception=True,
)
def giftcertificate_redeem(request, certificate_id):
    certificate = get_object_or_404(
        GiftCertificate,
        pk=certificate_id,
    )
    if not certificate.is_applicable:
        messages.error(
            request, "This gift certificate is inactive and unable to be redeemed."
        )
        return redirect("giftcertificate_list")
    if (certificate.expiration_date and certificate.expiration_date < timezone.localdate()):
        messages.error(
            request, "This gift certificate is expired and unable to be redeemed."
        )
        return redirect("giftcertificate_list")

    if request.method == "POST":
        form = GiftCertificateRedemptionForm(request.POST)

        if form.is_valid():
            try:
                redemption = redeem_giftcertificate(
                    certificate_id=certificate.pk,
                    amount=form.cleaned_data["amount"],
                    user=request.user,
                    notes=form.cleaned_data["notes"],
                )

                messages.success(
                    request,
                    f"Successfully redeemed "
                    f"${redemption.amount} from "
                    f"{certificate.certificate_id}. "
                    f"Remaining balance: "
                    f"${certificate.remaining_balance}.",
                )

                return redirect("giftcertificate_list")

            except ValidationError as error:
                form.add_error(None, error)

    else:
        form = GiftCertificateRedemptionForm()

    return render(
        request,
        "records/giftcertificate_redeem.html",
        {
            "form": form,
            "certificate": certificate,
        },
    )

@login_required
@permission_required("records.view_holidayorder", raise_exception=True)
def holiday_order_list(request):
    search_query = request.GET.get("q", "").strip()

    orders = HolidayOrder.objects.select_related(
        "customer"
    ).all().order_by("-order_date")

    if search_query:
        orders = orders.filter(
            Q(order_number__icontains=search_query)
            | Q(customerfull_name__icontains=search_query)
        )

    return render(
        request,
        "records/holiday_order_list.html",
        {
            "orders": orders,
            "search_query": search_query,
        },
    )

@login_required
@permission_required("records.view_customer", raise_exception=True)
@permission_required("records.add_customer", raise_exception=True)
@permission_required("records.add_holidayorder", raise_exception=True)
@permission_required("records.add_holidayorderitem", raise_exception=True)
def holiday_order_create(request):
    if request.method == "POST":
        form = HolidayOrderForm(request.POST)
        formset = HolidayOrderItemFormSet(request.POST)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                customer = form.get_customer()

                order = HolidayOrder.objects.create(
                    customer=customer,
                    pickup_date=form.cleaned_data["pickup_date"],
                    payment_method=form.cleaned_data["payment_method"],
                    special_instructions=form.cleaned_data[
                        "special_instructions"
                    ],
                    created_by=request.user,
                )

                for item_form in formset:
                    if item_form.has_changed():
                        item_form.save(order=order)

            messages.success(
                request,
                f"Holiday order {order.order_number} was created successfully.",
            )
            return redirect("holiday_order_list")

    else:
        form = HolidayOrderForm()
        formset = HolidayOrderItemFormSet()

    return render(
        request,
        "records/holiday_order_form.html",
        {
            "form": form,
            "formset": formset,
            "page_title": "Create Holiday Order",
        },
    )

@login_required
@permission_required("records.view_holidayorder", raise_exception=True)
def holiday_order_detail(request, order_id):
    order = get_object_or_404(
        HolidayOrder.objects.select_related("customer").prefetch_related(
            "items__product"
        ),
        pk=order_id,
    )
    return render(
        request,
        "records/holiday_order_detail.html",
        {"order":order},
    )
@login_required
@permission_required("records.change_holidayorder", raise_exception=True)
@require_POST
def holiday_order_status_update(request, order_id):
    new_status = request.POST.get("status")

    try:
        update_order_status(
            order_id=order_id,
            new_status=new_status,
            user=request.user,
        )
        messages.success(request, "Holiday order status updated successfully.")

    except (ValidationError, HolidayOrder.DoesNotExist) as error:
        messages.error(request, str(error))

    return redirect("holiday_order_detail", order_id=order_id)

@login_required
@permission_required("records.view_holidayorder", raise_exception=True)
@permission_required("records.add_orderpayment", raise_exception=True)
def holiday_order_payment(request, order_id):
    order = get_object_or_404(HolidayOrder, pk=order_id)

    if request.method == "POST":
        form = OrderPaymentForm(request.POST)

        if form.is_valid():
            try:
                record_order_transaction(
                    order_id=order.id,
                    transaction_type=form.cleaned_data["transaction_type"],
                    amount=form.cleaned_data["amount"],
                    user=request.user,
                    notes=form.cleaned_data["notes"],
                )

                messages.success(
                    request,
                    "Payment transaction recorded successfully."
                )

                return redirect(
                    "holiday_order_detail",
                    order_id=order.id
                )

            except ValidationError as error:
                form.add_error(None, error)

    else:
        form = OrderPaymentForm()

    return render(
        request,
        "records/holiday_order_payment.html",
        {
            "order": order,
            "form": form,
        }
    )
@login_required
@permission_required("records.view_inventory", raise_exception=True)
def inventory_list(request):
    inventories = (
        Inventory.objects
        .select_related("product")
        .order_by("product__name")
    )

    return render(
        request,
        "records/inventory_list.html",
        {"inventories": inventories}
    )


@login_required
@permission_required("records.add_inventorytransaction", raise_exception=True)
def inventory_adjustment(request):
    if request.method == "POST":
        form = InventoryAdjustmentForm(request.POST)

        if form.is_valid():
            try:
                adjust_inventory(
                    product_id=form.cleaned_data["inventory"].product_id,
                    transaction_type=form.cleaned_data["transaction_type"],
                    quantity=form.cleaned_data["quantity"],
                    user=request.user,
                    notes=form.cleaned_data["notes"],
                )

                messages.success(
                    request,
                    "Inventory adjustment recorded successfully."
                )

                return redirect("inventory_list")

            except (ValidationError, Inventory.DoesNotExist) as error:
                form.add_error(None, error)

    else:
        form = InventoryAdjustmentForm()

    return render(
        request,
        "records/inventory_adjustment.html",
        {"form": form}
    )


@login_required
@permission_required("records.view_inventory", raise_exception=True)
def inventory_history(request, product_id):
    inventory = get_object_or_404(
        Inventory.objects.select_related("product"),
        product_id=product_id
    )

    transactions = (
        InventoryTransaction.objects
        .filter(product_id=product_id)
        .select_related("processed_by", "order")
        .order_by("-transaction_date")
    )

    return render(
        request,
        "records/inventory_history.html",
        {
            "inventory": inventory,
            "transactions": transactions,
        }
    )
@login_required
@permission_required("records.view_cateringmenuitem", raise_exception=True)
def catering_menu_list(request):
    menu_items = CateringMenuItem.objects.filter(
        is_active=True
    ).order_by("name")

    return render(
        request,
        "records/catering_menu_list.html",
        {"menu_items": menu_items},
    )


@login_required
@permission_required("records.view_cateringorder", raise_exception=True)
def catering_order_list(request):
    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()

    orders = CateringOrder.objects.select_related(
        "customer"
    ).all().order_by("-order_date")

    if search_query:
        orders = orders.filter(
            Q(order_number__icontains=search_query)
            | Q(customer__full_name__icontains=search_query)
        )

    if status_filter:
        orders = orders.filter(order_status=status_filter)

    return render(
        request,
        "records/catering_order_list.html",
        {
            "orders": orders,
            "search_query": search_query,
            "status_filter": status_filter,
            "status_choices": CateringOrder.ORDER_STATUSES,
        },
    )


@login_required
@permission_required("records.view_customer", raise_exception=True)
@permission_required("records.add_cateringorder", raise_exception=True)
@permission_required("records.add_cateringorderitem", raise_exception=True)
def catering_order_create(request):
    if request.method == "POST":
        form = CateringOrderForm(request.POST)
        formset = CateringOrderItemFormSet(request.POST, prefix="items")

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                order.created_by = request.user
                order.save()

                for item_form in formset:
                    if item_form.cleaned_data and item_form.has_changed():
                        item_form.save(order=order)

            messages.success(
                request,
                f"Catering order {order.order_number} was created successfully.",
            )
            return redirect(
                "catering_order_detail",
                order_id=order.pk,
            )

    else:
        form = CateringOrderForm()
        formset = CateringOrderItemFormSet(prefix="items")

    return render(
        request,
        "records/catering_order_form.html",
        {
            "form": form,
            "formset": formset,
        },
    )


@login_required
@permission_required("records.view_cateringorder", raise_exception=True)
def catering_order_detail(request, order_id):
    order = get_object_or_404(
        CateringOrder.objects.select_related(
            "customer",
            "created_by",
        ).prefetch_related(
            "items__product",
            "payments__processed_by",
        ),
        pk=order_id,
    )

    allowed_transitions = {
        "pending": [
            ("confirmed", "Confirmed"),
            ("canceled", "Canceled"),
        ],
        "confirmed": [
            ("preparing", "Preparing"),
            ("canceled", "Canceled"),
        ],
        "preparing": [
            ("ready", "Ready for Pickup"),
            ("canceled", "Canceled"),
        ],
        "ready": [
            ("completed", "Completed"),
            ("canceled", "Canceled"),
        ],
        "completed": [],
        "canceled": [],
    }

    return render(
        request,
        "records/catering_order_detail.html",
        {
            "order": order,
            "next_statuses": allowed_transitions.get(
                order.order_status, []
            ),
        },
    )


@login_required
@permission_required("records.change_cateringorder", raise_exception=True)
@require_POST
def catering_order_status_update(request, order_id):
    new_status = request.POST.get("status")

    try:
        update_catering_order_status(
            order_id=order_id,
            new_status=new_status,
            user=request.user,
        )
        messages.success(
            request,
            "Catering order status updated successfully.",
        )

    except (ValidationError, CateringOrder.DoesNotExist) as error:
        messages.error(request, str(error))

    return redirect(
        "catering_order_detail",
        order_id=order_id,
    )


@login_required
@permission_required("records.view_cateringorder", raise_exception=True)
@permission_required("records.add_cateringpayment", raise_exception=True)
def catering_order_payment(request, order_id):
    order = get_object_or_404(
        CateringOrder.objects.prefetch_related("payments"),
        pk=order_id,
    )

    if request.method == "POST":
        form = CateringPaymentForm(request.POST)

        if form.is_valid():
            try:
                record_catering_transaction(
                    order_id=order.pk,
                    transaction_type=form.cleaned_data["transaction_type"],
                    amount=form.cleaned_data["amount"],
                    user=request.user,
                    notes=form.cleaned_data["notes"],
                )

                messages.success(
                    request,
                    "Catering payment transaction recorded successfully.",
                )

                return redirect(
                    "catering_order_detail",
                    order_id=order.pk,
                )

            except ValidationError as error:
                form.add_error(None, error)

    else:
        form = CateringPaymentForm()

    return render(
        request,
        "records/catering_order_payment.html",
        {
            "order": order,
            "form": form,
        },
    )

@login_required
@permission_required(
    "records.view_businessdocument",
    raise_exception=True
)
def business_document_list(request):
    documents = BusinessDocument.objects.select_related(
        "uploaded_by"
    ).all()

    search_query = request.GET.get("q", "").strip()
    selected_category = request.GET.get("category", "").strip()

    if search_query:
        documents = documents.filter(
            Q(title__icontains=search_query)
            | Q(description__icontains=search_query)
        )

    valid_categories = [
        value for value, label
        in BusinessDocument.DOCUMENT_CATEGORIES
    ]

    if selected_category in valid_categories:
        documents = documents.filter(
            category=selected_category
        )
    else:
        selected_category = ""

    context = {
        "documents": documents,
        "search_query": search_query,
        "selected_category": selected_category,
        "document_categories": BusinessDocument.DOCUMENT_CATEGORIES,
    }

    return render(
        request,
        "records/business_document_list.html",
        context
    )

@login_required
@permission_required(
    "records.add_businessdocument",
    raise_exception=True
)
def business_document_upload(request):

    if request.method == "POST":
        form = BusinessDocumentForm(
            request.POST,
            request.FILES
        )

        if form.is_valid():
            document = form.save(commit=False)
            document.uploaded_by = request.user
            document.save()

            messages.success(
                request,
                "Business document uploaded successfully."
            )

            return redirect("business_document_list")

    else:
        form = BusinessDocumentForm()

    return render(
        request,
        "records/business_document_upload.html",
        {"form": form}
    )
