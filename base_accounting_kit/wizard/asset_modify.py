#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2022-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AssetModify(models.TransientModel):
    _name = 'asset.modify'
    _description = 'Modify Asset'

    name = fields.Text(string='Reason', required=True)
    method_number = fields.Integer(string='Number of Depreciations', required=True)
    method_period = fields.Integer(string='Period Length')
    method_end = fields.Date(string='Ending date')
    asset_method_time = fields.Char(compute='_get_asset_method_time', string='Asset Method Time', readonly=True)

    def _get_asset_method_time(self):
        # Optimized for Odoo 18 recordset handling
        active_id = self.env.context.get('active_id')
        if active_id:
            asset = self.env['account.asset.asset'].browse(active_id)
            self.asset_method_time = asset.method_time
        else:
            self.asset_method_time = False

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """
        Odoo 18: Replaces fields_view_get.
        Manages dynamic field visibility based on the Asset's configuration.
        """
        res = super().get_view(view_id=view_id, view_type=view_type, **options)

        asset_id = self.env.context.get('active_id')
        active_model = self.env.context.get('active_model')

        if view_type == 'form' and active_model == 'account.asset.asset' and asset_id:
            asset = self.env['account.asset.asset'].browse(asset_id)
            doc = etree.XML(res['arch'])

            # Odoo 18: Set 'invisible' directly. setup_modifiers is no longer needed.
            if asset.method_time == 'number':
                for node in doc.xpath("//field[@name='method_end']"):
                    node.set('invisible', '1')
            elif asset.method_time == 'end':
                for node in doc.xpath("//field[@name='method_number']"):
                    node.set('invisible', '1')

            res['arch'] = etree.tostring(doc, encoding='unicode')

        return res

    @api.model
    def default_get(self, fields):
        res = super(AssetModify, self).default_get(fields)
        asset_id = self.env.context.get('active_id')
        if not asset_id:
            return res

        asset = self.env['account.asset.asset'].browse(asset_id)
        if 'name' in fields:
            res.update({'name': asset.name})
        if 'method_number' in fields and asset.method_time == 'number':
            res.update({'method_number': asset.method_number})
        if 'method_period' in fields:
            res.update({'method_period': asset.method_period})
        if 'method_end' in fields and asset.method_time == 'end':
            res.update({'method_end': asset.method_end})

        res['asset_method_time'] = asset.method_time
        return res

    def modify(self):
        """ Modifies the duration of asset for calculating depreciation
        and maintains the history of old values in the chatter.
        """
        self.ensure_one()
        asset_id = self.env.context.get('active_id', False)
        if not asset_id:
            return {'type': 'ir.actions.act_window_close'}

        asset = self.env['account.asset.asset'].browse(asset_id)
        old_values = {
            'method_number': asset.method_number,
            'method_period': asset.method_period,
            'method_end': asset.method_end,
        }
        asset_vals = {
            'method_number': self.method_number,
            'method_period': self.method_period,
            'method_end': self.method_end,
        }

        asset.write(asset_vals)
        asset.compute_depreciation_board()

        # Chatter tracking logic remains functionally identical for Odoo 18
        tracked_fields = self.env['account.asset.asset'].fields_get(['method_number', 'method_period', 'method_end'])
        changes, tracking_value_ids = asset._mail_track(tracked_fields, old_values)
        if changes:
            asset.message_post(
                subject=_('Depreciation board modified'),
                body=self.name,
                tracking_value_ids=tracking_value_ids
            )

        return {'type': 'ir.actions.act_window_close'}
