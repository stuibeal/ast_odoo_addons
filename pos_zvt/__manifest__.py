{
    "name": "POS ZVT Payment Terminal",
    "version": "19.0.1.0.0",
    "category": "Point of Sale",
    "summary": "ZVT payment terminal integration for Point of Sale",
    "depends": [
        "point_of_sale",
    ],
    "data": [
        "views/pos_payment_method_views.xml",
        "views/pos_payment_views.xml",
        "views/pos_session_views.xml",
        "views/report_sale_details.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "pos_zvt/static/src/app/payment/payment_zvt.js",
            "pos_zvt/static/src/app/payment/payment_screen_zvt.js",
            "pos_zvt/static/src/app/payment/payment_zvt.xml",
            "pos_zvt/static/src/app/closing_popup/closing_popup.js",
            "pos_zvt/static/src/app/closing_popup/closing_popup.xml",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
