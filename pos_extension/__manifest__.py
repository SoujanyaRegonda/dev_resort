# -*- coding: utf-8 -*-
# Migration Notes (Odoo 16 → Odoo 18):
# - Version format updated to 18.0.x.x
# - Added 'account' and 'product' to depends (used in models.py but missing in v16)
# - Enabled data files that contain actual content (views, templates, security)
# - Receipt.js renamed to models.js (patches PosOrder model - clearer naming)
# - Removed invalid security entry for non-existent pos_extension.pos_extension model
# - 'owl="1"' attribute dropped in all XML templates (Odoo 18 uses OWL by default)
# - report file excluded from data (still fully commented out, preserved for future use)

{
    'name': "POS Extension",

    'summary': """
        Extends POS with SubTotal, MRP pricing, tax breakdown per line,
        invoice enforcement, and invoice report customizations.""",

    'description': """
        POS Extension Features:
        - Displays SubTotal (excluding discount product) in Order Summary
        - Displays Total MRP (Maximum Retail Price with tax) in Order Summary
        - Shows MRP per order line in the POS screen
        - Displays per-line tax breakdown (amount per tax, total tax) in POS
        - Adds SUBTOTAL, TOTAL, and TOTAL M.R.P. to the printed receipt
        - Replaces default receipt order line table with a custom formatted table
        - Enforces invoice generation before allowing payment finalization
        - Adds discount_product_id field to POS Config for subtotal exclusion
        - Adds mrp_price computed field to account.move.line and product.template
    """,
    'license': 'LGPL-3',

    'author': "My Company",
    'website': "https://www.yourcompany.com",

    'category': 'Point of Sale',
    'version': '18.0.0.1',

    # Dependencies:
    # - 'base': Core Odoo
    # - 'point_of_sale': POS module
    # - 'account': Required because we extend account.move.line
    # - 'product': Required because we extend product.template
    'depends': ['base', 'point_of_sale', 'account', 'product','discount_account_invoice'],

    'data': [
        # Security: ir.model.access.csv cleaned up (removed invalid model reference)
        # No new custom models exist; extended models use their own access rules.
        # File kept for structural completeness but has no active entries.
        # 'security/ir.model.access.csv',

        # Backend views and templates
        'views/views.xml',
        'views/templates.xml',
        'views/account_move_views.xml',

        # Report XML is fully commented out (preserved for future activation).
        # 'report/report_invoice_in_pos_extend.xml',
    ],

    'assets': {
        'point_of_sale._assets_pos': [
            'pos_extension/static/src/js/pos_order_patch.js',
            # MUST load before OrderSummary.js and PaymentScreen.js
            'pos_extension/static/src/js/models.js',
            # 'pos_extension/static/src/js/OrderSummary.js',
            'pos_extension/static/src/js/PaymentScreen.js',
            # XML templates for OWL components
            'pos_extension/static/src/xml/OrderSummary.xml',
            'pos_extension/static/src/xml/OrderLineExtendInPos.xml',
            'pos_extension/static/src/xml/OrderLineTax.xml',
        ],
    },

    'demo': [
        'demo/demo.xml',
    ],
}
