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
        "security/ir.model.access.csv",
        "views/loyalty_program_views.xml",
        "views/pos_config_views.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "ast_fleurop_de_voucher/static/src/app/**/*",
        ],
    },    
    "installable": True,
    "application": False,
    "auto_install": False,
}