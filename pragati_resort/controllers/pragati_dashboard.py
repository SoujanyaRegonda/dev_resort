# -*- coding: utf-8 -*-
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
        # KPI 1 : Total Assets (Now based on Plot vs Villa)
        # -------------------------------------------------
        total_properties = Property.search_count(company_domain)
        plot_count = Property.search_count(company_domain + [('property_type', '=', 'plot')])
        villa_count = Property.search_count(company_domain + [('property_type', '=', 'villa')])

        # -------------------------------------------------
        # KPI 2 : Total Registered Owners (Updated to 'submit' state)
        # -------------------------------------------------
        total_owners = Customer.search_count(company_domain + [('state', '=', 'submit')])

        # -------------------------------------------------
        # KPI 3 & 4 : ARR (Plots) / MRR (Villas) from ACTIVE contracts only
        # -------------------------------------------------
        active_plot_sales = Sale.search(company_domain + [
            ('state', '=', 'active'), ('property_type', '=', 'plot')
        ])
        active_villa_sales = Sale.search(company_domain + [
            ('state', '=', 'active'), ('property_type', '=', 'villa')
        ])
        arr_total = sum(active_plot_sales.mapped('plot_maintenance_amount'))
        mrr_total = sum(active_villa_sales.mapped('villa_maintenance_amount'))

        # -------------------------------------------------
        # Asset Distribution (Doughnut Chart: Plots vs Villas)
        # -------------------------------------------------
        state_keys = ['plot', 'villa']
        state_labels_map = {'plot': 'Plots', 'villa': 'Villas'}
        asset_distribution = [plot_count, villa_count]

        # -------------------------------------------------
        # Revenue Forecast (Bar Chart)
        # -------------------------------------------------
        all_plots = Property.search(company_domain + [('property_type', '=', 'plot')])
        all_villas = Property.search(company_domain + [('property_type', '=', 'villa')])
        projected_annual_plot = sum(all_plots.mapped('plot_annual_maintenance'))
        projected_monthly_villa = sum(all_villas.mapped('villa_monthly_maintenance'))

        # -------------------------------------------------
        # Recent Registrations
        # -------------------------------------------------
        recent_customers = Customer.search(company_domain, order='create_date desc', limit=5)

        # -------------------------------------------------
        # Recently Added Units (Replaced Construction Pipeline)
        # -------------------------------------------------
        recent_properties = Property.search(company_domain, order='create_date desc', limit=5)

        currency = request.env.company.currency_id
        env = request.env

        # --- Fetch Secured Dashboard Action IDs ---
        chart_payload = {
            'actions': {
                'prop_all': env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False).id if env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False) else 0,
                'prop_plot': env.ref('pragati_resort.action_dash_property_plot', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_plot', raise_if_not_found=False) else 0,
                'prop_villa': env.ref('pragati_resort.action_dash_property_villa', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_villa', raise_if_not_found=False) else 0,
                'cust_registered': env.ref('pragati_resort.action_dash_customer_registered', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_customer_registered', raise_if_not_found=False) else 0,
                'sale_plot': env.ref('pragati_resort.action_dash_sale_plot', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_sale_plot', raise_if_not_found=False) else 0,
                'sale_villa': env.ref('pragati_resort.action_dash_sale_villa', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_sale_villa', raise_if_not_found=False) else 0,
            },
            'doughnut': {
                'labels': [state_labels_map.get(s, s) for s in state_keys],
                'state_keys': state_keys,
                'data': asset_distribution,
            },
            'bar': {
                'labels': ['Annual Plot Maintenance (ARR Base)', 'Monthly Villa Maintenance (MRR Base)'],
                'data': [projected_annual_plot, projected_monthly_villa],
            },
        }

        values = {
            'total_properties': total_properties,
            'plot_count': plot_count,
            'villa_count': villa_count,
            'total_owners': total_owners,
            'arr_total': arr_total,
            'mrr_total': mrr_total,
            'currency_symbol': currency.symbol or '',
            'recent_customers': recent_customers,
            'recent_properties': recent_properties,
            'chart_payload_json': json.dumps(chart_payload),
        }
        return request.render('pragati_resort.pragati_dashboard_template', values)