from odoo import api, models


# class AccountPaymentRegister(models.TransientModel):
#     _inherit = 'account.payment.register'
#
#     @api.model
#     def _get_line_batch_request_domain(self, line_ids):
#         domain = super()._get_line_batch_request_domain(line_ids)
#
#         for i, condition in enumerate(domain):
#             if (
#                 isinstance(condition, (list, tuple))
#                 and len(condition) >= 3
#                 and condition[0] == 'account_id.account_type'
#                 and condition[1] == 'in'
#             ):
#                 values = list(condition[2]) if isinstance(condition[2], (list, tuple)) else [condition[2]]
#                 if 'liability_current' not in values:
#                     values.append('liability_current')
#                 domain[i] = (condition[0], condition[1], tuple(values))
#                 break
#
#         return domain