{
    'name': 'POS Auto Lot/Serial Selection',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Automatically assigns the oldest lot (FEFO) in POS without popup',
    'depends': ['point_of_sale', 'stock'],
    'data': [],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_auto_lot_selection/static/src/js/pos_order_patch.js',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}