from collections import Counter
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import formatLang

from .tools import uom_compatible


class AxvVendorLocation(models.Model):
    _name = 'axv.vendor.location'
    _description = 'Vendor Location'
    _order = 'partner_id, sequence, name, id'
    _rec_name = 'complete_name'

    name = fields.Char(required=True)
    complete_name = fields.Char(compute='_compute_complete_name', store=True)
    partner_id = fields.Many2one('res.partner', string='Vendor', required=True, index=True,
                                 domain="[('parent_id', '=', False)]")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    street = fields.Char()
    city = fields.Char()
    zip = fields.Char()
    country_id = fields.Many2one('res.country', string='Country')
    delivery_days = fields.Float('Average Delivery Time (days)', digits=(4, 1),
                                 help='Usual time between your order and the delivery from this location.')
    note = fields.Text()
    stock_ids = fields.One2many('axv.vendor.stock', 'location_id', string='Stock')
    stock_count = fields.Integer(compute='_compute_stock_count')

    @api.depends('name', 'partner_id.name')
    def _compute_complete_name(self):
        for location in self:
            location.complete_name = '%s / %s' % (location.partner_id.name, location.name) \
                if location.partner_id else location.name

    def _compute_stock_count(self):
        stocks = self.env['axv.vendor.stock'].search([('location_id', 'in', self.ids)])
        counts = Counter(stock.location_id.id for stock in stocks)
        for location in self:
            location.stock_count = counts.get(location.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('partner_id'):
                vals['partner_id'] = self.env['res.partner'].browse(vals['partner_id']).commercial_partner_id.id
        return super().create(vals_list)

    def action_open_stock(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('axs_vendor_product.action_vendor_stock')
        action['domain'] = [('location_id', '=', self.id)]
        action['context'] = {'default_location_id': self.id, 'search_default_current': 1}
        return action


class AxvVendorStock(models.Model):
    _name = 'axv.vendor.stock'
    _description = 'Vendor Stock'
    _order = 'vendor_product_id, location_id'

    vendor_product_id = fields.Many2one('axv.vendor.product', string='Vendor Product', required=True,
                                        ondelete='cascade', index=True)
    partner_id = fields.Many2one(related='vendor_product_id.partner_id', store=True, index=True, string='Vendor')
    product_id = fields.Many2one(related='vendor_product_id.product_id', store=True, index=True, string='Product')
    product_tmpl_id = fields.Many2one(related='vendor_product_id.product_tmpl_id', store=True, index=True,
                                      string='Product Template')
    company_id = fields.Many2one(related='vendor_product_id.company_id', store=True)
    location_id = fields.Many2one('axv.vendor.location', string='Vendor Location', required=True, index=True,
                                  ondelete='restrict', domain="[('partner_id', '=', partner_id)]")
    quantity = fields.Float(digits='Product Unit of Measure', help='Quantity in the vendor unit.')
    uom_id = fields.Many2one(related='vendor_product_id.uom_id', string='Vendor Unit')
    product_qty = fields.Float('Quantity (Product Unit)', compute='_compute_product_qty', store=True,
                               digits='Product Unit of Measure',
                               help='Quantity converted to the unit of your product. 0 when the units do not match.')
    product_uom_id = fields.Many2one(related='vendor_product_id.product_uom_id', string='Product Unit')
    delivery_days = fields.Float(related='location_id.delivery_days', string='Delivery Days')
    update_date = fields.Datetime('Updated On', default=fields.Datetime.now, required=True)
    outdated = fields.Boolean(help='The quantity is no longer correct. Outdated stock is not counted.')
    note = fields.Char()

    _sql_constraints = [
        ('location_unique', 'UNIQUE(vendor_product_id, location_id)',
         'A vendor product has one stock line per vendor location.'),
    ]

    @api.depends('quantity', 'vendor_product_id.uom_id', 'vendor_product_id.product_id',
                 'vendor_product_id.product_tmpl_id')
    def _compute_product_qty(self):
        for stock in self:
            vendor_product = stock.vendor_product_id
            target = (vendor_product.product_id or vendor_product.product_tmpl_id).uom_id
            if target and uom_compatible(vendor_product.uom_id, target):
                stock.product_qty = vendor_product.uom_id._compute_quantity(stock.quantity, target, round=False)
            else:
                stock.product_qty = 0.0

    @api.constrains('quantity', 'location_id', 'vendor_product_id')
    def _check_stock(self):
        for stock in self:
            if stock.quantity < 0:
                raise ValidationError(_('Vendor stock cannot be negative.'))
            if stock.location_id.partner_id != stock.vendor_product_id.partner_id:
                raise ValidationError(_('The location %(location)s does not belong to the vendor %(vendor)s.',
                                        location=stock.location_id.display_name,
                                        vendor=stock.vendor_product_id.partner_id.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        stocks = super().create(vals_list)
        if not self.env.context.get('axv_no_notify'):
            for stock in stocks:
                stock.vendor_product_id._notify(
                    _('Stock at %(location)s: %(qty)s %(uom)s.', location=stock.location_id.name,
                      qty=formatLang(self.env, stock.quantity), uom=stock.uom_id.name), 'stock')
        return stocks

    def write(self, vals):
        before = {stock.id: stock.quantity for stock in self} if 'quantity' in vals else {}
        if 'quantity' in vals and 'update_date' not in vals:
            vals = dict(vals, update_date=fields.Datetime.now())
            vals.setdefault('outdated', False)
        res = super().write(vals)
        if before and not self.env.context.get('axv_no_notify'):
            for stock in self:
                if stock.quantity != before[stock.id]:
                    stock.vendor_product_id._notify(
                        Markup(_('Stock at %(location)s: %(old)s &#8594; %(new)s %(uom)s.')) % {
                            'location': stock.location_id.name, 'old': formatLang(self.env, before[stock.id]),
                            'new': formatLang(self.env, stock.quantity), 'uom': stock.uom_id.name}, 'stock')
        return res

    def action_mark_outdated(self):
        self.write({'outdated': True})

    @api.model
    def _cron_outdate_stale(self):
        """Mark stock older than the company setting as outdated."""
        for company in self.env['res.company'].search([('axv_stale_days', '>', 0)]):
            limit = fields.Datetime.now() - timedelta(days=company.axv_stale_days)
            stale = self.search([('outdated', '=', False), ('update_date', '<', limit),
                                 '|', ('company_id', '=', company.id), ('company_id', '=', False)])
            stale.with_context(axv_no_notify=True).write({'outdated': True})
