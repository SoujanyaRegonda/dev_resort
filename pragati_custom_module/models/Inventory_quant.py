from odoo import models, fields, api


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    move_location_id = fields.Many2one(
        'stock.location',
        string='From Location',
        compute='_compute_move_location_id',
        store=False
    )

    # MIGRATION FIX: Completely removed the custom override of `location_id`.
    # It was calling a non-existent compute method, causing the system to crash.
    # Odoo's core `stock.quant` already manages `location_id` securely.

    date_done = fields.Datetime(
        'Date of Transfer',
        copy=False,
        readonly=True,
        help="Date at which the transfer has been processed or cancelled.",
        compute='_compute_date_done',
        store=False  # Set to store=True if you need to store it in the database
    )

    @api.depends('location_id', 'product_id')
    def _compute_move_location_id(self):
        for quant in self:
            move_line = self.env['stock.move.line'].search(
                [
                    ('location_dest_id', '=', quant.location_id.id),
                    ('product_id', '=', quant.product_id.id)
                ],
                limit=1,
                order='id desc'
            )
            quant.move_location_id = move_line.location_id if move_line else False

    @api.depends('location_id', 'product_id')
    def _compute_date_done(self):
        for quant in self:
            move_line = self.env['stock.move.line'].search(
                [
                    ('location_dest_id', '=', quant.location_id.id),
                    ('product_id', '=', quant.product_id.id),
                    ('state', '=', 'done'),
                ],
                limit=1,
                order='date desc'
            )
            quant.date_done = move_line.date if move_line else False
