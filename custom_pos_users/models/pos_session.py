from odoo import models, api
from odoo.exceptions import AccessError


class PosSession(models.Model):
    _inherit = 'pos.session'

    @api.model_create_multi
    def create(self, vals_list):
        sessions = super(PosSession, self).create(vals_list)
        user = self.env.user

        # Apply restriction only for non-admin POS users
        if not user.has_group('point_of_sale.group_pos_manager') and user.has_group('point_of_sale.group_pos_user'):
            partner = user.partner_id
            for session in sessions:
                # ONLY block if a specific shop is assigned AND it doesn't match the session
                if partner.shop_of_pos_id and session.config_id.id != partner.shop_of_pos_id.id:
                    raise AccessError("You are restricted to your assigned POS shop. You cannot open this session.")

        return sessions