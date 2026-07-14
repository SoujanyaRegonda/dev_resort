from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PragatiPropertySale(models.Model):
    _name = 'pragati.property.sale'
    _description = 'Property AMC Billing Contract'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    name = fields.Char(string='Contract Reference', required=True, copy=False, readonly=True,
                       default=lambda self: _('New'))
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    # Direct Owner Linking
    partner_id = fields.Many2one('res.partner', string='Property Owner', required=True, tracking=True)

    # Auto-fetched Owner Details
    mobile = fields.Char(string='Mobile Number', tracking=True)
    email = fields.Char(string='Email ID', tracking=True)
    passbook_number = fields.Char(string='Passbook Number', tracking=True)

    # Property Details
    property_id = fields.Many2one('pragati.property', string='Property Unit', required=True, tracking=True)
    venture_id = fields.Many2one(related='property_id.venture_id', string='Venture', store=True)
    property_type = fields.Selection(related='property_id.property_type', string="Property Type")

    # Financial Sync
    plot_maintenance_amount = fields.Monetary(related='property_id.plot_annual_maintenance',
                                              string='Plot Maintenance (Annual)', currency_field='currency_id')
    villa_maintenance_amount = fields.Monetary(related='property_id.villa_monthly_maintenance',
                                               string='Villa Maintenance (Monthly)', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', related='property_id.currency_id')

    # NEW: Separated Invoice Tracking
    annual_invoice_ids = fields.Many2many('account.move', 'sale_annual_invoice_rel', string='Annual Invoices',
                                          readonly=True)
    monthly_invoice_ids = fields.Many2many('account.move', 'sale_monthly_invoice_rel', string='Monthly Invoices',
                                           readonly=True)

    annual_invoice_count = fields.Integer(compute='_compute_invoice_counts', string='Annual Invoices')
    monthly_invoice_count = fields.Integer(compute='_compute_invoice_counts', string='Monthly Invoices')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """Auto-fetches the mobile, email, and passbook number from the Owner Details"""
        if self.partner_id:
            owner = self.env['pragati.customer'].search([('partner_id', '=', self.partner_id.id)], limit=1)
            if owner:
                self.mobile = owner.mobile
                self.email = owner.email
                self.passbook_number = owner.passbook_number
            else:
                self.mobile = self.partner_id.mobile or self.partner_id.phone
                self.email = self.partner_id.email
                self.passbook_number = ''

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pragati.property.sale') or _('New')
        return super().create(vals_list)

    @api.depends('annual_invoice_ids', 'monthly_invoice_ids')
    def _compute_invoice_counts(self):
        for record in self:
            record.annual_invoice_count = len(record.annual_invoice_ids)
            record.monthly_invoice_count = len(record.monthly_invoice_ids)

    def _get_or_create_service_product(self):
        product = self.env['product.product'].search([('name', '=', 'Property Maintenance')], limit=1)
        if not product:
            product = self.env['product.product'].create({
                'name': 'Property Maintenance',
                'type': 'service',
                'list_price': 0.0,
            })
        return product

    # ==========================================
    # ANNUAL INVOICE LOGIC (Plots & Villas)
    # ==========================================
    def action_generate_annual_invoice(self):
        for record in self:
            if not record.property_id:
                raise UserError(_("Please select a Property Unit first."))

            amount = record.plot_maintenance_amount
            if amount <= 0:
                raise UserError(_("The Annual maintenance amount is 0. Please update the property pricing."))

            product = self._get_or_create_service_product()
            desc = f"Annual Plot Maintenance Charge - {record.property_id.name}"

            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': record.partner_id.id,
                'invoice_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'name': desc,
                    'quantity': 1,
                    'price_unit': amount,
                })]
            })

            record.annual_invoice_ids = [(4, invoice.id)]
            record.state = 'active'

            return self._return_success_notification()

    def action_view_annual_invoices(self):
        self.ensure_one()
        return {
            'name': _('Annual Maintenance Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.annual_invoice_ids.ids)],
            'context': {'create': False},
        }

    # ==========================================
    # MONTHLY INVOICE LOGIC (Villas Only)
    # ==========================================
    def action_generate_monthly_invoice(self):
        for record in self:
            if not record.property_id or record.property_type == 'plot':
                raise UserError(_("Monthly invoicing is only applicable for Villas."))

            amount = record.villa_maintenance_amount
            if amount <= 0:
                raise UserError(_("The Monthly maintenance amount is 0. Please update the property pricing."))

            product = self._get_or_create_service_product()
            desc = f"Monthly Villa Maintenance Charge - {record.property_id.name}"

            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': record.partner_id.id,
                'invoice_line_ids': [(0, 0, {
                    'product_id': product.id,
                    'name': desc,
                    'quantity': 1,
                    'price_unit': amount,
                })]
            })

            record.monthly_invoice_ids = [(4, invoice.id)]
            record.state = 'active'

            return self._return_success_notification()

    def action_view_monthly_invoices(self):
        self.ensure_one()
        return {
            'name': _('Monthly Maintenance Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.monthly_invoice_ids.ids)],
            'context': {'create': False},
        }

    def _return_success_notification(self):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Invoice Drafted!'),
                'message': _('The maintenance invoice has been generated successfully.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }