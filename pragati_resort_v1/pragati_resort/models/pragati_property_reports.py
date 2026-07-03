from odoo import models, api


class PragatiPropertyReportPdf(models.AbstractModel):
    """Feeds data into report_property_document.qweb template."""

    # THE FIX: Changed 'pragati_property' to 'pragati_resort' to match the XML
    _name = 'report.pragati_resort.report_property_document'
    _description = 'Pragati Property PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['pragati.property'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'pragati.property',
            'docs': docs,
            'company': self.env.company,
        }