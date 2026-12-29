from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    axv_vendor_qty = fields.Float('Vendor Stock', compute='_compute_axv_vendor_qty', digits='Product Unit of Measure',
                                  help='Current stock of this vendor for the product, in the product unit.')
    axv_vendor_known = fields.Boolean(compute='_compute_axv_vendor_qty')
    axv_short = fields.Boolean('Above Vendor Stock', compute='_compute_axv_vendor_qty')

    @api.depends('product_id', 'order_id.partner_id', 'product_uom_qty')
    def _compute_axv_vendor_qty(self):
        lines = self.filtered(lambda line: line.product_id and line.order_id.partner_id)
        stocks = self.env['axv.vendor.stock'].search([
            ('product_id', 'in', lines.product_id.ids),
            ('partner_id', 'in', lines.order_id.partner_id.commercial_partner_id.ids),
            ('outdated', '=', False)]) if lines else self.env['axv.vendor.stock']
        totals = {}
        for stock in stocks:
            key = (stock.partner_id.id, stock.product_id.id)
            totals[key] = totals.get(key, 0.0) + stock.product_qty
        for line in self:
            key = (line.order_id.partner_id.commercial_partner_id.id, line.product_id.id)
            line.axv_vendor_known = key in totals
            line.axv_vendor_qty = totals.get(key, 0.0)
            line.axv_short = line.axv_vendor_known and line.product_uom_qty > line.axv_vendor_qty
