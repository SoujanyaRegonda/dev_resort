from odoo import models, fields
import logging

_logger = logging.getLogger(__name__)

class MrpCheck(models.Model):
    _inherit = 'mrp.check'

    test_type = fields.Selection(
        [
            ('dimensional', 'Dimensional'),
            ('functional', 'Functional'),
            ('visual', 'Visual'),
            ('destructive', 'Destructive')
        ],
        string='Test Type'
    )

_logger.info(">>>>>>>> mrp.check model extended successfully <<<<<<<<")