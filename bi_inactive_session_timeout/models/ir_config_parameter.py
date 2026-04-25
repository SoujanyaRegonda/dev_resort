# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

import json
import werkzeug
from lxml import etree
from odoo import api, fields, models, tools, SUPERUSER_ID, _
from odoo.exceptions import ValidationError
from odoo.http import request

class IrConfigParameter(models.Model):
    _inherit = "ir.config_parameter"

    def write(self, vals):
        res = super(IrConfigParameter, self).write(vals)
        # Odoo 18 Fix: Manual clear_cache on functions is deprecated.
        # We use the standard model-level cache invalidation instead.
        if 'session_timeout_time' in vals:
            self.clear_caches()
        return res


    @api.model
    @tools.ormcache("self.env.cr.dbname")
    def _session_timeout_delay(self):
        # We sudo here to ensure we can always read the system parameter
        # regardless of the current user's permissions.
        value = float(self.env["ir.config_parameter"].sudo().get_param('session_timeout_time', 5000))
        # Convert minutes to seconds for the session handler
        return value * 60
