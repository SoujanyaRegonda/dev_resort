# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def _loader_params_product_product(self):
        result = super()._loader_params_product_product()
        fields = result.setdefault("search_params", {}).setdefault("fields", [])
        for field_name in [
            "type",
            "detailed_type",
            "virtual_available",
            "qty_available",
            "incoming_qty",
            "outgoing_qty",
            "quant_text",
        ]:
            if field_name not in fields:
                fields.append(field_name)
        return result

    def _pos_ui_models_to_load(self):
        result = super()._pos_ui_models_to_load()
        model_name = "stock.location"
        if model_name not in result:
            result.append(model_name)
        return result

    def _loader_params_stock_location(self):
        return {
            "search_params": {
                "domain": [("id", "in", self.config_id.stock_location_id.ids)],
                "fields": ["id", "name"],
            }
        }

    def _get_pos_ui_stock_location(self, params):
        return self.env["stock.location"].search_read(**params["search_params"])