{
    'name': 'POS Fixed Discount',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Add fixed amount discount functionality to POS using percentage conversion',
    'description': """
        This module adds a fixed discount feature to the Point of Sale screen.

        Features:
        - Fixed amount discount button in the ActionpadWidget
        - Converts a fixed currency amount to a global percentage discount
        - Uses native Odoo line.set_discount() mechanism on every order line
        - Prevents backend crashes with proper 2-decimal rounding
        - Persists the discount amount across session saves / reloads
    """,
    'author': 'Your Company',
    'depends': ['point_of_sale'],
    'data': [],
    # ─────────────────────────────────────────────────────────────────────────
    # IMPORTANT: Odoo 18 uses 'point_of_sale._assets_pos' (with leading
    # underscore) as the POS-specific asset bundle.  The old
    # ─────────────────────────────────────────────────────────────────────────
    'assets': {
        'point_of_sale._assets_pos': [
            # 1. Patch the Order model first so the helper methods exist
            #    before any component tries to call them.
            'pos_fixed_discount/static/src/js/OrderPatch.js',
            # 2. Register the UI component and wire it into ActionpadWidget.
            'pos_fixed_discount/static/src/js/FixedDiscountButton.js',
            # 3. OWL templates – component template + ActionpadWidget extension.
            'pos_fixed_discount/static/src/xml/FixedDiscountButton.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
}
