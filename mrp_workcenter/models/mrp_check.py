from odoo import models, fields
import logging

_logger = logging.getLogger(__name__)


class MrpCheck(models.Model):
    _name = 'mrp.check'
    _description = 'MRP Check'

    name = fields.Char(string='Check Name', required=True)
    quality_state = fields.Selection(
        [
            ('none', 'None'),
            ('pass', 'Passed'),
            ('fail', 'Failed')
        ],
        string='Quality State',
        default='none'
    )

    # 1. Missing Lot/Serial field causing the current crash
    finished_lot_id = fields.Many2one('stock.lot', string='Finished Lot/Serial')

    # 2. Missing fields found in your XML 'sed' output
    test_type = fields.Selection([
        ('dimensional', 'Dimensional'),
        ('functional', 'Functional'),
        ('visual', 'Visual'),
        ('destructive', 'Destructive')
    ], string='Test Type')
    title = fields.Char(string='Title')
    result = fields.Char(string='Result')

    # 3. Missing User/Employee fields for the HR logic
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda self: self.env.user)
    employee_id = fields.Many2one('hr.employee', string='Employee')

    workorder_id = fields.Many2one('mrp.workorder', string='Work Order')
    description = fields.Text(string='Description')

_logger.info(">>>>>>>> mrp.check model loaded successfully <<<<<<<<")
