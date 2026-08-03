from odoo import models, fields


class PragatiAmcDuePaymentBatch(models.Model):
    """Created right before we redirect the owner to /payment/pay for a
    multi-due checkout. Lets PaymentTransaction._post_process() (in
    amc_due_list.py) know which dues that transaction was meant to settle,
    without stuffing due IDs into the URL."""
    _name = 'pragati.amc.due.payment.batch'
    _description = 'AMC Due Payment Batch'

    reference = fields.Char(required=True, index=True, copy=False)
    partner_id = fields.Many2one('res.partner', required=True)
    due_ids = fields.Many2many('pragati.amc.due', string='Dues')
    consumed = fields.Boolean(default=False, copy=False)



# =========================================================================
# NATIVE ODOO PAYMENT GATEWAY LISTENER (PORTAL CHECKOUT)
# =========================================================================
class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        """
        Listens for successful transactions from Razorpay/Stripe/Demo.

        Reference shapes we care about:
          DUE/<due name>-<timestamp>   -> single due, paid from its detail page
          DUES-<partner id>-<timestamp> -> multiple dues, paid together from
                                           the /my/dues list (owner ticked
                                           several dues and hit "Pay selected")

        Both paths end up creating one pragati.amc.clearance covering all
        the relevant dues, then reuse the existing payment wizard to
        register the account.payment and distribute it across the dues.
        """
        super()._post_process()

        for tx in self.filtered(lambda t: t.state == 'done'):
            if not tx.reference:
                continue

            dues = self.env['pragati.amc.due']
            partner = False

            if tx.reference.startswith('DUE/'):
                # Existing single-due flow, unchanged.
                due_ref = tx.reference.split('-')[0]
                due = self.env['pragati.amc.due'].sudo().search([('name', '=', due_ref)], limit=1)
                if due:
                    dues = due
                    partner = due.partner_id

            elif tx.reference.startswith('DUES-'):
                batch = self.env['pragati.amc.due.payment.batch'].sudo().search(
                    [('reference', '=', tx.reference), ('consumed', '=', False)], limit=1)
                if batch:
                    dues = batch.due_ids
                    partner = batch.partner_id
                    batch.consumed = True

            dues = dues.filtered(lambda d: d.amount_residual > 0)
            if not dues or not partner:
                continue

            # Auto-create the Clearance & Official Receipt covering every due
            clearance = self.env['pragati.amc.clearance'].sudo().create({
                'clearance_type': 'direct',
                'partner_id': partner.id,
                'due_ids': [(6, 0, dues.ids)],
                'state': 'draft',
            })

            # Try to use the journal associated with the Payment Provider,
            # otherwise fallback to any Bank/Cash journal
            journal = tx.provider_id.journal_id or self.env['account.journal'].sudo().search([
                ('type', 'in', ['bank', 'cash']),
                ('company_id', '=', dues[0].company_id.id)
            ], limit=1)

            if journal:
                # Same wizard used by the single-due flow - it already
                # sorts due_ids by due_date and distributes tx.amount
                # across as many of them as it covers.
                wizard = self.env['pragati.payment.wizard'].sudo().create({
                    'clearance_id': clearance.id,
                    'journal_id': journal.id,
                    'amount': tx.amount,
                    'payment_date': fields.Date.context_today(self),
                })
                wizard.action_confirm_payment()

    def create(self, vals_list):
        txs = super().create(vals_list)
        for tx in txs:
            if tx.landing_route:
                continue  # something else already set it, don't clobber

            if tx.reference.startswith('DUE/'):
                # reference is "<due.name>-<timestamp>", e.g.
                # "DUE/2026/000013-1785320067" - due.name has no hyphens
                # of its own, so splitting on the first '-' recovers it.
                due_name = tx.reference.rsplit('-', 1)[0]
                due = self.env['pragati.amc.due'].sudo().search(
                    [('name', '=', due_name)], limit=1)
                if due:
                    tx.landing_route = f'/my/dues/{due.id}?pay_status=success'

            elif tx.reference.startswith('DUES-'):
                # batch payment (portal_my_dues_pay_selected) - no single
                # due to land on, send them to the list instead.
                tx.landing_route = '/my/dues?pay_status=success'

        return txs