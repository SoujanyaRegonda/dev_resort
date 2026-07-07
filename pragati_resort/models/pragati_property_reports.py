from odoo import models, api


class PragatiPropertyReportPdf(models.AbstractModel):
    """Feeds data into report_property_document.qweb template."""

    _name = 'report.pragati_resort.report_property_document'
    _description = 'Pragati Property PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['pragati.property'].browse(docids)

        # FIX: Dynamically fetch the company directly from the Property record
        company = docs[0].company_id if docs and docs[0].company_id else self.env.company

        return {
            'doc_ids': docids,
            'doc_model': 'pragati.property',
            'docs': docs,
            'company': company,
        }