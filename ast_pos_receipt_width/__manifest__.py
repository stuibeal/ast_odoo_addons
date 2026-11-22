{
    "name": "AST POS Receipt Width",
    "version": "19.0.1.0.0",
    "category": "Point of Sale",
    "summary": "Configurable POS receipt raster width by paper size and printer DPI",
    "depends": ["point_of_sale"],
    "data": ["views/res_config_settings_views.xml"],
    "assets": {
        "point_of_sale._assets_pos": [
            "ast_pos_receipt_width/static/src/js/receipt_width.js",
            "ast_pos_receipt_width/static/src/css/receipt_width.css",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
