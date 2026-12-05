from django.urls import path
from . import views

urlpatterns = [
    path(
        "documents/<int:document_id>/download/",
        views.download_business_document,
        name="download_business_document",
    ),
    path(
        "", views.dashboard, name="dashboard",),
    path(
        "customers/", views.customer_list, name = "customer_list",),
    path(
        "customers/add/", views.customer_create, name="customer_create"),
    path(
        "customers/<int:customer_id>/edit/", views.customer_update, name="customer_update",),
    path("gift-certificates/", views.giftcertificate_list, name="giftcertificate_list",),
    path("gift-certificates/add/", views.giftcertificate_create, name="giftcertificate_create",),
    path("gift-certificates/<int:certificate_id>/redeem/", views.giftcertificate_redeem, name ="giftcertificate_redeem",),
    path("holiday-orders/", views.holiday_order_list, name="holiday_order_list",),
    path("holiday-orders/create/", views.holiday_order_create, name="holiday_order_create",),
    path("holiday-orders/<int:order_id>/", views.holiday_order_detail, name="holiday_order_detail",),
    path("holiday-orders/<int:order_id>/status/", views.holiday_order_status_update, name="holiday_order_status_update",),
    path("holiday-orders/<int:order_id>/payments/", views.holiday_order_payment, name="holiday_order_payment",),
    path("inventory/",views.inventory_list,name="inventory_list",),
    path("inventory/adjust/", views.inventory_adjustment, name="inventory_adjustment",),
    path("inventory/<int:product_id>/history/", views.inventory_history, name="inventory_history",),
    path("catering/menu/", views.catering_menu_list, name="catering_menu_list"),
    path("catering/orders/", views.catering_order_list, name="catering_order_list"),
    path("catering/orders/create/", views.catering_order_create, name="catering_order_create"),
    path("catering/orders/<int:order_id>/", views.catering_order_detail, name="catering_order_detail"),
    path("catering/orders/<int:order_id>/status/", views.catering_order_status_update, name="catering_order_status_update"),
    path("catering/orders/<int:order_id>/payments/", views.catering_order_payment, name="catering_order_payment"),
    path("documents/",views.business_document_list,name="business_document_list",),
    path("documents/upload/", views.business_document_upload, name="business_document_upload",),
    path("documents/<int:document_id>/download/", views.download_business_document,name="download_business_document",),
]
