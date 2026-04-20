# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

{
    "name": "POS Stock in Odoo",
    "version": "18.0.0.1",
    "category": "Point of Sale",
    "depends": ["base", "sale_management", "stock", "point_of_sale"],
    "author": "BrowseInfo",
    "summary": "Display POS stock quantity on POS screen, product stock in POS, POS order stock, mobile POS inventory management, warehouse quantity and product qty in point of sale.",
    "price": 29,
    "currency": "EUR",
    "description": """
POS Stock in Odoo

This module helps display product stock in the POS screen and control
ordering behavior based on available or on-hand quantity.

Main features:
- Show stock in POS
- Show on-hand or available quantity
- Restrict POS orders when stock is unavailable
- Allow threshold-based stock denial
- Choose stock badge position
- Choose stock source from all warehouses or current session warehouse
- Show low-stock products
- Sync product stock in POS
    """,
    "website": "https://www.browseinfo.com",
    "data": [
        "views/custom_pos_config_view.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "bi_pos_stock/static/src/css/stock.css",
            "bi_pos_stock/static/src/js/SyncStock.js",
            "bi_pos_stock/static/src/js/models.js",
            "bi_pos_stock/static/src/js/Chrome.js",
            "bi_pos_stock/static/src/js/ProductLowStock.js",
            "bi_pos_stock/static/src/js/LowStockLine.js",
            "bi_pos_stock/static/src/js/OrderWidget.js",
            "bi_pos_stock/static/src/js/LowStockProducts.js",
            "bi_pos_stock/static/src/js/Screens/ProductScreen.js",
            "bi_pos_stock/static/src/js/Screens/ProductsWidget.js",
            "bi_pos_stock/static/src/xml/**/*",
        ],
    },
    "auto_install": False,
    "installable": True,
    "images": ["static/description/Banner.gif"],
    "license": "OPL-1",
}