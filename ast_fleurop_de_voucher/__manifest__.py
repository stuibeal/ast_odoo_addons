{
    "name": "Fleurop DE Voucher",
    "version": "19.0.1.0.0",
    "summary": "Integration der Fleurop-Gutscheine in Odoo POS",
    "author": "AST",
    "license": "AGPL-3",
    "category": "Sales/Point of Sale",
    "depends": [
        "pos_loyalty",
    ],
    "external_dependencies": {
        "python": ["requests"],
    },
    "data": [
        "views/loyalty_program_views.xml",
        "views/pos_config_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}