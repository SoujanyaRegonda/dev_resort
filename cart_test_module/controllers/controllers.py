import json
import ast
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale as BaseWebsiteSale


class MyWebsiteCart(BaseWebsiteSale):

    @http.route(['/shop/cart'], type='http', auth="public", website=True)
    def cart(self, **post):
        response = super().cart(**post)
        order = request.website.sale_get_order()
        order_lines_total = []
        if order:
            for line in order.order_line:
                order_lines_total.append({
                    'line_id': line.id,
                    'total': line.price_subtotal,
                })
        response.qcontext.update({
            'order_lines_total': order_lines_total,
        })
        return response

    @http.route(['/shop/cart/update_json'], type='json', auth="public", methods=['POST'], website=True, csrf=False)
    def cart_update_json(self, product_id, line_id=None, add_qty=None, set_qty=None, **kw):
        """ Robust fix for Odoo 18 attribute parsing """

        # Odoo 18 expects these two specific keys
        keys_to_parse = ['no_variant_attribute_values', 'custom_values']

        for key in keys_to_parse:
            if key in kw:
                val = kw[key]

                # 1. If it's a string, safely parse it
                if isinstance(val, str):
                    try:
                        # Try standard JSON first
                        val = json.loads(val)
                    except (ValueError, TypeError):
                        try:
                            # Fallback for single quotes e.g., "[{'value': 1}]"
                            val = ast.literal_eval(val)
                        except (ValueError, TypeError, SyntaxError):
                            val = []

                # 2. If it parsed into a single dictionary, wrap it in a list
                if isinstance(val, dict):
                    val = [val]

                # 3. If it's somehow still not a list, force it to be an empty list to prevent crash
                if not isinstance(val, list):
                    val = []

                # Reassign the cleaned data back to kwargs
                kw[key] = val

        return super(MyWebsiteCart, self).cart_update_json(
            product_id=product_id,
            line_id=line_id,
            add_qty=add_qty,
            set_qty=set_qty,
            **kw
        )