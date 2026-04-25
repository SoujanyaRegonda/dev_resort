# -*- coding: utf-8 -*-

{
    'name': 'Zip Location',
    'version': '18.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'Website',
    'author': 'Your Name/Company',
    'depends': [
        'base',
        'web',
        'mail',
        'contacts',
        'auth_signup',
        'website',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/zip_template.xml',
        'views/zip_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'my_zip_loc/static/src/js/zip_code.js',
        ],
    },
    'installable': True,
    'application': False,
}