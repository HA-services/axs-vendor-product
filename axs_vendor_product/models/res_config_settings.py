from odoo import _, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    axv_auto_catalog = fields.Boolean(related='company_id.axv_auto_catalog', readonly=False)
    axv_stale_days = fields.Integer(related='company_id.axv_stale_days', readonly=False)
    axv_price_tips = fields.Html(related='company_id.axv_price_tips', readonly=False)
    axv_stock_tips = fields.Html(related='company_id.axv_stock_tips', readonly=False)

    def action_axv_generate_catalog(self):
        created = self.env['axv.vendor.product']._generate_from_supplierinfo()
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Vendor Catalog'), 'type': 'success', 'sticky': False,
            'message': _('%s vendor products created from vendor prices of products.', len(created))}}

    def action_axv_price_template(self):
        return self.env['axv.import.wizard']._template_action('price')

    def action_axv_stock_template(self):
        return self.env['axv.import.wizard']._template_action('stock')
