from odoo import models, fields, api

class PragatiVenture(models.Model):
    _name = 'pragati.venture'
    _description = 'Pragati Venture / Project'
    _inherit = ['mail.thread']

    name = fields.Char(string='Venture Name', required=True, tracking=True)
    code = fields.Char(string='Venture Code', required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    location = fields.Char(string='Project Location')

    total_area_sqyd = fields.Float(
        string='Total Area (Sq. Yards)',
        compute='_compute_total_area_sqyd',
        store=True,
        readonly=True,
        tracking=True,
        help="Automatically calculated sum of plot areas from all properties belonging to this venture."
    )

    dtcp_number = fields.Char(string='DTCP/RERA Approval Number')

    sector_ids = fields.One2many('pragati.sector', 'venture_id', string='Sectors')
    property_ids = fields.One2many('pragati.property', 'venture_id', string='Properties')

    @api.depends('property_ids.plot_area_sqyd')
    def _compute_total_area_sqyd(self):
        for venture in self:
            venture.total_area_sqyd = sum(venture.property_ids.mapped('plot_area_sqyd'))


class PragatiSector(models.Model):
    _name = 'pragati.sector'
    _description = 'Pragati Sector / Phase'

    name = fields.Char(string='Sector Name', required=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, ondelete='cascade')

    property_ids = fields.One2many('pragati.property', 'sector_id', string='Properties')


class PragatiProperty(models.Model):
    _name = 'pragati.property'
    _description = 'Pragati Property Unit (Plot/Villa)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Property ID / No.', required=True, copy=False, tracking=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, tracking=True)
    sector_id = fields.Many2one('pragati.sector', string='Sector', domain="[('venture_id', '=', venture_id)]",
                                required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    property_type = fields.Selection([
        ('plot', 'Plot'),
        ('villa', 'Villa')
    ], string='Property Type', default='plot', required=True, tracking=True)

    boundary_east = fields.Char(string='East Boundary', tracking=True)
    dimension_east = fields.Float(string='East Dimension', tracking=True)

    boundary_west = fields.Char(string='West Boundary', tracking=True)
    dimension_west = fields.Float(string='West Dimension', tracking=True)

    boundary_north = fields.Char(string='North Boundary', tracking=True)
    dimension_north = fields.Float(string='North Dimension', tracking=True)

    boundary_south = fields.Char(string='South Boundary', tracking=True)
    dimension_south = fields.Float(string='South Dimension', tracking=True)

    facing = fields.Selection([
        ('east', 'East'),
        ('west', 'West'),
        ('north', 'North'),
        ('south', 'South'),
        ('ne', 'North-East'),
        ('nw', 'North-West'),
        ('se', 'South-East'),
        ('sw', 'South-West'),
    ], string='Facing', tracking=True)

    plot_area_sqyd = fields.Float(string='Plot Area (Sq. Yards)', tracking=True)
    rate_per_sqyd = fields.Monetary(string='Rate per Sq. Yard', currency_field='currency_id', default=20.0,
                                    tracking=True)

    plot_annual_maintenance = fields.Monetary(
        string='Plot Annual Maintenance',
        compute='_compute_plot_amc',
        store=True,
        currency_field='currency_id'
    )

    villa_monthly_maintenance = fields.Monetary(string='Villa Monthly Maintenance', currency_field='currency_id',
                                                default=0.0)

    # NATIVE ODOO TAX LINK
    tax_id = fields.Many2one('account.tax', string='Applicable Taxes (GST)', domain=[('type_tax_use', '=', 'sale')])

    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.depends('plot_area_sqyd', 'rate_per_sqyd')
    def _compute_plot_amc(self):
        for record in self:
            record.plot_annual_maintenance = record.plot_area_sqyd * record.rate_per_sqyd

    @api.onchange('venture_id')
    def _onchange_venture_id(self):
        if self.venture_id and self.sector_id.venture_id != self.venture_id:
            self.sector_id = False


# from odoo import models, fields, api
#
#
# class PragatiVenture(models.Model):
#     _name = 'pragati.venture'
#     _description = 'Pragati Venture / Project'
#     _inherit = ['mail.thread']
#
#     name = fields.Char(string='Venture Name', required=True, tracking=True)
#     code = fields.Char(string='Venture Code', required=True, tracking=True)
#     company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)
#
#     location = fields.Char(string='Project Location')
#
#     # NEW AUTOMATED FIELD: Total Area (Sq. Yards)
#     total_area_sqyd = fields.Float(
#         string='Total Area (Sq. Yards)',
#         compute='_compute_total_area_sqyd',
#         store=True,
#         readonly=True,
#         tracking=True,
#         help="Automatically calculated sum of plot areas from all properties belonging to this venture."
#     )
#
#     dtcp_number = fields.Char(string='DTCP/RERA Approval Number')
#
#     sector_ids = fields.One2many('pragati.sector', 'venture_id', string='Sectors')
#     property_ids = fields.One2many('pragati.property', 'venture_id', string='Properties')
#
#     @api.depends('property_ids.plot_area_sqyd')
#     def _compute_total_area_sqyd(self):
#         """
#         Calculates the total area of the venture in Square Yards.
#         This efficiently recalculates whenever a property is added, modified,
#         moved between ventures, or deleted due to the dependency trigger.
#         """
#         for venture in self:
#             venture.total_area_sqyd = sum(venture.property_ids.mapped('plot_area_sqyd'))
#
#
# class PragatiSector(models.Model):
#     _name = 'pragati.sector'
#     _description = 'Pragati Sector / Phase'
#
#     name = fields.Char(string='Sector Name', required=True)
#     venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, ondelete='cascade')
#
#     property_ids = fields.One2many('pragati.property', 'sector_id', string='Properties')
#
#
# class PragatiProperty(models.Model):
#     _name = 'pragati.property'
#     _description = 'Pragati Property Unit (Plot/Villa)'
#     _inherit = ['mail.thread']
#     _order = 'name'
#
#     name = fields.Char(string='Property ID / No.', required=True, copy=False, tracking=True)
#     venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, tracking=True)
#     sector_id = fields.Many2one('pragati.sector', string='Sector', domain="[('venture_id', '=', venture_id)]",
#                                 required=True, tracking=True)
#     company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)
#
#     property_type = fields.Selection([
#         ('plot', 'Plot'),
#         ('villa', 'Villa')
#     ], string='Property Type', default='plot', required=True, tracking=True)
#
#     # --- NEW: Boundaries & Dimensions ---
#     boundary_east = fields.Char(string='East Boundary', tracking=True)
#     dimension_east = fields.Float(string='East Dimension', tracking=True)
#
#     boundary_west = fields.Char(string='West Boundary', tracking=True)
#     dimension_west = fields.Float(string='West Dimension', tracking=True)
#
#     boundary_north = fields.Char(string='North Boundary', tracking=True)
#     dimension_north = fields.Float(string='North Dimension', tracking=True)
#
#     boundary_south = fields.Char(string='South Boundary', tracking=True)
#     dimension_south = fields.Float(string='South Dimension', tracking=True)
#
#     facing = fields.Selection([
#         ('east', 'East'),
#         ('west', 'West'),
#         ('north', 'North'),
#         ('south', 'South'),
#         ('ne', 'North-East'),
#         ('nw', 'North-West'),
#         ('se', 'South-East'),
#         ('sw', 'South-West'),
#     ], string='Facing', tracking=True)
#     # ------------------------------------
#
#     plot_area_sqyd = fields.Float(string='Plot Area (Sq. Yards)', tracking=True)
#     rate_per_sqyd = fields.Monetary(string='Rate per Sq. Yard', currency_field='currency_id', default=20.0,
#                                     tracking=True)
#
#     plot_annual_maintenance = fields.Monetary(
#         string='Plot Annual Maintenance',
#         compute='_compute_plot_amc',
#         store=True,
#         currency_field='currency_id'
#     )
#
#     villa_monthly_maintenance = fields.Monetary(string='Villa Monthly Maintenance', currency_field='currency_id',
#                                                 default=0.0)
#
#     currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
#
#     @api.depends('plot_area_sqyd', 'rate_per_sqyd')
#     def _compute_plot_amc(self):
#         """Automatically calculates Area * Rate"""
#         for record in self:
#             record.plot_annual_maintenance = record.plot_area_sqyd * record.rate_per_sqyd
#
#     @api.onchange('venture_id')
#     def _onchange_venture_id(self):
#         """Reset sector when venture changes to maintain domain integrity"""
#         if self.venture_id and self.sector_id.venture_id != self.venture_id:
#             self.sector_id = False