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
        """ Exact match to Odoo 18 website_sale signature """
        return super(MyWebsiteCart, self).cart_update_json(
            product_id=product_id,
            line_id=line_id,
            add_qty=add_qty,
            set_qty=set_qty,
            **kw
        )