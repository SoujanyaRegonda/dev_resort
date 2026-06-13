from odoo import api, fields, models, exceptions
from datetime import datetime, timedelta, time
import pytz


class DeliverySlot(models.Model):
    _name = 'delivery.slot'
    _description = 'Delivery slot'

    name = fields.Char(string='Slot', help="Slot name")
    # time_before is kept for legacy compatibility, but our new logic uses strict IST 17:00
    time_before = fields.Float(string='Time Before (hours)', digits=(2, 2), default=17.00)

    @api.constrains('name')
    def _check_valid_day(self):
        valid_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        for record in self:
            if record.name not in valid_days:
                raise exceptions.ValidationError(f"Invalid day '{record.name}'. Please enter a valid day of the week.")

    def convert_to_time(self, float_value):
        hours, minutes = divmod(int(float_value * 60), 60)
        return time(hours, minutes)

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    delivery_day = fields.Char(string='Delivery Day')
    slot_id = fields.Many2one('delivery.slot', string='Slot ID')

    @api.model_create_multi
    def create(self, vals_list):
        # 1. Setup explicit IST Timezone
        tz = pytz.timezone('Asia/Kolkata')
        now_utc = datetime.utcnow()
        now_ist = pytz.utc.localize(now_utc).astimezone(tz)

        # 2. Define standard 5 PM (17:00) cutoff
        cutoff_time = time(17, 0)

        # 3. Determine the effective order date based on cutoff
        effective_date = now_ist.date()
        if now_ist.time() >= cutoff_time:
            # If after 5 PM, order is logically treated as placed the next day
            effective_date += timedelta(days=1)

        delivery_slot = None
        delivery_day = None

        # 4. Find the next valid configured slot (Lookahead max 7 days)
        for i in range(7):
            check_date = effective_date + timedelta(days=i)
            day_name = check_date.strftime('%A')

            slot = self.env['delivery.slot'].search([('name', '=', day_name)], limit=1)
            if slot:
                delivery_slot = slot
                delivery_day = day_name
                break

        # Apply to all orders in batch
        for vals in vals_list:
            if delivery_day and delivery_slot:
                vals.update({
                    'delivery_day': delivery_day,
                    'slot_id': delivery_slot.id,
                })

        return super(SaleOrder, self).create(vals_list)
