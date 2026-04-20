# -*- coding: utf-8 -*-
from odoo import models

class PosSession(models.Model):
    _inherit = 'pos.session'

    def _loader_params_product_product(self):
        result = super()._loader_params_product_product()
        # FIXED: Ensure we don't duplicate fields and cause ORM crashes
        new_fields = [
            'type', 'virtual_available', 'qty_available',
            'incoming_qty', 'outgoing_qty', 'quant_text',
        ]
        for field in new_fields:
            if field not in result['search_params']['fields']:
                result['search_params']['fields'].append(field)
        return result

    def _pos_ui_models_to_load(self):
        result = super()._pos_ui_models_to_load()
        if 'stock.location' not in result:
            result.append('stock.location')
        return result

    def _loader_params_stock_location(self):
        return {
            'search_params': {
                'domain': [('id', 'in', self.config_id.stock_location_id.ids)],
                'fields': ['id', 'name'],
            }
        }

    def _get_pos_ui_stock_location(self, params):
        return self.env['stock.location'].search_read(**params['search_params'])