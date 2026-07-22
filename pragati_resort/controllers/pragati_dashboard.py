import json
from odoo import http
from odoo.http import request


class PragatiExecutiveDashboard(http.Controller):

    @http.route('/pragati/dashboard', type='http', auth='user', website=False)
    def pragati_executive_dashboard(self, **kw):
        # MULTI-COMPANY SECURITY FIX:
        allowed_company_ids = request.env.companies.ids
        company_domain = [('company_id', 'in', allowed_company_ids)]

        Property = request.env['pragati.property'].sudo()
        Customer = request.env['pragati.customer'].sudo()
        Sale = request.env['pragati.property.sale'].sudo()

        # -------------------------------------------------
        # OVERALL KPI METRICS
        # -------------------------------------------------
        total_properties = Property.search_count(company_domain)
        plot_count = Property.search_count(company_domain + [('property_type', '=', 'plot')])
        villa_count = Property.search_count(company_domain + [('property_type', '=', 'villa')])

        total_owners = Customer.search_count(company_domain + [('state', '=', 'submit')])

        active_plot_sales = Sale.search(company_domain + [('state', '=', 'active'), ('property_type', '=', 'plot')])
        active_villa_sales = Sale.search(company_domain + [('state', '=', 'active'), ('property_type', '=', 'villa')])

        arr_total = sum(active_plot_sales.mapped('plot_maintenance_amount'))
        mrr_total = sum(active_villa_sales.mapped('villa_maintenance_amount'))

        # --- CALCULATE INVOICED, PAID, AND DUE ---
        plot_invoices = active_plot_sales.mapped('annual_invoice_ids').filtered(
            lambda i: i.state == 'posted' and i.move_type == 'out_invoice')
        villa_invoices = active_villa_sales.mapped('monthly_invoice_ids').filtered(
            lambda i: i.state == 'posted' and i.move_type == 'out_invoice')

        plot_total_invoiced = float(sum(plot_invoices.mapped('amount_total') or [0.0]))
        plot_total_due = float(sum(plot_invoices.mapped('amount_residual') or [0.0]))
        plot_total_paid = plot_total_invoiced - plot_total_due

        villa_total_invoiced = float(sum(villa_invoices.mapped('amount_total') or [0.0]))
        villa_total_due = float(sum(villa_invoices.mapped('amount_residual') or [0.0]))
        villa_total_paid = villa_total_invoiced - villa_total_due

        # -------------------------------------------------
        # PLOT PORTFOLIO METRICS
        # -------------------------------------------------
        all_plots = Property.search(company_domain + [('property_type', '=', 'plot')])
        total_plot_area = float(sum(all_plots.mapped('plot_area_sqyd') or [0.0]))
        active_plot_count = len(active_plot_sales)
        plot_occupancy_rate = round((active_plot_count / plot_count * 100) if plot_count > 0 else 0.0, 1)

        # -------------------------------------------------
        # VILLA PORTFOLIO METRICS
        # -------------------------------------------------
        all_villas = Property.search(company_domain + [('property_type', '=', 'villa')])
        active_villa_count = len(active_villa_sales)
        villa_occupancy_rate = round((active_villa_count / villa_count * 100) if villa_count > 0 else 0.0, 1)
        projected_annual_villa_revenue = float(mrr_total * 12)

        # -------------------------------------------------
        # Lists for Tables
        # -------------------------------------------------
        recent_customers = Customer.search(company_domain, order='create_date desc', limit=6)
        recent_plots = Property.search(company_domain + [('property_type', '=', 'plot')], order='create_date desc',
                                       limit=4)
        recent_villas = Property.search(company_domain + [('property_type', '=', 'villa')], order='create_date desc',
                                        limit=4)

        currency = request.env.company.currency_id
        env = request.env

        # --- Fetch Secured Dashboard Action IDs ---
        chart_payload = {
            'actions': {
                'prop_all': env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False).id if env.ref(
                    'pragati_resort.action_pragati_property', raise_if_not_found=False) else 0,
                'prop_plot': env.ref('pragati_resort.action_dash_property_plot',
                                     raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_plot',
                                                                             raise_if_not_found=False) else 0,
                'prop_villa': env.ref('pragati_resort.action_dash_property_villa',
                                      raise_if_not_found=False).id if env.ref(
                    'pragati_resort.action_dash_property_villa', raise_if_not_found=False) else 0,
                'cust_registered': env.ref('pragati_resort.action_dash_customer_registered',
                                           raise_if_not_found=False).id if env.ref(
                    'pragati_resort.action_dash_customer_registered', raise_if_not_found=False) else 0,
                'sale_plot': env.ref('pragati_resort.action_dash_sale_plot', raise_if_not_found=False).id if env.ref(
                    'pragati_resort.action_dash_sale_plot', raise_if_not_found=False) else 0,
                'sale_villa': env.ref('pragati_resort.action_dash_sale_villa', raise_if_not_found=False).id if env.ref(
                    'pragati_resort.action_dash_sale_villa', raise_if_not_found=False) else 0,
            },
            'overview_doughnut': {
                'labels': ['Plots', 'Villas'],
                'data': [plot_count, villa_count],
            },
            'overview_bar': {
                'labels': ['Plot Collections (Paid)', 'Villa Collections (Paid)'],
                'data': [plot_total_paid, villa_total_paid],
            },
        }

        values = {
            # Overall
            'total_properties': total_properties,
            'total_owners': total_owners,
            'arr_total': arr_total,
            'mrr_total': mrr_total,

            'plot_total_invoiced': plot_total_invoiced,
            'plot_total_paid': plot_total_paid,
            'plot_total_due': plot_total_due,

            'villa_total_invoiced': villa_total_invoiced,
            'villa_total_paid': villa_total_paid,
            'villa_total_due': villa_total_due,

            'currency_symbol': currency.symbol or '',
            'recent_customers': recent_customers,

            # Plots
            'plot_count': plot_count,
            'total_plot_area': total_plot_area,
            'active_plot_count': active_plot_count,
            'plot_occupancy_rate': plot_occupancy_rate,
            'recent_plots': recent_plots,

            # Villas
            'villa_count': villa_count,
            'active_villa_count': active_villa_count,
            'villa_occupancy_rate': villa_occupancy_rate,
            'projected_annual_villa_revenue': projected_annual_villa_revenue,
            'recent_villas': recent_villas,

            'chart_payload_json': json.dumps(chart_payload),
        }
        return request.render('pragati_resort.pragati_dashboard_template', values)