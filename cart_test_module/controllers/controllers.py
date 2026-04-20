import json
import logging
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale as BaseWebsiteSale

_logger = logging.getLogger(__name__)


class MyWebsiteCart(BaseWebsiteSale):

    @http.route(['/shop/cart/update_json'], type='json', auth="public", methods=['POST'], website=True, csrf=False)
    def cart_update_json(self, product_id=None, line_id=None, add_qty=None, set_qty=None, display=True, **kw):
        """
        Odoo 18 Double-Encoded Attribute Fix.
        Handles the change where no_variants_attribute_values must be a list of dicts.
        """
        # 1. Identify the attribute keys used by Odoo 18
        for attr_key in ['no_variant_attribute_values', 'no_variants_attribute_values']:
            val = kw.get(attr_key)
            if val:
                # 2. Aggressively decode JSON strings (handles double-encoding)
                data = val
                while isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except (ValueError, TypeError):
                        break

                # 3. Convert flat ID lists into List of Dicts: [{'value': ID}]
                if isinstance(data, list) and data:
                    clean_data = []
                    for item in data:
                        if isinstance(item, dict) and 'value' in item:
                            clean_data.append(item)
                        elif isinstance(item, (int, str)):
                            clean_data.append({'value': int(item)})

                    # 4. Odoo core ALWAYS calls json.loads() on this field in v18.
                    # We MUST pass it back as a single-encoded JSON string.
                    kw[attr_key] = json.dumps(clean_data)

        # 5. Call super with explicit Odoo 18 arguments to avoid positional shifting
        val = super(MyWebsiteCart, self).cart_update_json(
            product_id=product_id,
            line_id=line_id,
            add_qty=add_qty,
            set_qty=set_qty,
            display=display,
            **kw
        )

        # 6. Preserve your custom line total logic
        quantity = kw.get('quantity')
        target_line = kw.get('line_id') or line_id
        if target_line and quantity is not None:
            order_line = request.env['sale.order.line'].sudo().browse(int(target_line))
            if order_line.exists():
                order_line.product_uom_qty = int(quantity)

        return val

    @http.route(['/shop/cart'], type='http', auth="public", website=True)
    def cart(self, **post):
        """Adds line totals to the cart view context."""
        val = super(MyWebsiteCart, self).cart(**post)
        order = request.website.sale_get_order()
        if order:
            order_lines_total = [{'line_id': l.id, 'total': l.price_subtotal} for l in order.order_line]
            val.qcontext.update({'order_lines_total': order_lines_total})
        return val