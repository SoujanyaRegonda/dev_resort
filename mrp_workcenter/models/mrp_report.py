# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api
from odoo.tools import SQL


class MrpReport(models.Model):
    _name = 'mrp.report'
    _description = "Manufacturing Report"
    _rec_name = 'production_id'
    _auto = False
    _order = 'date_finished desc'

    id = fields.Integer("", readonly=True)
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    currency_id = fields.Many2one('res.currency', 'Currency', readonly=True, required=True)
    production_id = fields.Many2one('mrp.production', "Manufacturing Order", readonly=True)
    date_finished = fields.Datetime('End Date', readonly=True)
    product_id = fields.Many2one('product.product', "Product", readonly=True)
    total_cost = fields.Monetary(
        "Total Cost", readonly=True,
        help="Total cost of manufacturing order (component + operation costs)")
    component_cost = fields.Monetary(
        "Total Component Cost", readonly=True,
        help="Total cost of components for manufacturing order")
    operation_cost = fields.Monetary(
        "Total Operation Cost", readonly=True, groups="mrp.group_mrp_routings",
        help="Total cost of operations for manufacturing order")
    duration = fields.Float(
        "Total Duration of Operations", readonly=True, groups="mrp.group_mrp_routings",
        help="Total duration (minutes) of operations for manufacturing order")

    qty_produced = fields.Float(
        "Quantity Produced", readonly=True,
        help="Total quantity produced in product's UoM")

    # Odoo 18: use aggregator instead of group_operator
    unit_cost = fields.Monetary(
        "Cost / Unit", readonly=True, aggregator="avg",
        help="Cost per unit produced (in product UoM) of manufacturing order")
    unit_component_cost = fields.Monetary(
        "Component Cost / Unit", readonly=True, aggregator="avg",
        help="Component cost per unit produced (in product UoM) of manufacturing order")
    unit_operation_cost = fields.Monetary(
        "Total Operation Cost / Unit", readonly=True, aggregator="avg",
        groups="mrp.group_mrp_routings",
        help="Operation cost per unit produced (in product UoM) of manufacturing order")
    unit_duration = fields.Float(
        "Duration of Operations / Unit", readonly=True, aggregator="avg",
        groups="mrp.group_mrp_routings",
        help="Operation duration (minutes) per unit produced of manufacturing order")

    byproduct_cost = fields.Monetary(
        "By-Products Total Cost", readonly=True,
        groups="mrp.group_mrp_byproducts")

    # Helper fields to calculate the exact weighted averages in Odoo 18 without using array_agg
    num_unit_cost = fields.Float("Numerator Unit Cost", readonly=True)
    num_unit_component_cost = fields.Float("Numerator Component Cost", readonly=True)
    num_unit_operation_cost = fields.Float("Numerator Operation Cost", readonly=True)
    num_unit_duration = fields.Float("Numerator Duration", readonly=True)

    @property
    def _table_query(self):
        ''' Report needs to be dynamic to take into account multi-company selected + multi-currency rates '''
        # Odoo 18: Build query using SQL tool to handle the currency table SQL object properly
        return SQL("%s %s %s %s", SQL(self._select()), self._from(), SQL(self._where()), SQL(self._group_by()))

    def _select_total_cost(self):
        return "comp_cost.total + op_cost.total"

    def _select(self):
        select_str = f"""
            SELECT
                min(mo.id)             AS id,
                mo.id                  AS production_id,
                mo.company_id          AS company_id,
                rc.currency_id         AS currency_id,
                mo.date_finished       AS date_finished,
                mo.product_id          AS product_id,
                prod_qty.product_qty   AS qty_produced,
                comp_cost.total * currency_table.rate                                                                                   AS component_cost,
                op_cost.total * currency_table.rate                                                                                     AS operation_cost,
                ({self._select_total_cost()}) * currency_table.rate                                                                     AS total_cost,
                op_cost.total_duration                                                                                                  AS duration,
                comp_cost.total * (1 - cost_share.byproduct_cost_share) / prod_qty.product_qty * currency_table.rate                    AS unit_component_cost,
                op_cost.total * (1 - cost_share.byproduct_cost_share) / prod_qty.product_qty * currency_table.rate                      AS unit_operation_cost,
                ({self._select_total_cost()}) * (1 - cost_share.byproduct_cost_share) / prod_qty.product_qty * currency_table.rate      AS unit_cost,
                op_cost.total_duration / prod_qty.product_qty                                                                           AS unit_duration,
                ({self._select_total_cost()}) * cost_share.byproduct_cost_share * currency_table.rate                                   AS byproduct_cost,

                comp_cost.total * (1 - cost_share.byproduct_cost_share) * currency_table.rate                                           AS num_unit_component_cost,
                op_cost.total * (1 - cost_share.byproduct_cost_share) * currency_table.rate                                             AS num_unit_operation_cost,
                ({self._select_total_cost()}) * (1 - cost_share.byproduct_cost_share) * currency_table.rate                             AS num_unit_cost,
                op_cost.total_duration                                                                                                  AS num_unit_duration
        """

        return select_str

    def _op_cost_query(self):
        # To be override
        return """
            SELECT
                mo_id                                                                    AS mo_id,
                SUM(op_costs_hour / 60. * op_duration)                                   AS total,
                SUM(op_duration)                                                         AS total_duration
            FROM (
                SELECT
                    mo.id AS mo_id,
                    CASE
                        WHEN wo.costs_hour != 0.0 AND wo.costs_hour IS NOT NULL THEN wo.costs_hour
                        ELSE COALESCE(wc.costs_hour, 0.0) END                                       AS op_costs_hour,
                    COALESCE(SUM(wo.duration), 0.0)                                                 AS op_duration
                FROM mrp_production AS mo
                LEFT JOIN mrp_workorder wo ON wo.production_id = mo.id
                LEFT JOIN mrp_workcenter wc ON wc.id = wo.workcenter_id
                WHERE mo.state = 'done'
                GROUP BY
                    mo.id,
                    wc.costs_hour,
                    wo.id
                ) AS op_cost_vars
            GROUP BY mo_id
        """

    def _from(self):
        # Odoo 18: _get_query_currency_table returns an SQL object, requiring the use of SQL() wrapper
        currency_table = self.env['res.currency']._get_query_currency_table(
            {'multi_company': True, 'date': {'date_to': fields.Date.today()}})

        return SQL("""
            FROM mrp_production AS mo
            JOIN res_company AS rc ON rc.id = %(company_id)s
            LEFT JOIN (
                SELECT
                    mo.id                                                                    AS mo_id,
                    COALESCE(ABS(SUM(svl.value)), 0.0)                                       AS total
                FROM mrp_production AS mo
                LEFT JOIN stock_move AS sm on sm.raw_material_production_id = mo.id
                LEFT JOIN stock_valuation_layer AS svl ON svl.stock_move_id = sm.id
                WHERE mo.state = 'done'
                    AND (sm.state = 'done' or sm.state IS NULL)
                    AND (sm.scrapped != 't' or sm.scrapped IS NULL)
                GROUP BY
                    mo.id
            ) comp_cost ON comp_cost.mo_id = mo.id
            LEFT JOIN (%(op_cost_query)s) op_cost ON op_cost.mo_id = mo.id
            LEFT JOIN (
                SELECT
                    mo.id AS mo_id,
                    COALESCE(SUM(sm.cost_share), 0.0) / 100.0 AS byproduct_cost_share
                FROM stock_move AS sm
                LEFT JOIN mrp_production AS mo ON sm.production_id = mo.id
                WHERE
                    mo.state = 'done'
                    AND sm.state = 'done'
                    AND sm.product_qty != 0
                    AND sm.scrapped != 't'
                GROUP BY mo.id
            ) cost_share ON cost_share.mo_id = mo.id
            LEFT JOIN (
                SELECT
                    mo.id AS mo_id,
                    SUM(sm.product_qty) AS product_qty
                FROM stock_move AS sm
                RIGHT JOIN mrp_production AS mo ON sm.production_id = mo.id
                 WHERE
                    mo.state = 'done'
                    AND sm.state = 'done'
                    AND sm.product_qty != 0
                    AND mo.product_id = sm.product_id
                    AND (sm.scrapped != 't' or sm.scrapped IS NULL)
                GROUP BY mo.id
            ) prod_qty ON prod_qty.mo_id = mo.id
            LEFT JOIN %(currency_table)s ON currency_table.company_id = mo.company_id
        """,
                   currency_table=currency_table,
                   company_id=int(self.env.company.id),
                   op_cost_query=SQL(self._op_cost_query())
                   )

    def _where(self):
        where_str = """
            WHERE
                mo.state = 'done'
        """

        return where_str

    def _group_by(self):
        group_by_str = """
            GROUP BY
                mo.id,
                rc.currency_id,
                cost_share.byproduct_cost_share,
                comp_cost.total,
                op_cost.total,
                op_cost.total_duration,
                prod_qty.product_qty,
                currency_table.rate
        """

        return group_by_str

    @api.model
    def _read_group(self, domain, groupby=(), aggregates=(), having=(), order=None, limit=None):
        """
        Odoo 18 Migration: Replaces the deprecated read_group.
        Calculates the exact same weighted average logic by using hidden numerator sums
        divided by the quantity sum, bypassing the need for array_agg validation hacks.
        """
        num_map = {
            'unit_cost': 'num_unit_cost',
            'unit_component_cost': 'num_unit_component_cost',
            'unit_operation_cost': 'num_unit_operation_cost',
            'unit_duration': 'num_unit_duration',
        }

        new_aggregates = list(aggregates)
        inject_qty = False
        qty_idx = -1

        # Track which aggregates requested a weighted average calculation
        replace_indices = {}

        for i, agg in enumerate(aggregates):
            if ':' in agg:
                fname, func = agg.split(':', 1)
                if fname in num_map and func == 'avg':
                    replace_indices[i] = fname

        if not replace_indices:
            # If no special fields requested, proceed normally
            yield from super()._read_group(domain, aggregates, groupby, having, order, limit)
            return

        # Replace requested averages with the sum of their absolute numerators
        for orig_idx, fname in replace_indices.items():
            new_aggregates[orig_idx] = f"{num_map[fname]}:sum"

        # Ensure we are summing qty_produced to divide by
        qty_agg_name = 'qty_produced:sum'
        try:
            qty_idx = new_aggregates.index(qty_agg_name)
        except ValueError:
            qty_idx = len(new_aggregates)
            new_aggregates.append(qty_agg_name)
            inject_qty = True

        # Fetch the results and apply the math
        for row in super()._read_group(domain, tuple(new_aggregates), groupby, having, order, limit):
            row_list = list(row)
            qty = row_list[len(groupby) + qty_idx]

            for orig_idx, fname in replace_indices.items():
                val_idx = len(groupby) + orig_idx
                num_val = row_list[val_idx]

                # Weighted Average = SUM(Numerator) / SUM(Qty)
                row_list[val_idx] = (num_val / qty) if qty and num_val else 0.0

            # Clean up the injected qty if it wasn't originally requested by the view
            if inject_qty:
                row_list.pop(len(groupby) + qty_idx)

            yield tuple(row_list)
