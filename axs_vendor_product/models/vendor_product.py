from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount, formatLang

from .tools import product_purchase_uom, supplierinfo_uom_field, uom_compatible

SYNC = 'axv_sync'  # context key: the change comes from the vendor catalog, do not sync it back


class AxvVendorProduct(models.Model):
    _name = 'axv.vendor.product'
    _description = 'Vendor Product'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'partner_id, code, name, id'
    _rec_name = 'complete_name'

    name = fields.Char('Vendor Product Name', required=True, tracking=True)
    code = fields.Char('Vendor Code', tracking=True, index=True,
                       help='The reference of the product in the vendor catalog.')
    complete_name = fields.Char(compute='_compute_complete_name', store=True, index=True)
    partner_id = fields.Many2one('res.partner', string='Vendor', required=True, index=True, tracking=True,
                                 domain="[('parent_id', '=', False)]")
    product_id = fields.Many2one('product.product', string='Product', index=True, tracking=True,
                                 help='Your product this vendor product is bought as. Several vendor products, of the '
                                      'same or other vendors, can be linked to one product.')
    product_tmpl_id = fields.Many2one('product.template', string='Product Template', index=True,
                                      compute='_compute_product_tmpl_id', store=True, readonly=False,
                                      help='Filled from the product. Set it alone to link the vendor product to a '
                                           'product with variants as a whole.')
    product_uom_id = fields.Many2one('uom.uom', string='Product Unit', compute='_compute_product_uom_id')
    uom_id = fields.Many2one('uom.uom', string='Vendor Unit', required=True,
                             default=lambda self: self.env.ref('uom.product_uom_unit'),
                             help='Unit in which the vendor sells, quotes and counts stock.')
    uom_warning = fields.Char(compute='_compute_uom_warning')
    barcode = fields.Char('Vendor Barcode', index=True)
    url = fields.Char('Vendor Page', help='Link to the product page in the vendor catalog or web shop.')
    description = fields.Text()
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one('res.currency', string='Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    price_ids = fields.One2many('axv.vendor.price', 'vendor_product_id', string='Prices',
                                context={'active_test': False})
    stock_ids = fields.One2many('axv.vendor.stock', 'vendor_product_id', string='Stock')
    current_price = fields.Monetary('Price', compute='_compute_current_price', currency_field='current_currency_id',
                                    help='Price of the valid, current price line with the smallest minimum quantity.')
    current_currency_id = fields.Many2one('res.currency', compute='_compute_current_price')
    current_min_qty = fields.Float('For Quantity', compute='_compute_current_price', digits='Product Unit of Measure')
    price_count = fields.Integer(compute='_compute_counts')
    stock_qty = fields.Float('Vendor Stock', compute='_compute_stock', store=True, digits='Product Unit of Measure',
                             help='Current stock in all vendor locations, in the vendor unit.')
    stock_product_qty = fields.Float('Vendor Stock (Product Unit)', compute='_compute_stock', store=True,
                                     digits='Product Unit of Measure')
    stock_date = fields.Datetime('Stock Updated', compute='_compute_stock', store=True)
    stock_state = fields.Selection([
        ('available', 'In Stock'), ('out', 'Out of Stock'), ('unknown', 'Unknown')],
        compute='_compute_stock', store=True, string='Stock Status')
    delivery_days = fields.Float('Delivery Days', compute='_compute_stock', store=True, digits=(4, 1),
                                 help='Shortest average delivery time of a vendor location with stock.')

    @api.depends('code', 'name')
    def _compute_complete_name(self):
        for product in self:
            product.complete_name = '[%s] %s' % (product.code, product.name) if product.code else product.name

    @api.depends('product_id')
    def _compute_product_tmpl_id(self):
        for product in self:
            if product.product_id:
                product.product_tmpl_id = product.product_id.product_tmpl_id

    @api.depends('product_id', 'product_tmpl_id')
    def _compute_product_uom_id(self):
        for product in self:
            product.product_uom_id = (product.product_id or product.product_tmpl_id).uom_id

    @api.depends('uom_id', 'product_id', 'product_tmpl_id')
    def _compute_uom_warning(self):
        for product in self:
            target = (product.product_id or product.product_tmpl_id).uom_id
            if target and product.uom_id and not uom_compatible(product.uom_id, target):
                product.uom_warning = _(
                    'The vendor unit %(vendor)s cannot be converted to the product unit %(product)s: stock is not '
                    'converted and prices are not used in purchase orders.',
                    vendor=product.uom_id.display_name, product=target.display_name)
            else:
                product.uom_warning = False

    @api.depends('price_ids.price', 'price_ids.outdated', 'price_ids.min_qty', 'price_ids.date_start',
                 'price_ids.date_end')
    def _compute_current_price(self):
        today = fields.Date.context_today(self)
        for product in self:
            line = product.price_ids._valid(today)[:1]
            product.current_price = line.price
            product.current_currency_id = line.currency_id or product.currency_id
            product.current_min_qty = line.min_qty

    @api.depends('price_ids')
    def _compute_counts(self):
        for product in self:
            product.price_count = len(product.price_ids)

    @api.depends('stock_ids.quantity', 'stock_ids.product_qty', 'stock_ids.outdated', 'stock_ids.update_date',
                 'stock_ids.location_id.delivery_days')
    def _compute_stock(self):
        for product in self:
            current = product.stock_ids.filtered(lambda stock: not stock.outdated)
            product.stock_qty = sum(current.mapped('quantity'))
            product.stock_product_qty = sum(current.mapped('product_qty'))
            product.stock_date = max(product.stock_ids.mapped('update_date'), default=False)
            if not current:
                product.stock_state = 'unknown'
            else:
                product.stock_state = 'available' if product.stock_qty > 0 else 'out'
            with_stock = current.filtered(lambda stock: stock.quantity > 0).location_id
            product.delivery_days = min(with_stock.mapped('delivery_days'), default=0.0)

    @api.constrains('code', 'partner_id', 'company_id', 'active')
    def _check_unique_code(self):
        for product in self.filtered('code'):
            duplicate = self.with_context(active_test=False).search_count([
                ('id', '!=', product.id), ('partner_id', '=', product.partner_id.id), ('code', '=', product.code),
                ('company_id', '=', product.company_id.id)])
            if duplicate:
                raise ValidationError(_('The vendor %(vendor)s already has a product with the code %(code)s.',
                                        vendor=product.partner_id.display_name, code=product.code))

    @api.constrains('product_id', 'product_tmpl_id')
    def _check_template(self):
        for product in self:
            if product.product_id and product.product_tmpl_id != product.product_id.product_tmpl_id:
                raise ValidationError(_('The product template must be the template of the linked product.'))

    # ------------------------------------------------------------------ create and write
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('partner_id'):
                vendor = self.env['res.partner'].browse(vals['partner_id']).commercial_partner_id
                vals['partner_id'] = vendor.id
                if 'currency_id' not in vals and 'property_purchase_currency_id' in vendor._fields \
                        and vendor.property_purchase_currency_id:
                    vals['currency_id'] = vendor.property_purchase_currency_id.id
        products = super().create(vals_list)
        if not self.env.context.get('axv_no_notify'):
            for product in products:
                product._notify(_('New vendor product %s.', product.complete_name), 'created')
        return products

    def write(self, vals):
        if vals.get('partner_id'):
            vals['partner_id'] = self.env['res.partner'].browse(vals['partner_id']).commercial_partner_id.id
        res = super().write(vals)
        if set(vals) & {'product_id', 'product_tmpl_id', 'uom_id', 'name', 'code', 'partner_id', 'company_id',
                        'active'}:
            self.price_ids._sync_supplierinfo()
        if set(vals) & {'uom_id', 'product_id', 'product_tmpl_id'}:
            self.stock_ids._compute_product_qty()
        return res

    def unlink(self):
        supplierinfo = self.with_context(active_test=False).price_ids.supplierinfo_id
        res = super().unlink()
        supplierinfo.sudo().with_context(**{SYNC: True}).unlink()
        return res

    # ------------------------------------------------------------------ notifications
    def _notify(self, body, kind):
        """Post an update; followers of the vendor subscribed to this kind of update are notified too."""
        subtype_xmlid = 'axs_vendor_product.mt_vendor_product_%s' % kind
        parent = self.env.ref('axs_vendor_product.mt_partner_vendor_%s' % kind)
        for product in self:
            followers = product.partner_id.sudo().message_follower_ids.filtered(
                lambda follower: parent in follower.subtype_ids)
            extra = followers.partner_id - product.message_partner_ids - self.env.user.partner_id
            product.message_post(body=body, subtype_xmlid=subtype_xmlid, partner_ids=extra.ids)

    # ------------------------------------------------------------------ actions
    def action_link_products(self):
        """Link vendor products without product to the product with the same barcode or internal reference."""
        Product = self.env['product.product']
        linked = self.env['axv.vendor.product']
        for vendor_product in self.filtered(lambda p: not p.product_id and not p.product_tmpl_id):
            match = Product
            if vendor_product.barcode:
                match = Product.search([('barcode', '=', vendor_product.barcode)], limit=2)
            if not match and vendor_product.code:
                match = Product.search([('default_code', '=', vendor_product.code)], limit=2)
            if len(match) == 1:
                vendor_product.product_id = match
                linked |= vendor_product
        message = _('%(linked)s of %(total)s vendor products were linked to a product with the same barcode or '
                    'reference.', linked=len(linked), total=len(self))
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Link Products'), 'message': message,
                           'type': 'success' if linked else 'warning', 'sticky': False}}

    def action_create_product(self):
        self.ensure_one()
        if self.product_id or self.product_tmpl_id:
            raise UserError(_('This vendor product is already linked to a product.'))
        vals = {'name': self.name, 'purchase_ok': True, 'uom_id': self.uom_id.id}
        if 'uom_po_id' in self.env['product.template']._fields:
            vals['uom_po_id'] = self.uom_id.id
        if self.barcode and not self.env['product.product'].search_count([('barcode', '=', self.barcode)]):
            vals['barcode'] = self.barcode
        template = self.env['product.template'].create(vals)
        self.product_id = template.product_variant_id
        return {'type': 'ir.actions.act_window', 'res_model': 'product.template', 'res_id': template.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def action_create_rfq(self):
        self.ensure_one()
        product = self.product_id or self.product_tmpl_id.product_variant_id
        if not product or (not self.product_id and self.product_tmpl_id.product_variant_count > 1):
            raise UserError(_('Link the vendor product to a product variant first.'))
        quantity = self.price_ids._valid(fields.Date.context_today(self))[:1].min_qty or 1.0
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_id.id, 'company_id': (self.company_id or self.env.company).id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_qty': quantity})],
        })
        return {'type': 'ir.actions.act_window', 'res_model': 'purchase.order', 'res_id': order.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def action_open_stock(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('axs_vendor_product.action_vendor_stock')
        action['domain'] = [('vendor_product_id', '=', self.id)]
        action['context'] = {'default_vendor_product_id': self.id}
        return action

    def action_open_prices(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('axs_vendor_product.action_vendor_price')
        action['domain'] = [('vendor_product_id', '=', self.id)]
        action['context'] = {}
        return action

    def action_open_url(self):
        self.ensure_one()
        if not self.url:
            raise UserError(_('This vendor product has no vendor page.'))
        url = self.url if '://' in self.url else 'https://' + self.url
        return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}

    # ------------------------------------------------------------------ catalog from supplier prices
    @api.model
    def _generate_from_supplierinfo(self, infos=None):
        """Create vendor products and price lines from vendor prices of products not yet in the catalog."""
        if infos is None:
            infos = self.env['product.supplierinfo'].sudo().search([('axv_price_id', '=', False)])
        infos = infos.sudo().filtered(lambda info: not info.axv_price_id and info.partner_id and info.product_tmpl_id)
        uom_field = supplierinfo_uom_field(self.env)
        VendorProduct = self.sudo().with_context(active_test=False, axv_no_notify=True, mail_create_nolog=True,
                                                 tracking_disable=True)
        cache = {}
        created = VendorProduct.browse()
        for info in infos:
            vendor = info.partner_id.commercial_partner_id
            template = info.product_tmpl_id
            variant = info.product_id or (template.product_variant_id if template.product_variant_count == 1 else False)
            code = (info.product_code or '').strip()
            key = (vendor.id, info.company_id.id, code or None, variant.id if variant else None, template.id)
            vendor_product = cache.get(key)
            if not vendor_product and code:
                vendor_product = VendorProduct.search([('partner_id', '=', vendor.id), ('code', '=', code),
                                                       ('company_id', '=', info.company_id.id)], limit=1)
            if not vendor_product:
                uom = info[uom_field] if uom_field else product_purchase_uom(template)
                vendor_product = VendorProduct.create({
                    'name': (info.product_name or '').strip() or (variant or template).display_name,
                    'code': code or False, 'partner_id': vendor.id, 'company_id': info.company_id.id or False,
                    'product_id': variant.id if variant else False, 'product_tmpl_id': template.id,
                    'uom_id': uom.id, 'currency_id': info.currency_id.id or self.env.company.currency_id.id,
                })
                created |= vendor_product
            elif info.product_name and vendor_product in created \
                    and vendor_product.name == (variant or template).display_name:
                # Prefer the vendor's own product name given on another price break.
                vendor_product.name = info.product_name.strip()
            cache[key] = vendor_product
            line = self.env['axv.vendor.price'].sudo().with_context(**{SYNC: True}).create({
                'vendor_product_id': vendor_product.id, 'price': info.price, 'min_qty': info.min_qty,
                'currency_id': info.currency_id.id or vendor_product.currency_id.id,
                'date_start': info.date_start, 'date_end': info.date_end, 'delay': info.delay,
                'sequence': info.sequence, 'supplierinfo_id': info.id,
            })
            info.with_context(**{SYNC: True}).axv_price_id = line
        return created


class AxvVendorPrice(models.Model):
    _name = 'axv.vendor.price'
    _description = 'Vendor Price'
    _order = 'vendor_product_id, outdated, min_qty, date_start desc, id'

    vendor_product_id = fields.Many2one('axv.vendor.product', required=True, ondelete='cascade', index=True)
    partner_id = fields.Many2one(related='vendor_product_id.partner_id', store=True, index=True, string='Vendor')
    product_id = fields.Many2one(related='vendor_product_id.product_id', store=True, string='Product')
    company_id = fields.Many2one(related='vendor_product_id.company_id', store=True)
    uom_id = fields.Many2one(related='vendor_product_id.uom_id', string='Vendor Unit')
    sequence = fields.Integer(default=10)
    price = fields.Monetary(required=True, currency_field='currency_id', help='Price per vendor unit.')
    currency_id = fields.Many2one('res.currency', required=True,
                                  default=lambda self: self._default_currency())
    min_qty = fields.Float('Minimum Quantity', digits='Product Unit of Measure',
                           help='Minimum quantity in the vendor unit for this price.')
    date_start = fields.Date('Valid From')
    date_end = fields.Date('Valid To')
    delay = fields.Integer('Delivery Lead Time', default=1, help='Days between the order and the receipt.')
    outdated = fields.Boolean(help='Outdated prices are kept for history and are no longer used in purchase orders.')
    supplierinfo_id = fields.Many2one('product.supplierinfo', string='Product Vendor Price', readonly=True,
                                      ondelete='set null', index=True, copy=False)
    sync_state = fields.Selection([
        ('synced', 'Used in purchases'), ('outdated', 'Outdated'), ('no_product', 'No linked product'),
        ('uom', 'Units do not match'), ('inactive', 'Archived vendor product')],
        compute='_compute_sync_state', string='Purchase Use')

    @api.model
    def _default_currency(self):
        vendor_product = self.env['axv.vendor.product'].browse(self.env.context.get('default_vendor_product_id'))
        return (vendor_product.currency_id or self.env.company.currency_id).id

    @api.depends('outdated', 'supplierinfo_id', 'vendor_product_id.product_id', 'vendor_product_id.product_tmpl_id',
                 'vendor_product_id.uom_id', 'vendor_product_id.active')
    def _compute_sync_state(self):
        for line in self:
            line.sync_state = line._sync_problem() or ('outdated' if line.outdated else 'synced')

    @api.constrains('price', 'min_qty', 'date_start', 'date_end', 'delay')
    def _check_values(self):
        for line in self:
            if line.price < 0 or line.min_qty < 0 or line.delay < 0:
                raise ValidationError(_('Prices, quantities and lead times cannot be negative.'))
            if line.date_start and line.date_end and line.date_end < line.date_start:
                raise ValidationError(_('The end date of a price cannot be before its start date.'))

    def _valid(self, day):
        """Current lines on a day, best first (smallest minimum quantity, then lowest price)."""
        lines = self.filtered(lambda line: not line.outdated
                              and (not line.date_start or line.date_start <= day)
                              and (not line.date_end or line.date_end >= day))
        return lines.sorted(lambda line: (line.min_qty, line.price))

    def _sync_problem(self):
        self.ensure_one()
        vendor_product = self.vendor_product_id
        template = vendor_product.product_tmpl_id
        if not vendor_product.active:
            return 'inactive'
        if not template:
            return 'no_product'
        if not uom_compatible(vendor_product.uom_id, (vendor_product.product_id or template).uom_id):
            return 'uom'
        return False

    # ------------------------------------------------------------------ supplier info
    def _supplierinfo_vals(self):
        self.ensure_one()
        vendor_product = self.vendor_product_id
        template = vendor_product.product_tmpl_id
        uom_field = supplierinfo_uom_field(self.env)
        price, min_qty = self.price, self.min_qty
        vals = {}
        if uom_field:
            vals[uom_field] = vendor_product.uom_id.id
        else:
            # The vendor price follows the purchase unit of the product: convert price and quantity to it.
            target = product_purchase_uom(template)
            if target != vendor_product.uom_id:
                price = vendor_product.uom_id._compute_price(self.price, target)
                min_qty = vendor_product.uom_id._compute_quantity(self.min_qty, target, round=False)
        date_end = self.date_end
        if self.outdated:
            yesterday = fields.Date.context_today(self) - timedelta(days=1)
            date_end = min(date_end, yesterday) if date_end else yesterday
            if self.date_start and date_end < self.date_start:
                date_end = self.date_start
        product = vendor_product.product_id
        vals.update({
            'partner_id': vendor_product.partner_id.id, 'product_tmpl_id': template.id,
            'product_id': product.id if product and template.product_variant_count > 1 else False,
            'product_name': vendor_product.name, 'product_code': vendor_product.code or False,
            'price': price, 'min_qty': min_qty, 'currency_id': self.currency_id.id,
            'date_start': self.date_start, 'date_end': date_end, 'delay': self.delay,
            'company_id': vendor_product.company_id.id or False, 'sequence': self.sequence, 'axv_price_id': self.id,
        })
        return vals

    def _sync_supplierinfo(self):
        """Create, update or remove the product vendor price of each line."""
        Info = self.env['product.supplierinfo'].sudo().with_context(**{SYNC: True})
        for line in self.with_context(active_test=False):
            if line._sync_problem():
                if line.supplierinfo_id:
                    info = line.supplierinfo_id
                    line.with_context(**{SYNC: True}).sudo().supplierinfo_id = False
                    info.sudo().with_context(**{SYNC: True}).unlink()
                continue
            vals = line._supplierinfo_vals()
            if line.supplierinfo_id:
                line.supplierinfo_id.sudo().with_context(**{SYNC: True}).write(vals)
            else:
                line.with_context(**{SYNC: True}).sudo().supplierinfo_id = Info.create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self.env.context.get(SYNC):
            lines._sync_supplierinfo()
            if not self.env.context.get('axv_no_notify'):
                for line in lines:
                    line.vendor_product_id._notify(
                        _('New price %(price)s for %(qty)s %(uom)s.', price=line._amount(line.price),
                          qty=formatLang(self.env, line.min_qty), uom=line.uom_id.name), 'price')
        return lines

    def write(self, vals):
        before = {line.id: (line.price, line.outdated) for line in self} if 'price' in vals or 'outdated' in vals \
            else {}
        res = super().write(vals)
        fields_used = {'price', 'currency_id', 'min_qty', 'date_start', 'date_end', 'delay', 'outdated', 'sequence',
                       'vendor_product_id'}
        if set(vals) & fields_used and not self.env.context.get(SYNC):
            self._sync_supplierinfo()
        if before and not self.env.context.get('axv_no_notify'):
            for line in self:
                old_price, old_outdated = before[line.id]
                if line.currency_id.compare_amounts(old_price, line.price) != 0:
                    line.vendor_product_id._notify(
                        Markup(_('Price for %(qty)s %(uom)s changed: %(old)s &#8594; %(new)s.')) % {
                            'qty': formatLang(self.env, line.min_qty), 'uom': line.uom_id.name,
                            'old': line._amount(old_price), 'new': line._amount(line.price)}, 'price')
                elif line.outdated and not old_outdated:
                    line.vendor_product_id._notify(
                        _('Price %(price)s for %(qty)s %(uom)s is outdated.', price=line._amount(line.price),
                          qty=formatLang(self.env, line.min_qty), uom=line.uom_id.name), 'price')
        return res

    def unlink(self):
        infos = self.supplierinfo_id
        res = super().unlink()
        infos.sudo().with_context(**{SYNC: True}).unlink()
        return res

    def _amount(self, amount):
        return format_amount(self.env, amount, self.currency_id)

    def action_mark_outdated(self):
        self.write({'outdated': True})

    def action_restore(self):
        self.write({'outdated': False})
