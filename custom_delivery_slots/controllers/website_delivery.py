from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale
from datetime import datetime, timedelta, time
import pytz


class WebsiteSaleExtended(WebsiteSale):
    @http.route(['/shop/cart'], type='http', auth="public", website=True)
    def cart(self, **post):
        res = super(WebsiteSaleExtended, self).cart(**post)

        sale_order = request.website.sale_get_order()

        if sale_order:
            # 1. Setup explicit IST Timezone
            tz = pytz.timezone('Asia/Kolkata')
            now_utc = datetime.utcnow()
            now_ist = pytz.utc.localize(now_utc).astimezone(tz)

            # 2. Define standard 5 PM (17:00) cutoff
            cutoff_time = time(17, 0)

            # 3. Determine the effective order date based on cutoff
            effective_date = now_ist.date()
            if now_ist.time() >= cutoff_time:
                effective_date += timedelta(days=1)

            delivery_slot = None
            delivery_day = None

            # 4. Find the next valid configured slot
            for i in range(7):
                check_date = effective_date + timedelta(days=i)
                day_name = check_date.strftime('%A')

                slot = request.env['delivery.slot'].search([('name', '=', day_name)], limit=1)
                if slot:
                    delivery_slot = slot
                    delivery_day = day_name
                    break

            # Write values safely using sudo to avoid access right crashes in cart
            if delivery_day and delivery_slot:
                sale_order.sudo().write({
                    'delivery_day': delivery_day,
                    'slot_id': delivery_slot.id
                })

        res.qcontext['sale_order'] = sale_order
        return res
