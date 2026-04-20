from odoo import models, fields
from odoo.tools import SQL


class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    pos_name = fields.Char(string='POS Name', readonly=True)

    def _select(self):
        return SQL("%s, pc.name AS pos_name", super()._select())

    def _from(self):
        return SQL(
            "%s LEFT JOIN pos_order po ON po.account_move = move.id "
            "LEFT JOIN pos_session ps ON ps.id = po.session_id "
            "LEFT JOIN pos_config pc ON pc.id = ps.config_id",
            super()._from(),
        )

    def _group_by(self):
        return SQL("%s, pc.name", super()._group_by())