# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL


class SaleReport(models.Model):
    _inherit = 'sale.report'

    order_id = fields.Many2one('sale.order', 'Order', readonly=True)

    avg_days_to_confirm = fields.Float(
        'Average Days To Confirm',
        readonly=True,
        store=False,
        aggregator="avg",
        help="Average days to confirm a sales order after its creation."
    )

    invoice_status = fields.Selection([
        ('upselling', 'Upselling Opportunity'),
        ('invoiced', 'Fully Invoiced'),
        ('to invoice', 'To Invoice'),
        ('no', 'Nothing to Invoice')
    ], string="Invoice Status", readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res['order_id'] = "s.id"
        res['invoice_status'] = "s.invoice_status"
        return res

    def _group_by_sale(self):
        res = super()._group_by_sale()
        res += ", s.id, s.invoice_status"
        return res

    @api.model
    def read_group(self, domain, fields, groupby, offset=0, limit=None, orderby=False, lazy=True):
        """
        Maintains custom logic: Queries sale_order directly to avoid
        distorted averages caused by report joins.
        """
        # Identify the custom field in the request
        avg_field_name = 'avg_days_to_confirm'
        avg_field_spec = next((f for f in fields if avg_field_name in f), None)

        if avg_field_spec:
            if ':' in avg_field_spec and 'avg' not in avg_field_spec:
                raise UserError(_("The field 'avg_days_to_confirm' only supports the 'average' aggregator."))
            fields = [f for f in fields if f != avg_field_spec]

        res = super().read_group(domain, fields, groupby, offset=offset, limit=limit, orderby=orderby, lazy=lazy)

        if avg_field_spec:
            if not res:
                res = [{}]

            report_query = self._where_calc(domain)
            sub_query_sql = report_query.select(SQL.identifier(self._table, 'order_id'))

            query = SQL("""
                SELECT AVG(EXTRACT(EPOCH FROM (s.date_order - s.create_date)) / 86400.0)
                FROM sale_order s
                WHERE s.id IN %s
            """, sub_query_sql)

            self.env.cr.execute(query)
            avg_val = self.env.cr.fetchone()[0] or 0.0

            for row in res:
                row[avg_field_name] = avg_val
                if '__count' not in row:
                    row['__count'] = 1

        return res
