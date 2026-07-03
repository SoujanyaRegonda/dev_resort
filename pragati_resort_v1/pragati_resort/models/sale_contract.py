from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PragatiPropertySale(models.Model):
    _name = 'pragati.property.sale'
    _description = 'Property Sale & Maintenance Contract'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    name = fields.Char(string='Contract Reference', required=True, copy=False, readonly=True,
                       default=lambda self: _('New'))

    # Customer Details
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    mobile = fields.Char(string='Mobile Number')
    email = fields.Char(string='Email ID')

    # Property Details
    venture_id = fields.Many2one('pragati.venture', string='Venture', tracking=True)
    property_id = fields.Many2one('pragati.property', string='Property Unit', tracking=True)
    property_type = fields.Selection(related='property_id.property_type', string="Property Type")

    # Financial Details (Now strictly related to the Property model for auto-fetching)
    plot_maintenance_amount = fields.Monetary(
        related='property_id.plot_annual_maintenance',
        string='Plot Maintenance (Annual)',
        currency_field='currency_id',
        store=True,
        readonly=True
    )
    villa_maintenance_amount = fields.Monetary(
        related='property_id.villa_monthly_maintenance',
        string='Villa Maintenance (Monthly)',
        currency_field='currency_id',
        store=True,
        readonly=True
    )
    currency_id = fields.Many2one('res.currency', related='property_id.currency_id')

    # System Links to Native Odoo Apps
    sale_order_id = fields.Many2one('sale.order', string='Plot Sale Order', readonly=True)
    invoice_ids = fields.Many2many('account.move', string='Villa Maintenance Invoices', readonly=True)

    # Smart Button Compute Fields
    sale_order_count = fields.Integer(compute='_compute_document_counts', string='Sale Orders')
    invoice_count = fields.Integer(compute='_compute_document_counts', string='Invoices')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active / Billed')
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pragati.property.sale') or _('New')
        return super().create(vals_list)

    @api.depends('sale_order_id', 'invoice_ids')
    def _compute_document_counts(self):
        """Calculates the number of generated documents for the Smart Buttons"""
        for record in self:
            record.sale_order_count = 1 if record.sale_order_id else 0
            record.invoice_count = len(record.invoice_ids)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """Auto-fetch customer registration data when a partner is selected."""
        if self.partner_id:
            registration = self.env['pragati.customer'].search([('partner_id', '=', self.partner_id.id)], limit=1)
            if registration:
                self.venture_id = registration.venture_id.id
                self.property_id = registration.property_id.id
                self.mobile = registration.mobile or self.partner_id.mobile or self.partner_id.phone
                self.email = registration.email or self.partner_id.email
                # Note: We no longer need to fetch maintenance amounts here manually.
                # The 'related' fields handle it automatically and flawlessly.

    def _get_or_create_service_product(self):
        """Helper function to ensure a generic Maintenance product exists in Odoo."""
        product = self.env['product.product'].search([('name', '=', 'Property Maintenance')], limit=1)
        if not product:
            product = self.env['product.product'].create({
                'name': 'Property Maintenance',
                'type': 'service',
                'list_price': 0.0,
            })
        return product

    def action_create_sale_order(self):
        """Generate a standard Sale Order ONLY for the Plot setup/maintenance."""
        for record in self:
            if not record.property_id:
                raise UserError(_("Please ensure a Property Unit is linked first."))
            if record.sale_order_id:
                raise UserError(_("A Sale Order already exists for this contract."))

            product = self._get_or_create_service_product()

            sale_order = self.env['sale.order'].create({
                'partner_id': record.partner_id.id,
                'order_line': [(0, 0, {
                    'product_id': product.id,
                    'name': f"Annual Plot Maintenance Charge for {record.property_id.name}",
                    'product_uom_qty': 1,
                    'price_unit': record.plot_maintenance_amount,
                })]
            })
            record.sale_order_id = sale_order.id
            record.state = 'active'

            return {
                'effect': {
                    'fadeout': 'slow',
                    'message': _('Plot Sale Order Generated Successfully!'),
                    'type': 'rainbow_man',
                }
            }

    def action_create_invoice(self):
        """Generate recurring monthly maintenance invoices ONLY if it is a Villa."""
        for record in self:
            if not record.property_id:
                raise UserError(_("Please ensure a Property Unit is linked first."))
            if record.property_type != 'villa':
                raise UserError(
                    _("Monthly Maintenance Invoices can only be created once the property is converted to a Villa."))

            product = self._get_or_create_service_product()

            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': record.partner_id.id,
                'invoice_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'name': f"Monthly Villa Maintenance Charge - {record.property_id.name}",
                    'quantity': 1,
                    'price_unit': record.villa_maintenance_amount,
                })]
            })
            record.invoice_ids = [(4, invoice.id)]
            record.state = 'active'

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Villa Invoice Drafted!'),
                    'message': _('A new monthly maintenance invoice for the Villa has been drafted.'),
                    'type': 'success',
                    'sticky': False,
                    'next': {'type': 'ir.actions.client', 'tag': 'reload'},
                }
            }

    # --- Smart Button Actions ---
    def action_view_sale_order(self):
        """Opens the linked Sale Order in a list view"""
        self.ensure_one()
        return {
            'name': _('Plot Sale Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('id', '=', self.sale_order_id.id)] if self.sale_order_id else [('id', '=', False)],
            'context': {'create': False},
        }

    def action_view_invoices(self):
        """Opens the linked Invoices in a list view"""
        self.ensure_one()
        return {
            'name': _('Villa Maintenance Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'context': {'create': False},
        }