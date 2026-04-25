from odoo import models
import json


class SpreadsheetDashboard(models.Model):
    _inherit = 'spreadsheet.dashboard'

    def get_readonly_dashboard(self):
        """
        Safely handle dashboards where spreadsheet_data failed to migrate
        and is evaluating to False instead of a valid JSON string.
        """
        self.ensure_one()

        # If the binary data is missing/NULL, return an empty dict to prevent the TypeError
        if not self.spreadsheet_data:
            return {}

        # Otherwise, proceed with the standard core Odoo logic
        return super().get_readonly_dashboard()