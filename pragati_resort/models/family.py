from odoo import models, fields, api
import uuid


class PragatiFamilyMember(models.Model):
    _name = 'pragati.family.member'
    _description = 'Family Member & QR Code'
    _inherit = ['mail.thread']

    name = fields.Char(string='Full Name', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', string='Linked Owner/Tenant', required=True,
                                 default=lambda self: self.env.user.partner_id.id, index=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    relation = fields.Selection([
        ('self', 'Self'),
        ('spouse', 'Spouse'),
        ('child', 'Child'),
        ('parent', 'Parent'),
        ('other', 'Other Representative')
    ], string='Relationship', required=True, default='self', tracking=True)

    dob = fields.Date(string='Date of Birth')
    blood_group = fields.Char(string='Blood Group')
    mobile = fields.Char(string='Mobile Number')

    # Unique Token for QR Code Generation
    qr_token = fields.Char(string='QR Token', required=True, copy=False, readonly=True,
                           default=lambda self: str(uuid.uuid4()))


class PragatiPet(models.Model):
    _name = 'pragati.pet'
    _description = 'Registered Pet'
    _inherit = ['mail.thread']

    name = fields.Char(string='Pet Name', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', string='Linked Owner/Tenant', required=True,
                                 default=lambda self: self.env.user.partner_id.id, index=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    pet_type = fields.Selection([
        ('dog', 'Dog'),
        ('cat', 'Cat'),
        ('bird', 'Bird'),
        ('other', 'Other')
    ], string='Pet Type', required=True)

    breed = fields.Char(string='Breed')
    color = fields.Char(string='Color / Markings')


class PragatiVehicle(models.Model):
    _name = 'pragati.vehicle'
    _description = 'Registered Vehicle'
    _inherit = ['mail.thread']

    plate_number = fields.Char(string='Registration Number', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', string='Linked Owner/Tenant', required=True,
                                 default=lambda self: self.env.user.partner_id.id, index=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    vehicle_type = fields.Selection([
        ('car', 'Car / 4-Wheeler'),
        ('bike', 'Bike / 2-Wheeler'),
        ('other', 'Other')
    ], string='Vehicle Type', required=True)

    make = fields.Char(string='Make / Brand', placeholder="e.g. Toyota, Honda")
    model = fields.Char(string='Model', placeholder="e.g. Fortuner, Activa")
    color = fields.Char(string='Color')