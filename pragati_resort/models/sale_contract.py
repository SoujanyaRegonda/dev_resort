from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PragatiPropertySale(models.Model):
    _name = 'pragati.property.sale'
    _description = 'Property AMC Billing Contract'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    name = fields.Char(string='Contract Reference', required=True, copy=False, readonly=True, default=lambda self: _('New'))
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    partner_id = fields.Many2one('res.partner', string='Property Owner', required=True, tracking=True)
    mobile = fields.Char(string='Mobile Number', tracking=True)
    email = fields.Char(string='Email ID', tracking=True)
    passbook_number = fields.Char(string='Passbook Number', tracking=True)

    property_id = fields.Many2one('pragati.property', string='Property Unit', required=True, tracking=True)
    venture_id = fields.Many2one(related='property_id.venture_id', string='Venture', store=True)
    sector_id = fields.Many2one(related='property_id.sector_id', string='Sector', store=True)
    property_type = fields.Selection(related='property_id.property_type', string="Property Type")

    # Link back to the Owner Details record (pragati.customer) matching this
    # contract's partner, purely so front-desk staff can search an AMC
    # Contract by scheme, registration number, or a family/allowed-person
    # name - the details a customer paying an old AMC bill is most likely
    # to actually remember.
    owner_customer_id = fields.Many2one(
        'pragati.customer', string='Owner Record', compute='_compute_owner_customer_id',
        store=True, help="Matching Owner Details record for this contract's Property Owner.",
    )

    associate_code = fields.Char(string='Associate')
    branch = fields.Char(string='Branch')
    zone = fields.Char(string='Zone', default='REGD.')
    approval_status = fields.Selection([
        ('approved', 'Approved'),
        ('not_approved', 'Not Approved'),
    ], string='Approval Status', default='not_approved', tracking=True)
    scheme = fields.Char(related='owner_customer_id.scheme', string='Scheme', store=True)
    registration_no = fields.Char(related='owner_customer_id.registration_no', string='Registration No.', store=True)
    registration_at = fields.Char(related='owner_customer_id.registration_at', string='Registration At', store=True)
    allowed_persons_names = fields.Char(
        related='owner_customer_id.allowed_persons_names', string='Family / Allowed Persons', store=True,
    )

    plot_maintenance_amount = fields.Monetary(related='property_id.plot_annual_maintenance', string='Plot Maintenance (Annual)', currency_field='currency_id')
    villa_maintenance_amount = fields.Monetary(related='property_id.villa_monthly_maintenance', string='Villa Maintenance (Monthly)', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', related='property_id.currency_id')

    due_list_ids = fields.One2many('pragati.amc.due', 'contract_id', string='Due Lists')
    annual_due_count = fields.Integer(compute='_compute_due_counts', string='Annual Dues')
    monthly_due_count = fields.Integer(compute='_compute_due_counts', string='Monthly Dues')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            owner = self.env['pragati.customer'].search([('partner_id', '=', self.partner_id.id)], limit=1)
            if owner:
                self.mobile = owner.mobile
                self.email = owner.email
                self.passbook_number = owner.passbook_number

    @api.depends('partner_id')
    def _compute_owner_customer_id(self):
        for record in self:
            record.owner_customer_id = self.env['pragati.customer'].search(
                [('partner_id', '=', record.partner_id.id)], limit=1
            ) if record.partner_id else False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pragati.property.sale') or _('New')
        return super().create(vals_list)

    @api.depends('due_list_ids', 'due_list_ids.due_date', 'due_list_ids.period_type')
    def _compute_due_counts(self):
        for record in self:
            record.annual_due_count = len(record.due_list_ids.filtered(lambda d: d.period_type == 'annual'))
            record.monthly_due_count = len(record.due_list_ids.filtered(lambda d: d.period_type == 'monthly'))

    def action_generate_annual_due(self):
        for record in self:
            if not record.property_id:
                raise UserError(_("Please select a Property Unit first."))
            if not record.property_id.tax_id:
                raise UserError(_("Please set the Applicable Tax (GST) on the Property Unit first!"))

            amount = record.plot_maintenance_amount
            if amount <= 0:
                raise UserError(_("The Annual maintenance amount is 0. Please update the property pricing."))

            self.env['pragati.amc.due'].create({
                'contract_id': record.id,
                'period_type': 'annual',
                'amount_untaxed': amount,
            })
            record.state = 'active'
            return self._return_success_notification()

    def action_view_annual_dues(self):
        self.ensure_one()
        annual_dues = self.due_list_ids.filtered(lambda d: d.period_type == 'annual')
        return {
            'name': _('Annual Due Lists'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.amc.due',
            'view_mode': 'list,form',
            'domain': [('id', 'in', annual_dues.ids)],
            'context': {'create': False},
        }

    def action_generate_monthly_due(self):
        for record in self:
            if not record.property_id or record.property_type == 'plot':
                raise UserError(_("Monthly billing is only applicable for Villas."))
            if not record.property_id.tax_id:
                raise UserError(_("Please set the Applicable Tax (GST) on the Property Unit first!"))

            amount = record.villa_maintenance_amount
            if amount <= 0:
                raise UserError(_("The Monthly maintenance amount is 0. Please update the property pricing."))

            self.env['pragati.amc.due'].create({
                'contract_id': record.id,
                'period_type': 'monthly',
                'amount_untaxed': amount,
            })
            record.state = 'active'
            return self._return_success_notification()

    def action_view_monthly_dues(self):
        self.ensure_one()
        monthly_dues = self.due_list_ids.filtered(lambda d: d.period_type == 'monthly')
        return {
            'name': _('Monthly Due Lists'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.amc.due',
            'view_mode': 'list,form',
            'domain': [('id', 'in', monthly_dues.ids)],
            'context': {'create': False},
        }

    def _return_success_notification(self):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Due List Created!'),
                'message': _('The AMC Due List has been generated successfully.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }