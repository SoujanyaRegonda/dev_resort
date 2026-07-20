# -*- coding: utf-8 -*-
from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PragatiCustomerPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id

        # Update counters to point to our new unified page
        if 'family_count' in counters:
            values['family_count'] = request.env['pragati.family.member'].search_count(
                [('partner_id', '=', partner.id)])
        if 'pet_count' in counters:
            values['pet_count'] = request.env['pragati.pet'].search_count([('partner_id', '=', partner.id)])
        if 'vehicle_count' in counters:
            values['vehicle_count'] = request.env['pragati.vehicle'].search_count([('partner_id', '=', partner.id)])
        return values

    # ==========================
    # UNIFIED RESORT PROFILE
    # ==========================
    @http.route(['/my/family', '/my/pets', '/my/vehicles'], type='http', auth="user", website=True)
    def portal_legacy_redirects(self, **kw):
        """Redirect legacy separate links to the new unified dashboard."""
        return request.redirect('/my/resort')

    @http.route(['/my/resort'], type='http', auth="user", website=True)
    def portal_my_resort(self, **kw):
        partner = request.env.user.partner_id

        # 1. Fetch Property Details via AMC Contract
        contract = request.env['pragati.property.sale'].sudo().search([('partner_id', '=', partner.id)], limit=1)
        property_unit = contract.property_id if contract else None

        # 2. Generate Default Owner QR Token (Contains ID and Property)
        owner_qr_token = f"OWNER-{partner.id}-{property_unit.name if property_unit else 'GUEST'}"

        # 3. Fetch Sub-Records
        members = request.env['pragati.family.member'].search([('partner_id', '=', partner.id)])
        pets = request.env['pragati.pet'].search([('partner_id', '=', partner.id)])
        vehicles = request.env['pragati.vehicle'].search([('partner_id', '=', partner.id)])

        values = {
            'page_name': 'resort_profile',
            'partner': partner,
            'property': property_unit,
            'owner_qr_token': owner_qr_token,
            'members': members,
            'pets': pets,
            'vehicles': vehicles,
        }
        return request.render("pragati_resort.portal_my_resort", values)

    # ==========================
    # FAMILY / GUEST PASS ROUTES
    # ==========================
    @http.route(['/my/family/create', '/my/family/edit/<int:member_id>'], type='http', auth="user", website=True)
    def portal_my_family_form(self, member_id=None, **post):
        member = request.env['pragati.family.member'].browse(member_id) if member_id else None

        if member and member.partner_id.id != request.env.user.partner_id.id:
            return request.redirect('/my/resort')

        if request.httprequest.method == 'POST':
            vals = {
                'name': post.get('name'),
                'relation': post.get('relation'),
                'blood_group': post.get('blood_group'),
                'mobile': post.get('mobile'),
                'partner_id': request.env.user.partner_id.id,
            }
            if member:
                member.sudo().write(vals)
            else:
                request.env['pragati.family.member'].sudo().create(vals)
            return request.redirect('/my/resort')

        return request.render("pragati_resort.portal_my_family_form", {'page_name': 'resort_profile', 'member': member})

    @http.route(['/my/family/delete/<int:member_id>'], type='http', auth="user", website=True)
    def portal_my_family_delete(self, member_id, **kw):
        member = request.env['pragati.family.member'].search(
            [('id', '=', member_id), ('partner_id', '=', request.env.user.partner_id.id)])
        if member:
            member.sudo().unlink()
        return request.redirect('/my/resort')

    # ==========================
    # PET ROUTES
    # ==========================
    @http.route(['/my/pets/create', '/my/pets/edit/<int:pet_id>'], type='http', auth="user", website=True)
    def portal_my_pets_form(self, pet_id=None, **post):
        pet = request.env['pragati.pet'].browse(pet_id) if pet_id else None

        if pet and pet.partner_id.id != request.env.user.partner_id.id:
            return request.redirect('/my/resort')

        if request.httprequest.method == 'POST':
            vals = {
                'name': post.get('name'),
                'pet_type': post.get('pet_type'),
                'breed': post.get('breed'),
                'color': post.get('color'),
                'partner_id': request.env.user.partner_id.id,
            }
            if pet:
                pet.sudo().write(vals)
            else:
                request.env['pragati.pet'].sudo().create(vals)
            return request.redirect('/my/resort')

        return request.render("pragati_resort.portal_my_pets_form", {'page_name': 'resort_profile', 'pet': pet})

    @http.route(['/my/pets/delete/<int:pet_id>'], type='http', auth="user", website=True)
    def portal_my_pets_delete(self, pet_id, **kw):
        pet = request.env['pragati.pet'].search(
            [('id', '=', pet_id), ('partner_id', '=', request.env.user.partner_id.id)])
        if pet:
            pet.sudo().unlink()
        return request.redirect('/my/resort')

    # ==========================
    # VEHICLE ROUTES
    # ==========================
    @http.route(['/my/vehicles/create', '/my/vehicles/edit/<int:vehicle_id>'], type='http', auth="user", website=True)
    def portal_my_vehicles_form(self, vehicle_id=None, **post):
        vehicle = request.env['pragati.vehicle'].browse(vehicle_id) if vehicle_id else None

        if vehicle and vehicle.partner_id.id != request.env.user.partner_id.id:
            return request.redirect('/my/resort')

        if request.httprequest.method == 'POST':
            vals = {
                'plate_number': post.get('plate_number'),
                'vehicle_type': post.get('vehicle_type'),
                'make': post.get('make'),
                'model': post.get('model'),
                'color': post.get('color'),
                'partner_id': request.env.user.partner_id.id,
            }
            if vehicle:
                vehicle.sudo().write(vals)
            else:
                request.env['pragati.vehicle'].sudo().create(vals)
            return request.redirect('/my/resort')

        return request.render("pragati_resort.portal_my_vehicles_form",
                              {'page_name': 'resort_profile', 'vehicle': vehicle})

    @http.route(['/my/vehicles/delete/<int:vehicle_id>'], type='http', auth="user", website=True)
    def portal_my_vehicles_delete(self, vehicle_id, **kw):
        vehicle = request.env['pragati.vehicle'].search(
            [('id', '=', vehicle_id), ('partner_id', '=', request.env.user.partner_id.id)])
        if vehicle:
            vehicle.sudo().unlink()
        return request.redirect('/my/resort')

