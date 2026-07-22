# -*- coding: utf-8 -*-
import json
from odoo import http
from odoo.http import request


class PragatiOperationsDashboard(http.Controller):

    @http.route('/pragati/ops_dashboard', type='http', auth='user', website=False)
    def pragati_ops_dashboard(self, **kw):
        # Base Security
        allowed_company_ids = request.env.companies.ids
        company_domain = [('company_id', 'in', allowed_company_ids)]

        # Load all the operational models you provided
        RoomRequest = request.env['pragati.room.request'].sudo()
        FruitDist = request.env['pragati.fruit.distribution'].sudo()
        PatrolLog = request.env['pragati.security.patrol.log'].sudo()
        VillaAssign = request.env['pragati.villa.assignment'].sudo()
        Family = request.env['pragati.family.member'].sudo()
        Pet = request.env['pragati.pet'].sudo()
        Vehicle = request.env['pragati.vehicle'].sudo()

        # -------------------------------------------------
        # KPI 1: Room Requests
        # -------------------------------------------------
        pending_rooms = RoomRequest.search_count(company_domain + [('state', '=', 'draft')])
        confirmed_rooms = RoomRequest.search_count(company_domain + [('state', '=', 'confirmed')])

        # -------------------------------------------------
        # KPI 2: Fruit Distribution
        # -------------------------------------------------
        pending_fruits = FruitDist.search_count(company_domain + [('state', 'in', ['draft', 'ready'])])
        distributed_fruits = FruitDist.search_count(company_domain + [('state', '=', 'distributed')])

        # -------------------------------------------------
        # KPI 3: Security & Access
        # -------------------------------------------------
        # Not using company_domain for logs as they might not have company_id in your model
        total_scans = PatrolLog.search_count([])
        failed_scans = PatrolLog.search_count([('status', '=', 'failed')])

        # -------------------------------------------------
        # KPI 4: Active Tenants & Registrations
        # -------------------------------------------------
        active_tenants = VillaAssign.search_count(company_domain + [('state', '=', 'active')])
        total_guests = Family.search_count(company_domain)
        total_pets = Pet.search_count(company_domain)
        total_vehicles = Vehicle.search_count(company_domain)

        # -------------------------------------------------
        # Lists for Data Tables
        # -------------------------------------------------
        recent_room_requests = RoomRequest.search(company_domain, order='create_date desc', limit=5)
        recent_security_logs = PatrolLog.search([], order='scan_time desc', limit=5)
        recent_fruit_tasks = FruitDist.search(company_domain + [('state', '!=', 'distributed')], order='distribution_date asc', limit=4)

        # --- Chart Data Payloads ---
        chart_payload = {
            'room_doughnut': {
                'labels': ['Pending', 'Confirmed', 'Rejected'],
                'data': [
                    pending_rooms,
                    confirmed_rooms,
                    RoomRequest.search_count(company_domain + [('state', '=', 'rejected')])
                ],
            },
            'fruit_bar': {
                'labels': ['Planned', 'Ready for Pickup', 'Distributed'],
                'data': [
                    FruitDist.search_count(company_domain + [('state', '=', 'draft')]),
                    FruitDist.search_count(company_domain + [('state', '=', 'ready')]),
                    distributed_fruits
                ],
            }
        }

        values = {
            'pending_rooms': pending_rooms,
            'confirmed_rooms': confirmed_rooms,
            'pending_fruits': pending_fruits,
            'distributed_fruits': distributed_fruits,
            'total_scans': total_scans,
            'failed_scans': failed_scans,
            'active_tenants': active_tenants,
            'portal_stats': f"{total_guests} Guests | {total_vehicles} Vehicles | {total_pets} Pets",

            'recent_room_requests': recent_room_requests,
            'recent_security_logs': recent_security_logs,
            'recent_fruit_tasks': recent_fruit_tasks,

            'chart_payload_json': json.dumps(chart_payload),
        }
        return request.render('pragati_resort.ops_dashboard_template', values)