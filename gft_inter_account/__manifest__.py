{
    'name': 'Internal Transaction',
    'category': 'Accounting/Localizations',
    'summary': 'Manage internal contra transactions, bank transfers, and approvals.',
    'description': """
        This module provides a dedicated workflow for internal bank and cash transfers (Contra Entries).
        Features include:
        - Multi-level department approvals.
        - Automated Journal Entry creation upon submission.
        - Rejection wizard with mandatory reasoning.
        - Activity tracking and Chatter audit logs.
    """,
    'license': 'LGPL-3',
    'depends': [
        'base',
        'mail',
        'account'
    ],
    'data': [
        # 1. Security (MUST be loaded first to prevent installation access errors)
        'security/internal_trans_security.xml',
        'security/ir.model.access.csv',

        # 2. Data & Sequences
        'data/data.xml',
        'data/ir_sequence_data.xml',

        # 3. Wizards
        'wizard/reject_wizard_view.xml',

        # 4. Views
        'views/account_views.xml',
        'views/ledger_payments_views.xml',
        'views/custom_settings_views.xml',
        'views/bill_wise_adjustments.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'gft_inter_account/static/src/js/search_bar.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
