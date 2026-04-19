# -*- coding: utf-8 -*-
# Part of BrowseInfo. See LICENSE file for full copyright and licensing details.

import json
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero

_logger = logging.getLogger(__name__)


class PosConfig(models.Model):
    _inherit = "pos.config"

    def _get_default_location(self):
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)],
            limit=1,
        )
        return warehouse.lot_stock_id

    pos_display_stock = fields.Boolean(string="Display Stock in POS")
    pos_stock_type = fields.Selection(
        [("onhand", "Qty on Hand"), ("available", "Qty Available")],
        default="onhand",
        string="Stock Type",
        help="Choose which stock quantity should be displayed in POS.",
    )
    pos_allow_order = fields.Boolean(
        string="Allow POS Order When Product is Out of Stock"
    )
    pos_deny_order = fields.Float(
        string="Deny POS Order When Product Qty goes down to",
        default=0.0,
    )
    stock_position = fields.Selection(
        [
            ("top_right", "Top Right"),
            ("top_left", "Top Left"),
            ("bottom_right", "Bottom Right"),
        ],
        default="top_left",
        string="Stock Position",
    )
    show_stock_location = fields.Selection(
        [
            ("all", "All Warehouse"),
            ("specific", "Current Session Warehouse"),
        ],
        string="Show Stock Of",
        default="all",
    )
    stock_location_id = fields.Many2one(
        "stock.location",
        string="Stock Location",
        domain=[("usage", "=", "internal")],
        required=True,
        default=_get_default_location,
    )
    color_background = fields.Char(string="Color")
    font_background = fields.Char(string="Font Color")
    low_stock = fields.Float(string="Product Low Stock", default=0.0)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pos_display_stock = fields.Boolean(
        related="pos_config_id.pos_display_stock",
        readonly=False,
    )
    pos_stock_type = fields.Selection(
        related="pos_config_id.pos_stock_type",
        readonly=False,
        string="Stock Type",
        help="Choose which stock quantity should be displayed in POS.",
    )
    pos_allow_order = fields.Boolean(
        related="pos_config_id.pos_allow_order",
        readonly=False,
        string="Allow POS Order When Product is Out of Stock",
    )
    pos_deny_order = fields.Float(
        related="pos_config_id.pos_deny_order",
        readonly=False,
        string="Deny POS Order When Product Qty goes down to",
    )
    show_stock_location = fields.Selection(
        related="pos_config_id.show_stock_location",
        readonly=False,
        string="Show Stock Of",
    )
    stock_location_id = fields.Many2one(
        "stock.location",
        string="Stock Location",
        domain=[("usage", "=", "internal")],
        required=True,
        related="pos_config_id.stock_location_id",
        readonly=False,
    )
    stock_position = fields.Selection(
        related="pos_config_id.stock_position",
        readonly=False,
        string="Stock Position",
        required=True,
    )
    color_background = fields.Char(
        related="pos_config_id.color_background",
        readonly=False,
        string="Background Color",
    )
    font_background = fields.Char(
        related="pos_config_id.font_background",
        readonly=False,
        string="Font Color",
    )
    low_stock = fields.Float(
        related="pos_config_id.low_stock",
        readonly=False,
        string="Product Low Stock",
    )


class PosOrder(models.Model):
    _inherit = "pos.order"

    location_id = fields.Many2one(
        comodel_name="stock.location",
        related="config_id.stock_location_id",
        string="Location",
        store=True,
        readonly=True,
    )


class StockMove(models.Model):
    _inherit = "stock.move"

    @api.model
    def sync_product(self, prd_id):
        notifications = []
        session_obj = self.env["pos.session"].sudo()
        prod_fields = session_obj._loader_params_product_product()["search_params"]["fields"]
        product_obj = self.env["product.product"].sudo()

        product_data = product_obj.with_context(display_default_code=False).search_read(
            [("id", "=", prd_id)],
            prod_fields,
        )
        product = product_obj.browse(prd_id)

        if not product.exists():
            _logger.error("Product ID %s not found in product.product", prd_id)
            raise ValueError(f"Product ID {prd_id} not found in product.product")

        quantities = product._compute_quantities_dict(
            self._context.get("lot_id"),
            self._context.get("owner_id"),
            self._context.get("package_id"),
            self._context.get("from_date"),
            self._context.get("to_date"),
        )

        if product.id not in quantities:
            _logger.error(
                "Product ID %s not found in quantities dictionary: %s",
                product.id,
                quantities,
            )
            raise KeyError(f"Product ID {product.id} not found in quantities dictionary")

        if product_data:
            product_data[0]["qty_available"] = quantities[product.id]["qty_available"]

            categories = session_obj._get_pos_ui_product_category(
                session_obj._loader_params_product_category()
            )
            product_category_by_id = {category["id"]: category for category in categories}

            categ_id = product_data[0].get("categ_id")
            if categ_id and categ_id[0] not in product_category_by_id:
                _logger.error(
                    "Category ID %s not found in POS product categories",
                    categ_id[0],
                )
                raise KeyError(f"Category ID {categ_id[0]} not found in product categories")

            if categ_id:
                product_data[0]["categ"] = product_category_by_id[categ_id[0]]

            vals = {
                "id": [product_data[0].get("id")],
                "product": product_data,
                "access": "pos.sync.product",
            }
            notifications.append([self.env.user.partner_id, "product.product/sync_data", vals])

        if notifications:
            self.env["bus.bus"]._sendmany(notifications)

        return True

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.product_id:
                rec.sync_product(rec.product_id.id)
        return records

    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if rec.product_id:
                rec.sync_product(rec.product_id.id)
        return res


class ProductProduct(models.Model):
    _inherit = "product.product"

    quant_text = fields.Text(
        string="Quant Qty",
        compute="_compute_avail_locations",
        store=True,
    )

    def get_low_stock_products(self, low_stock):
        products = self.search([("detailed_type", "=", "product")])
        product_list = []
        for product in products:
            if product.qty_available <= low_stock:
                product_list.append(product.id)
        return product_list

    @api.depends(
        "stock_quant_ids",
        "stock_quant_ids.product_id",
        "stock_quant_ids.location_id",
        "stock_quant_ids.quantity",
    )
    def _compute_avail_locations(self):
        for rec in self:
            final_data = {}
            rec.quant_text = json.dumps(final_data)
            if rec.detailed_type == "product":
                quants = self.env["stock.quant"].sudo().search(
                    [
                        ("product_id", "in", rec.ids),
                        ("location_id.usage", "=", "internal"),
                    ]
                )
                for quant in quants:
                    loc_id = quant.location_id.id
                    if loc_id in final_data:
                        final_data[loc_id][0] += quant.quantity
                    else:
                        final_data[loc_id] = [quant.quantity, 0, 0]
                rec.quant_text = json.dumps(final_data)
        return True


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.model
    def _create_picking_from_pos_order_lines(self, location_dest_id, lines, picking_type, partner=False):
        pickings = self.env["stock.picking"]

        stockable_lines = lines.filtered(
            lambda l: l.product_id.type in ["product", "consu"]
            and not float_is_zero(l.qty, precision_rounding=l.product_id.uom_id.rounding)
        )
        if not stockable_lines:
            return pickings

        positive_lines = stockable_lines.filtered(lambda l: l.qty > 0)
        negative_lines = stockable_lines - positive_lines

        if positive_lines:
            pos_order = positive_lines[0].order_id
            location_id = pos_order.location_id.id
            vals = self._prepare_picking_vals(partner, picking_type, location_id, location_dest_id)
            positive_picking = self.env["stock.picking"].create(vals)
            positive_picking._create_move_from_pos_order_lines(positive_lines)
            try:
                with self.env.cr.savepoint():
                    positive_picking._action_done()
            except (UserError, ValidationError):
                pass
            pickings |= positive_picking

        if negative_lines:
            if picking_type.return_picking_type_id:
                return_picking_type = picking_type.return_picking_type_id
                return_location_id = return_picking_type.default_location_dest_id.id
            else:
                return_picking_type = picking_type
                return_location_id = picking_type.default_location_src_id.id

            vals = self._prepare_picking_vals(
                partner,
                return_picking_type,
                location_dest_id,
                return_location_id,
            )
            negative_picking = self.env["stock.picking"].create(vals)
            negative_picking._create_move_from_pos_order_lines(negative_lines)
            try:
                with self.env.cr.savepoint():
                    negative_picking._action_done()
            except (UserError, ValidationError):
                pass
            pickings |= negative_picking

        return pickings