from odoo import api, models


# class AccountMoveLine(models.Model):
#     _inherit = 'account.move.line'
#
#     @api.depends('move_id')
#     def _compute_display_type(self):
#         super()._compute_display_type()
#
#         for line in self:
#             if (
#                 line.move_id.is_invoice(include_receipts=True)
#                 and not line.display_type
#                 and line.account_id.account_type == 'liability_current'
#                 and line.account_id.reconcile
#             ):
#                 line.display_type = 'payment_term'
#
#     @api.depends('move_id.partner_id', 'move_id.move_type')
#     def _compute_account_id(self):
#         super()._compute_account_id()
#
#         for line in self:
#             move = line.move_id
#             if not move or not move.is_invoice(include_receipts=True):
#                 continue
#
#             if line.display_type == 'payment_term' and move.is_purchase_document(include_receipts=True):
#                 partner = move.partner_id.commercial_partner_id
#                 account = partner.property_account_payable_id or move.company_id.account_journal_payment_debit_account_id
#
#                 if (
#                     account
#                     and account.account_type in ('liability_payable', 'liability_current')
#                 ):
#                     line.account_id = account