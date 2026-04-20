# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "MRP Subcontracting Studio",
    'license': 'LGPL-3',
    'summary': "Bridge module for MRP subcontracting and studio to avoid some conflicts",
    'description': "Bridge module for MRP subcontracting and studio",
    'category': 'Manufacturing/Manufacturing',
    'version': "18.0.1.0.0",
    'depends': ['mrp_subcontracting'],
    'auto_install': True,
    'assets': {
        'mrp_subcontracting.webclient': [
            ('remove', 'web_studio/static/src/legacy/studio_legacy_service.js'),
            ('remove', 'web_studio/static/src/studio_service.js'),
            ('remove', 'web_studio/static/src/views/list/list_renderer.js'),
        ],
    }
}
