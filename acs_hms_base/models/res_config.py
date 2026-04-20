# Part of AlmightyCS See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, SUPERUSER_ID, _
from odoo.service import common
import requests
import json
import logging

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = "res.company"

    birthday_mail_template_id = fields.Many2one('mail.template', 'Birthday Wishes Template',
                                                help="This will set the default mail template for birthday wishes.")
    unique_gov_code = fields.Boolean('Unique Government Identity for Patient',
                                     help='Set this True if the Government Identity in patients should be unique.')

    def acs_create_sequence(self, name, code, prefix, padding=3):
        self.env['ir.sequence'].sudo().create({
            'name': self.name + " : " + name,
            'code': code,
            'padding': padding,
            'number_next': 1,
            'number_increment': 1,
            'prefix': prefix,
            'company_id': self.id,
            'acs_auto_create': False,
        })

    def acs_auto_create_sequences(self):
        sequences = self.env['ir.sequence'].search([('acs_auto_create', '=', True)])
        for sequence in sequences:
            self.acs_create_sequence(name=sequence.name, code=sequence.code, prefix=sequence.prefix,
                                     padding=sequence.padding)

    #Auto create marked sequences in other HMS modules.
    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        for record in res:
            record.acs_auto_create_sequences()
        return res

    @api.model
    def acs_get_blocking_data(self):
        ir_config_model = self.env["ir.config_parameter"]
        access_is_blocked = ir_config_model.sudo().get_param("acs.access.expired", "False")
        message = ''
        if access_is_blocked != 'False':
            message = ir_config_model.sudo().get_param("acs.access.message")
            if not message:
                message = "Your Access Are blocked please contact at info@almightycs.com"
        return {"name": message}

    @api.model
    def acs_send_access_data(self, data):
        try:
            domain = "https://www.almightyhms.com/acs/module/checksubscription"
            reply = requests.post(domain, json.dumps(data),
                                  headers={'accept': 'application/json', 'Content-Type': 'application/json'},
                                  timeout=10)
            if reply.status_code == 200:
                reply_json = json.loads(reply.text)
                subscription_status = reply_json.get('result', {}).get('subscription_status')
                ir_config_model = self.env["ir.config_parameter"].sudo()
                if subscription_status != 'active':
                    ir_config_model.set_param("acs.access.expired", "True")
                else:
                    ir_config_model.set_param("acs.access.expired", "False")
        except Exception as e:
            _logger.warning("ACS Access Data Sync failed: %s", str(e))

    @api.model
    def acs_update_access_data(self):
        user = self.env.user
        company = user.sudo().company_id
        ir_config_model = self.env["ir.config_parameter"].sudo()
        secret = ir_config_model.get_param("database.secret")
        url = ir_config_model.get_param("web.base.url")

        # Odoo 18 Fix: Dynamically get installed modules
        Module = self.env['ir.module.module'].sudo()
        installed_modules = Module.search([('state', '=', 'installed')]).mapped('name')

        data = {
            "installed_modules": installed_modules,
            "db_secret": secret,
            "company_name": company.name,
            "email": company.email,
            "mobile": company.mobile,
            "url": url,
            'users': self.env['res.users'].sudo().search_count([('share', '=', False)]),
            'physicians': self.env['hms.physician'].sudo().search_count([]),
            'patients': self.env['hms.patient'].sudo().search_count([]),
        }

        try:
            version_info = common.exp_version()
            data['version'] = version_info.get('server_serie')
        except:
            pass

        # Optimized check using the list we just fetched
        if 'acs_hms' in installed_modules:
            try:
                data.update({
                    'appointments': self.env['hms.appointment'].sudo().search_count([]),
                    'evaluations': self.env['acs.patient.evaluation'].sudo().search_count([]),
                    'prescriptions': self.env['prescription.order'].sudo().search_count([]),
                    'procedures': self.env['acs.patient.procedure'].sudo().search_count([]),
                    'treatments': self.env['hms.treatment'].sudo().search_count([]),
                })
            except:
                pass

        # Additional module checks
        module_mapping = {
            'acs_hms_insurance': [('insurance_policies', 'hms.patient.insurance'), ('claims', 'hms.insurance.claim')],
            'acs_hms_certification': [('certificates', 'certificate.management')],
            'acs_hms_hospitalization': [('hospitalizations', 'acs.hospitalization')],
            'acs_consent_form': [('consentforms', 'acs.consent.form')],
            'acs_hms_laboratory': [('laboratory_requests', 'acs.laboratory.request'),
                                   ('laboratory_results', 'patient.laboratory.test')],
            'acs_hms_radiology': [('radiology_requests', 'acs.radiology.request'),
                                  ('radiology_results', 'patient.radiology.test')],
            'acs_hms_commission': [('commissions', 'acs.commission')],
            'acs_hms_vaccination': [('vaccinations', 'acs.vaccination')],
            'acs_hms_emergency': [('emergencies', 'acs.hms.emergency')],
            'acs_hms_surgery': [('surgeries', 'hms.surgery')],
            'acs_sms': [('sms', 'acs.sms')],
            'acs_whatsapp': [('whatsapp', 'acs.whatsapp.message')],
        }

        for mod_name, fields_to_count in module_mapping.items():
            if mod_name in installed_modules:
                for data_key, model_name in fields_to_count:
                    try:
                        data[data_key] = self.env[model_name].sudo().search_count([])
                    except:
                        pass

        self.acs_send_access_data(data)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    birthday_mail_template_id = fields.Many2one('mail.template',
                                                related='company_id.birthday_mail_template_id',
                                                string='Birthday Wishes Template',
                                                help="This will set the default mail template for birthday wishes.",
                                                readonly=False)
    unique_gov_code = fields.Boolean('Unique Government Identity for Patient',
                                     related='company_id.unique_gov_code', readonly=False,
                                     help='Set this True if the Government Identity in patients should be unique.')
