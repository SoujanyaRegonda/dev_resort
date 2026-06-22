from odoo import models, api


class PosSession(models.Model):
    _inherit = 'pos.session'

    @api.model
    def get_fefo_lot_for_pos(self, product_id, config_id, exclude_lots=None, needed_qty=1):
        if exclude_lots is None:
            exclude_lots = []

        config = self.env['pos.config'].browse(config_id)
        location_id = config.picking_type_id.default_location_src_id.id

        if not location_id:
            return []

        # 1. Base query for available stock
        domain = [
            ('product_id', '=', product_id),
            ('location_id', 'child_of', location_id),
            ('quantity', '>', 0),
            ('lot_id', '!=', False)
        ]

        # 2. Exclude lots that are already sitting in the POS cart
        if exclude_lots:
            domain.append(('lot_id.name', 'not in', exclude_lots))

        quants = self.env['stock.quant'].search(domain)

        if not quants:
            return []

        # 3. Sort by FEFO (Expiration / Removal)
        valid_quants = quants.filtered(lambda q: q.lot_id.expiration_date or q.lot_id.removal_date)
        sorted_quants = sorted(valid_quants, key=lambda q: q.lot_id.expiration_date or q.lot_id.removal_date)

        # 4. Fallback for lots without expiry dates (FIFO)
        no_expiry_quants = quants - valid_quants
        sorted_quants.extend(sorted(no_expiry_quants, key=lambda q: q.lot_id.create_date))

        # 5. Gather exactly as many unique serials/lots as the POS requested
        assigned_lots = []
        for quant in sorted_quants:
            if quant.lot_id.name not in assigned_lots:
                assigned_lots.append(quant.lot_id.name)
            if len(assigned_lots) >= needed_qty:
                break

        return assigned_lots