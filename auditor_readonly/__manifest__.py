{
    'name': 'Global Auditor Read-Only',
    'version': '18.0.1.0.0',
    'category': 'Security',
    'summary': 'Provides a global read-only auditor flag for users',
    'depends': ['base'],
    'data': [
        'views/res_users_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}