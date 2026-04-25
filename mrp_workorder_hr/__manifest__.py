# Part of Odoo Module Developed by CandidRoot Solutions Pvt. Ltd.
# See LICENSE file for full copyright and licensing details.
{
    'name': "Employees time registration on Work Orders",
    'version': "18.0.1.0.0",
    'category': "Manufacturing/Manufacturing",
    'license': 'LGPL-3',
    'summary': 'Link module between Mrp II and HR employees',
    'author': 'CandidRoot Solutions Pvt. Ltd.',
    'website': 'https://www.candidroot.com',

    'description': """
This module allows Employees (and not users) to log in to a workorder using a barcode, a PIN number or both.
The actual till still requires one user but an unlimited number of employees can log on to that till and complete manufacturing tasks.
    """,

    # Odoo 18: Added 'web' explicitly to ensure @web core services are available for your JS
    'depends': [
        'web',
        'mrp_workorder',
        'mrp_workcenter',
        'hr_hourly_cost',
        'hr'
    ],

    'data': [
        'views/hr_employee_views.xml',
        'views/mrp_workorder_views.xml',
        'views/mrp_workcenter_views.xml',
        'views/mrp_operation_views.xml',
    ],

    'installable': True,
    'auto_install': ['mrp_workorder', 'hr'],

    'assets': {
        'web.assets_backend': [
            'mrp_workorder_hr/static/src/**/*.js',
            'mrp_workorder_hr/static/src/**/*.scss',
            'mrp_workorder_hr/static/src/**/*.xml',
        ],
        'web.assets_tests': [
            'mrp_workorder_hr/static/tests/tours/**/*',
        ],
    },

}
