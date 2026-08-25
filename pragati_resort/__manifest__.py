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
    'depends': ['base', 'portal', 'mail', 'sale_management', 'account', 'hr', 'pragati_custom_module', 'website', 'rating'],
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
        'templates_views/family_template_views.xml',
        'views/room_request_views.xml',
        'templates_views/portal_room_request_templates.xml',
        'templates_views/patrol_templates.xml',
        'views/security_patrol_views.xml',
        'report/security_gate_report.xml',
        'views/website_homepage.xml',
        'templates_views/website_properties.xml',
        'templates_views/operational_dashboard_views.xml',
        'views/amc_due_list_views.xml',
        'report/amc_receipt_report.xml',

        'templates_views/my_properties_views.xml',
        'views/security_gate_setup_views.xml',
        'templates_views/customer_portal_views.xml',
        'views/owner_gate_entery_logs_views.xml',
        'templates_views/guest_entry_templates_views.xml',
        'views/guest_entry_views.xml',
        'views/domastic_helper_views.xml',
        'templates_views/domastic_helper_temlate_views.xml',
        'views/plot_image_request_views.xml',
        'templates_views/plot image_request_templates_views.xml',
        'views/report_amc_views.xml',

        'security/complaint_management_security.xml',
        'data/complaint_management_data.xml',
        'views/complaint_management_views.xml',
        'templates_views/complaint_portal_template.xml',

        'views/property_transfer_views.xml',
        'templates_views/amc_ledger_interactive_views.xml',
        'templates_views/paperformat_amc_owner_statement_views.xml',
        'views/amc_due_schedule_views.xml',
        'views/complaint_request_views.xml',
        'templates_views/complaint_request_template_views.xml',
        'templates_views/main_page_template_views.xml',
        'templates_views/header_login.xml',

    ],

    'assets': {
        'web.assets_backend': [
            'pragati_resort/static/src/js/systray_scanner.js',
            'pragati_resort/static/src/xml/systray_scanner.xml',
            'pragati_resort/static/src/css/menu_hover.css',

        ],
    },

    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
