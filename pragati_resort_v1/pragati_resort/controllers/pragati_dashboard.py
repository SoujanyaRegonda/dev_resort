# -*- coding: utf-8 -*-
import json

from odoo import http
from odoo.http import request


class PragatiExecutiveDashboard(http.Controller):
    """
    Single controller that aggregates data from:
      - pragati.property        (assets / units)
      - pragati.customer        (registered owners)
      - pragati.property.sale   (financial contracts / ARR / MRR)
      - pragati.venture         (top level projects)
    and renders the dark-mode CEO dashboard defined in
    pragati_dashboard_views.xml (template: pragati_resorts.pragati_dashboard_template)
    """

    @http.route('/pragati/dashboard', type='http', auth='user', website=False)
    def pragati_executive_dashboard(self, **kw):
        Property = request.env['pragati.property'].sudo()
        Customer = request.env['pragati.customer'].sudo()
        Sale = request.env['pragati.property.sale'].sudo()

        # -------------------------------------------------
        # KPI 1 : Total Assets vs Available Assets
        # -------------------------------------------------
        total_properties = Property.search_count([])
        available_properties = Property.search_count([('state', '=', 'available')])

        # -------------------------------------------------
        # KPI 2 : Total Registered Owners
        # -------------------------------------------------
        total_owners = Customer.search_count([('state', '=', 'registered')])

        # -------------------------------------------------
        # KPI 3 & 4 : ARR (Plots) / MRR (Villas) from ACTIVE contracts only
        # -------------------------------------------------
        active_plot_sales = Sale.search([
            ('state', '=', 'active'), ('property_type', '=', 'plot')
        ])
        active_villa_sales = Sale.search([
            ('state', '=', 'active'), ('property_type', '=', 'villa')
        ])
        arr_total = sum(active_plot_sales.mapped('plot_maintenance_amount'))
        mrr_total = sum(active_villa_sales.mapped('villa_maintenance_amount'))

        # -------------------------------------------------
        # Asset Distribution (Doughnut Chart)
        # -------------------------------------------------
        state_keys = ['available', 'sold', 'under_construction', 'completed']
        state_labels_map = dict(Property._fields['state'].selection)
        asset_distribution = [Property.search_count([('state', '=', s)]) for s in state_keys]

        # -------------------------------------------------
        # Revenue Forecast (Bar Chart) - full portfolio potential
        # -------------------------------------------------
        all_plots = Property.search([('property_type', '=', 'plot')])
        all_villas = Property.search([('property_type', '=', 'villa')])
        projected_annual_plot = sum(all_plots.mapped('plot_annual_maintenance'))
        projected_monthly_villa = sum(all_villas.mapped('villa_monthly_maintenance'))
        plot_count = len(all_plots)
        villa_count = len(all_villas)

        # -------------------------------------------------
        # Recent Registrations (last 5)
        # -------------------------------------------------
        recent_customers = Customer.search([], order='create_date desc', limit=5)

        # -------------------------------------------------
        # Construction Pipeline
        # -------------------------------------------------
        pipeline_properties = Property.search([('state', '=', 'under_construction')], limit=10)

        currency = request.env.company.currency_id
        env = request.env

        # --- NEW: Fetch Secured Dashboard Action IDs ---
        chart_payload = {
            'actions': {
                'prop_all': env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False).id if env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False) else 0,
                'prop_available': env.ref('pragati_resort.action_dash_property_available', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_available', raise_if_not_found=False) else 0,
                'prop_sold': env.ref('pragati_resort.action_dash_property_sold', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_sold', raise_if_not_found=False) else 0,
                'prop_construction': env.ref('pragati_resort.action_dash_property_construction', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_construction', raise_if_not_found=False) else 0,
                'prop_completed': env.ref('pragati_resort.action_dash_property_completed', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_completed', raise_if_not_found=False) else 0,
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
            'available_properties': available_properties,
            'plot_count': plot_count,
            'villa_count': villa_count,
            'total_owners': total_owners,
            'arr_total': arr_total,
            'mrr_total': mrr_total,
            'currency_symbol': currency.symbol or '',
            'recent_customers': recent_customers,
            'pipeline_properties': pipeline_properties,
            'chart_payload_json': json.dumps(chart_payload),
        }
        return request.render('pragati_resort.pragati_dashboard_template', values)

    
# # -*- coding: utf-8 -*-
# import json
#
# from odoo import http
# from odoo.http import request
#
#
# class PragatiExecutiveDashboard(http.Controller):
#     """
#     Single controller that aggregates data from:
#       - pragati.property        (assets / units)
#       - pragati.customer        (registered owners)
#       - pragati.property.sale   (financial contracts / ARR / MRR)
#       - pragati.venture         (top level projects)
#     and renders the dark-mode CEO dashboard defined in
#     pragati_dashboard_views.xml (template: pragati_resorts.pragati_dashboard_template)
#     """
#
#     @http.route('/pragati/dashboard', type='http', auth='user', website=False)
#     def pragati_executive_dashboard(self, **kw):
#         Property = request.env['pragati.property'].sudo()
#         Customer = request.env['pragati.customer'].sudo()
#         Sale = request.env['pragati.property.sale'].sudo()
#
#         # -------------------------------------------------
#         # KPI 1 : Total Assets vs Available Assets
#         # -------------------------------------------------
#         total_properties = Property.search_count([])
#         available_properties = Property.search_count([('state', '=', 'available')])
#
#         # -------------------------------------------------
#         # KPI 2 : Total Registered Owners
#         # -------------------------------------------------
#         total_owners = Customer.search_count([('state', '=', 'registered')])
#
#         # -------------------------------------------------
#         # KPI 3 & 4 : ARR (Plots) / MRR (Villas) from ACTIVE contracts only
#         # -------------------------------------------------
#         active_plot_sales = Sale.search([
#             ('state', '=', 'active'), ('property_type', '=', 'plot')
#         ])
#         active_villa_sales = Sale.search([
#             ('state', '=', 'active'), ('property_type', '=', 'villa')
#         ])
#         arr_total = sum(active_plot_sales.mapped('plot_maintenance_amount'))
#         mrr_total = sum(active_villa_sales.mapped('villa_maintenance_amount'))
#
#         # -------------------------------------------------
#         # Asset Distribution (Doughnut Chart)
#         # -------------------------------------------------
#         state_keys = ['available', 'sold', 'under_construction', 'completed']
#         state_labels_map = dict(Property._fields['state'].selection)
#         asset_distribution = [Property.search_count([('state', '=', s)]) for s in state_keys]
#
#         # -------------------------------------------------
#         # Revenue Forecast (Bar Chart) - full portfolio potential
#         # -------------------------------------------------
#         all_plots = Property.search([('property_type', '=', 'plot')])
#         all_villas = Property.search([('property_type', '=', 'villa')])
#         projected_annual_plot = sum(all_plots.mapped('plot_annual_maintenance'))
#         projected_monthly_villa = sum(all_villas.mapped('villa_monthly_maintenance'))
#
#         # -------------------------------------------------
#         # Recent Registrations (last 5)
#         # -------------------------------------------------
#         recent_customers = Customer.search([], order='create_date desc', limit=5)
#
#         # -------------------------------------------------
#         # Construction Pipeline
#         # -------------------------------------------------
#         pipeline_properties = Property.search([('state', '=', 'under_construction')], limit=10)
#
#         currency = request.env.company.currency_id
#         env = request.env
#
#         # --- NEW: Fetch Secured Dashboard Action IDs ---
#         chart_payload = {
#             'actions': {
#                 'prop_all': env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False).id if env.ref('pragati_resort.action_pragati_property', raise_if_not_found=False) else 0,
#                 'prop_available': env.ref('pragati_resort.action_dash_property_available', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_available', raise_if_not_found=False) else 0,
#                 'prop_sold': env.ref('pragati_resort.action_dash_property_sold', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_sold', raise_if_not_found=False) else 0,
#                 'prop_construction': env.ref('pragati_resort.action_dash_property_construction', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_construction', raise_if_not_found=False) else 0,
#                 'prop_completed': env.ref('pragati_resort.action_dash_property_completed', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_completed', raise_if_not_found=False) else 0,
#                 'prop_plot': env.ref('pragati_resort.action_dash_property_plot', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_plot', raise_if_not_found=False) else 0,
#                 'prop_villa': env.ref('pragati_resort.action_dash_property_villa', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_property_villa', raise_if_not_found=False) else 0,
#                 'cust_registered': env.ref('pragati_resort.action_dash_customer_registered', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_customer_registered', raise_if_not_found=False) else 0,
#                 'sale_plot': env.ref('pragati_resort.action_dash_sale_plot', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_sale_plot', raise_if_not_found=False) else 0,
#                 'sale_villa': env.ref('pragati_resort.action_dash_sale_villa', raise_if_not_found=False).id if env.ref('pragati_resort.action_dash_sale_villa', raise_if_not_found=False) else 0,
#             },
#             'doughnut': {
#                 'labels': [state_labels_map.get(s, s) for s in state_keys],
#                 'state_keys': state_keys,
#                 'data': asset_distribution,
#             },
#             'bar': {
#                 'labels': ['Annual Plot Maintenance (ARR Base)', 'Monthly Villa Maintenance (MRR Base)'],
#                 'data': [projected_annual_plot, projected_monthly_villa],
#             },
#         }
#
#         values = {
#             'total_properties': total_properties,
#             'available_properties': available_properties,
#             'total_owners': total_owners,
#             'arr_total': arr_total,
#             'mrr_total': mrr_total,
#             'currency_symbol': currency.symbol or '',
#             'recent_customers': recent_customers,
#             'pipeline_properties': pipeline_properties,
#             'chart_payload_json': json.dumps(chart_payload),
#         }
#         return request.render('pragati_resort.pragati_dashboard_template', values)