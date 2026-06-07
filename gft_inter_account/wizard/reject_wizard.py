from odoo import api, fields, models, _


class RejectTransactionWizard(models.TransientModel):
    _name = 'reject.transaction.wizard'
    _description = 'Reject Transaction Wizard'

    reason = fields.Text(string="Rejection Reason", required=True)

    def action_confirm_reject(self):
        """Passes the reason back to the main transaction and triggers the cancellation."""
        # active_id is automatically passed by Odoo when a wizard is opened from a form
        transaction_id = self.env.context.get('active_id')
        if transaction_id:
            transaction = self.env['internal.transaction'].browse(transaction_id)
            transaction._process_rejection(self.reason)
