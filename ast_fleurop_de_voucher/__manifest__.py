{
    "name": "Fleurop DE Voucher",
    "version": "19.0.1.0.0",
    "summary": "Integration der Fleurop-Gutscheine in Odoo POS",
    "description": """
        Integration der Fleurop-Gutscheine in Odoo POS.

        * Verkauf von Festwert- und Flexwertgutscheinen
        * Vollstaendige Einloesung und Teileinloesung
        * Restwertverarbeitung ueber Odoo-Geschenkkarten
        * Persistentes Buchungsjournal mit Schutz vor Doppelbuchungen
        * Unterstuetzung der Fleurop-Testumgebung
        """,
    "author": "Alfred Stuiber",
    "license": "AGPL-3",
    "category": "Sales/Point of Sale",
    "depends": [
        "point_of_sale",
    ],
    "external_dependencies": {
        "python": ["requests"],
    },
    "data": [
        "security/ir.model.access.csv",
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