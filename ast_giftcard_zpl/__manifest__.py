{
    "name": "AST Gift Card ZPL",
    "version": "19.0.1.0.0",
    "summary": "Native ZPL gift card printing from POS",
    "category": "Point of Sale",
    "author": "AST",
    "license": "AGPL-3",
    "depends": [
        "pos_loyalty",
        "printer_zpl2",
    ],
    "data": [
        "data/giftcard_label.xml",
        "views/loyalty_program_views.xml",
        "data/giftcard_actions.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
