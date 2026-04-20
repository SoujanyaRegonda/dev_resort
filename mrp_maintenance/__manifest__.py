{
    'name': 'Maintenance - MRP',
    'version': "18.0.1.0.0",
    'license': 'LGPL-3',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'Schedule and manage maintenance on machine and tools.',
    'website': 'https://www.odoo.com/app/maintenance',
    'description': """
Maintenance in MRP
==================
* Preventive vs corrective maintenance
* Define different stages for your maintenance requests
* Plan maintenance requests (also recurring preventive)
* Equipments related to workcenters
* MTBF, MTTR, ...
""",
    'depends': ['mrp_workorder', 'maintenance'],
    'data': [
        'views/maintenance_views.xml',
        'views/mrp_views.xml'
    ],
    'demo': ['data/mrp_maintenance_demo.xml'],
    'assets': {
        'web.assets_backend': [
            'mrp_maintenance/static/src/**/*.xml',
        ],
    },
    'auto_install': True,
}
