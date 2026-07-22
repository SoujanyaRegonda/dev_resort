# -*- coding: utf-8 -*-
{
    'name': 'Pragati Green Meadows & Resort Management',
    'version': '1.0',
    'summary': 'Manage Ventures, Sectors, Plots, Villas, and Maintenance Subscriptions',
    'sequence': 1,
    'description': """
Pragati Green Meadows & Resort Limited Customization Module
===========================================================
This core module handles the specialized real estate and resort infrastructure requirements:
* Hierarchy Management: Ventures -> Sectors -> Plots / Villas
* Dynamic Conversions: Seamless conversion of structural units from Plots to Villas while preserving historical records and naming conventions (e.g., PGV-67 G).
* Auto-adjusting Maintenance Cycles: Automatic transition from Annual billing schedules (Plots) to Monthly billing cycles (Villas).
    """,
    'category': 'Real Estate/Hospitality',
    'author': 'Soujanya / IT Team',
    'depends': ['base', 'mail', 'sale_management', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/security_rules.xml',
        'data/sequence.xml',
        'views/customer_views.xml',
        'views/property_units_views.xml',
        'views/sale_contract_views.xml',
        'views/tenant_views.xml',
        'views/villa_assignment_views.xml',
        'views/menu.xml',
        'views/pragati_dashboard_views.xml',
        'report/pragati_property_reports.xml',
        'report/pragati_customer_reports.xml',
        'report/pragati_contract_reports.xml',
        'views/fruit_distribution_engine_views.xml',
        'report/pragati_fruit_reports.xml',
        'views/family_views.xml',
        'templates_views/family_template_views.xml',
        'views/room_request_views.xml',
        'templates_views/portal_room_request_templates.xml',
        'templates_views/patrol_templates.xml',
        'views/security_patrol_views.xml',
        'report/security_gate_report.xml',
        'views/website_homepage.xml',
        'templates_views/website_properties.xml',
        'templates_views/operational_dashboard_views.xml',

    ],

    'assets': {
        'web.assets_backend': [
            'pragati_resort/static/src/js/systray_scanner.js',
            'pragati_resort/static/src/xml/systray_scanner.xml',
            # 'pragati_resort/static/src/css/menu_hover.css',

        ],
    },

    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
