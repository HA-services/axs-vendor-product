from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    axv_vendor_product_ids = fields.One2many('axv.vendor.product', 'product_tmpl_id', string='Vendor Products')
    axv_vendor_stock_ids = fields.One2many('axv.vendor.stock', 'product_tmpl_id', string='Vendor Stock Lines',
                                           domain=[('outdated', '=', False)])
    axv_vendor_product_count = fields.Integer('Vendor Product Count', compute='_compute_axv_vendor')
    axv_vendor_qty = fields.Float('Vendor Stock', compute='_compute_axv_vendor', digits='Product Unit of Measure',
                                  help='Current stock of all vendors, in the product unit.')

    @api.depends('axv_vendor_product_ids', 'axv_vendor_stock_ids.product_qty')
    def _compute_axv_vendor(self):
        for template in self:
            template.axv_vendor_product_count = len(template.axv_vendor_product_ids)
            template.axv_vendor_qty = sum(template.axv_vendor_stock_ids.mapped('product_qty'))

    def action_axv_vendor_products(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('axs_vendor_product.action_vendor_product')
        action['domain'] = [('product_tmpl_id', '=', self.id)]
        action['context'] = {'default_product_tmpl_id': self.id,
                             'default_product_id': self.product_variant_id.id if self.product_variant_count == 1 else False}
        return action


class ProductProduct(models.Model):
    _inherit = 'product.product'

    axv_vendor_product_ids = fields.One2many('axv.vendor.product', 'product_id', string='Vendor Products of the Variant')

    def action_axv_vendor_products(self):
        self.ensure_one()
        return self.product_tmpl_id.action_axv_vendor_products()
