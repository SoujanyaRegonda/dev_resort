from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    # The 'check_company=True' attribute replaces the manual company_id domain check.
    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        required=True,
        change_default=True,
        tracking=True,
        check_company=True,
        domain="[('state', '=', 'approve')]",
        help="You can find a vendor by its Name, TIN, Email or Internal Reference."
    )
