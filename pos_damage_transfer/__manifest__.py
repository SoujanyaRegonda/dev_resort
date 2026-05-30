{
    'name': 'POS Damage Transfer (v18)',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Track damaged vegetable sales through POS via a dedicated transfer screen',
    'author': 'Soujanya',
    'depends': ['base', 'point_of_sale', 'account','pos_extension'],
    'data': [
        'security/ir.model.access.csv',
        'data/damage_transfer_sequence.xml',
        'security/security.xml',
        'views/damage_transfer_wizard_views.xml',
        'views/damage_transfer_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
