from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PragatiVenture(models.Model):
    _name = 'pragati.venture'
    _description = 'Pragati Venture / Project'
    _inherit = ['mail.thread']

    name = fields.Char(string='Venture Name', required=True, tracking=True)
    code = fields.Char(string='Venture Code', required=True, help="Short code used for naming units, e.g., PGV",
                       tracking=True)
    location = fields.Char(string='Project Location')
    total_acres = fields.Float(string='Total Area (Acres)')
    dtcp_number = fields.Char(string='DTCP/RERA Approval Number')

    sector_ids = fields.One2many('pragati.sector', 'venture_id', string='Sectors')
    property_ids = fields.One2many('pragati.property', 'venture_id', string='Properties')

    _sql_constraints = [
        ('code_uniq', 'unique (code)', 'The venture code must be unique!')
    ]


class PragatiSector(models.Model):
    _name = 'pragati.sector'
    _description = 'Pragati Sector / Phase'

    name = fields.Char(string='Sector Name', required=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, ondelete='cascade')
    property_ids = fields.One2many('pragati.property', 'sector_id', string='Properties')
    total_plots_count = fields.Integer(string='Total Planned Plots', compute='_compute_property_counts', store=True)

    @api.depends('property_ids')
    def _compute_property_counts(self):
        for record in self:
            record.total_plots_count = len(record.property_ids)


class PragatiProperty(models.Model):
    _name = 'pragati.property'
    _description = 'Pragati Property Unit (Plot/Villa)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Property ID / No.', required=True, copy=False, tracking=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, tracking=True)
    sector_id = fields.Many2one('pragati.sector', string='Sector', domain="[('venture_id', '=', venture_id)]",
                                required=True, tracking=True)

    property_type = fields.Selection([
        ('plot', 'Plot'),
        ('villa', 'Villa')
    ], string='Property Type', default='plot', required=True, tracking=True)

    maintenance_type = fields.Selection([
        ('monthly', 'Monthly'),
        ('annually', 'Annually')
    ], string='Maintenance Cycle', compute='_compute_maintenance_type', store=True, tracking=True)

    state = fields.Selection([
        ('available', 'Available'),
        ('sold', 'Sold (Plot)'),
        ('under_construction', 'Under Construction'),
        ('completed', 'Completed Villa')
    ], string='Status', default='available', tracking=True)

    plot_area_sqyd = fields.Float(string='Plot Area (Sq. Yards)', tracking=True)
    facing = fields.Selection([
        ('east', 'East'), ('west', 'West'), ('north', 'North'), ('south', 'South'),
        ('ne', 'North-East'), ('nw', 'North-West'), ('se', 'South-East'), ('sw', 'South-West')
    ], string='Facing Direction')
    boundary_north = fields.Char(string='North Boundary')
    boundary_south = fields.Char(string='South Boundary')

    plot_annual_maintenance = fields.Monetary(string='Plot Annual Maintenance Rate', currency_field='currency_id',
                                              default=0.0)
    villa_monthly_maintenance = fields.Monetary(string='Villa Monthly Maintenance Rate', currency_field='currency_id',
                                                default=0.0)
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.depends('property_type')
    def _compute_maintenance_type(self):
        for record in self:
            if record.property_type == 'villa':
                record.maintenance_type = 'monthly'
            else:
                record.maintenance_type = 'annually'

    @api.onchange('venture_id')
    def _onchange_venture_id(self):
        if self.sector_id and self.sector_id.venture_id != self.venture_id:
            self.sector_id = False

    def action_mark_as_sold(self):
        for record in self:
            if record.state != 'available':
                raise ValidationError(_("Only available properties can be marked as sold."))
            record.write({'state': 'sold'})

    def action_start_construction(self):
        for record in self:
            if record.state != 'sold':
                raise ValidationError(_("Only sold plots can begin construction."))
            record.write({'state': 'under_construction'})

    def action_convert_to_villa(self):
        for record in self:
            if record.state != 'under_construction':
                raise ValidationError(_("Property must be under construction before marking as a completed villa."))
            # Changing the property_type here dynamically flips the maintenance cycle to monthly
            record.write({
                'property_type': 'villa',
                'state': 'completed'
            })