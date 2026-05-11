from odoo import models, fields, api


class PosOrder(models.Model):
    _inherit = "pos.order"

    # technical name for 'General Notes' tab in POS Order
    general_note = fields.Text(string='General Note')

    @api.model
    def _process_order(self, order, existing_order):
        """
        Ensures the note is captured from the POS frontend dictionary.
        """
        if isinstance(order, dict):
            if 'note' in order and not order.get('general_note'):
                order['general_note'] = order.get('note')

            # Line-level safety scan
            if not order.get('general_note') and order.get('lines'):
                for line in order['lines']:
                    if len(line) >= 3 and isinstance(line[2], dict) and line[2].get('note'):
                        order['general_note'] = line[2]['note']
                        break

        return super()._process_order(order, existing_order)

    def _prepare_invoice_vals(self):
        """
        Populates only the specific Narration field seen in the UI,
        leaving standard Terms and Conditions (narration) untouched.
        """
        vals = super()._prepare_invoice_vals()
        if self.general_note:
            vals['payment_narration'] = self.general_note

        return vals
