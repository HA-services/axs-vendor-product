from odoo import api, fields, models

from .tools import product_purchase_uom, supplierinfo_uom_field
from .vendor_product import SYNC


class ProductSupplierinfo(models.Model):
    _inherit = 'product.supplierinfo'

    axv_price_id = fields.Many2one('axv.vendor.price', string='Vendor Catalog Price', index=True, copy=False,
                                   ondelete='set null', readonly=True)
    axv_vendor_product_id = fields.Many2one(related='axv_price_id.vendor_product_id', string='Vendor Product')

    @api.model_create_multi
    def create(self, vals_list):
        infos = super().create(vals_list)
        if not self.env.context.get(SYNC):
            for company in infos.company_id | self.env.company:
                todo = infos.filtered(lambda info: (info.company_id or self.env.company) == company)
                if todo and company.axv_auto_catalog:
                    self.env['axv.vendor.product']._generate_from_supplierinfo(todo)
        return infos

    def write(self, vals):
        res = super().write(vals)
        watched = {'price', 'min_qty', 'date_start', 'date_end', 'delay', 'currency_id'}
        if self.env.context.get(SYNC) or not set(vals) & watched:
            return res
        # A vendor price edited on the product form updates the catalog price.
        uom_field = supplierinfo_uom_field(self.env)
        for info in self.filtered('axv_price_id'):
            line = info.axv_price_id
            vendor_uom = line.vendor_product_id.uom_id
            source = info[uom_field] if uom_field else product_purchase_uom(info.product_tmpl_id)
            price, min_qty = info.price, info.min_qty
            if source and source != vendor_uom:
                price = source._compute_price(info.price, vendor_uom)
                min_qty = source._compute_quantity(info.min_qty, vendor_uom, round=False)
            line_vals = {'price': price, 'min_qty': min_qty, 'date_start': info.date_start, 'delay': info.delay,
                         'currency_id': info.currency_id.id}
            if not line.outdated:
                line_vals['date_end'] = info.date_end
            line.with_context(**{SYNC: True}).sudo().write(line_vals)
        return res

    def unlink(self):
        lines = self.axv_price_id
        res = super().unlink()
        if not self.env.context.get(SYNC):
            # Removing the price from the product stops using it: the catalog keeps it as outdated history.
            lines.exists().with_context(**{SYNC: True}).sudo().write({'outdated': True})
        return res
