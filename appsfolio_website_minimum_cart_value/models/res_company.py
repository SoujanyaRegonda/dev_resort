##############################################################################
#                                                                            #
# Part of appsfolio. (Website: www.appsfolio.in).                            #
# See LICENSE file for full copyright and licensing details.                 #
#                                                                            #
##############################################################################

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    min_cart_value = fields.Float(
        string='Minimum Cart Value'
    )


class ProductPricelist(models.Model):
    """
    Extends the base Odoo product pricelist mapping to inject structural
    bypasses for specific administrative discount profiles.
    """
    _inherit = "product.pricelist"

    bypass_min_order_validation = fields.Boolean(
        string='Bypass Minimum Order Validation',
        help="When checked, any sales or ecommerce paths bound to this pricelist "
             "will completely skip global company-level minimum order quantity or value caps.",
        default=False
    )
