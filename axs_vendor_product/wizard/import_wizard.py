import csv
import datetime
import io
import re

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.tools import binary_bytes

COLUMNS = {
    'price': ['Vendor Code', 'Vendor Product', 'Odoo Product', 'Barcode', 'Unit', 'Price', 'Currency',
              'Minimum Quantity', 'Delivery Days', 'Valid From', 'Valid To'],
    'stock': ['Vendor Code', 'Vendor Product', 'Odoo Product', 'Barcode', 'Unit', 'Location', 'Quantity'],
}
EXAMPLES = {
    'price': [['VC-1001', 'Arabica beans, 1 kg bag', 'COF-1KG', '5012345678900', 'Units', 18.5, 'USD', 1, 5,
               datetime.date(2027, 1, 1), None],
              ['VC-1001', 'Arabica beans, 1 kg bag', 'COF-1KG', '5012345678900', 'Units', 16.9, 'USD', 50, 5,
               datetime.date(2027, 1, 1), datetime.date(2027, 6, 30)]],
    'stock': [['VC-1001', 'Arabica beans, 1 kg bag', 'COF-1KG', '5012345678900', 'Units', 'Main warehouse', 240],
              ['VC-1001', 'Arabica beans, 1 kg bag', 'COF-1KG', '5012345678900', 'Units', 'Port depot', 60]],
}


def read_rows(self, content, filename):
    """Rows of a CSV, XLSX or XLS file as lists of Python values (self: a record, for translations)."""
    name = (filename or '').lower()
    if name.endswith('.csv') or name.endswith('.txt'):
        text = content.decode('utf-8-sig', errors='replace')
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        return [row for row in csv.reader(io.StringIO(text), dialect)]
    if name.endswith('.xlsx'):
        try:
            import openpyxl
        except ImportError:
            openpyxl = None
        if openpyxl:
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = book.worksheets[0]
            return [list(row) for row in sheet.iter_rows(values_only=True)]
        return _read_xlrd(self, content)
    if name.endswith('.xls'):
        return _read_xlrd(self, content)
    raise UserError(_('Choose a .xlsx, .xls or .csv file.'))


def _read_xlrd(self, content):
    import xlrd
    try:
        book = xlrd.open_workbook(file_contents=content)
    except Exception as error:  # noqa: BLE001 - xlrd raises several error types
        raise UserError(_('The spreadsheet cannot be read: %s', error)) from None
    sheet = book.sheet_by_index(0)
    rows = []
    for index in range(sheet.nrows):
        row = []
        for cell in sheet.row(index):
            if cell.ctype == xlrd.XL_CELL_DATE:
                row.append(xlrd.xldate_as_datetime(cell.value, book.datemode))
            elif cell.ctype == xlrd.XL_CELL_EMPTY:
                row.append(None)
            else:
                row.append(cell.value)
        rows.append(row)
    return rows


def as_text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def as_number(value):
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 10)  # spreadsheet readers can return 3.8000000000000003
    text = str(value).strip().replace('\u00a0', '').replace(' ', '')
    if re.fullmatch(r'-?\d{1,3}(\.\d{3})+,\d+', text) or re.fullmatch(r'-?\d+,\d+', text):
        text = text.replace('.', '').replace(',', '.')
    else:
        text = text.replace(',', '')
    try:
        return round(float(text), 10)
    except ValueError:
        raise ValueError(value) from None


def as_date(value):
    if value in (None, ''):
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%d.%m.%Y', '%m/%d/%Y'):
        try:
            return datetime.datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise ValueError(value)


class AxvImportWizard(models.TransientModel):
    _name = 'axv.import.wizard'
    _description = 'Import Vendor Data'

    import_type = fields.Selection([('price', 'Products and prices'), ('stock', 'Products and stock')],
                                   string='Import', required=True, default='price')
    partner_id = fields.Many2one('res.partner', string='Vendor', required=True, domain="[('parent_id', '=', False)]")
    file = fields.Binary(string='File')
    filename = fields.Char()
    currency_id = fields.Many2one('res.currency', string='Default Currency',
                                  default=lambda self: self.env.company.currency_id,
                                  help='Used for rows without currency.')
    location_id = fields.Many2one('axv.vendor.location', string='Default Location',
                                  domain="[('partner_id', '=', partner_id)]", help='Used for rows without location.')
    create_locations = fields.Boolean('Create Unknown Locations', default=True)
    link_products = fields.Boolean('Link Products by Barcode or Reference', default=True,
                                   help='Rows without Odoo Product are linked to the product with the same barcode, '
                                        'or with the vendor code as internal reference, when there is exactly one.')
    archive_previous = fields.Boolean('Archive Products Not in the File',
                                      help='Vendor products of this vendor that are not in the file are archived: '
                                           'the file replaces the catalog.')
    outdate_previous = fields.Boolean('Mark Previous Data as Outdated',
                                      help='Prices: earlier prices of this vendor that are not in the file are marked '
                                           'outdated. Stock: quantities of this vendor that are not in the file are '
                                           'marked outdated.')
    state = fields.Selection([('upload', 'Upload'), ('preview', 'Preview'), ('done', 'Done')], default='upload')
    line_ids = fields.One2many('axv.import.line', 'wizard_id', string='Rows')
    error_count = fields.Integer(compute='_compute_counts')
    selected_count = fields.Integer(compute='_compute_counts')
    result = fields.Html(readonly=True, sanitize=False)
    tips = fields.Html(compute='_compute_tips', sanitize=False)

    @api.depends('line_ids.status', 'line_ids.selected')
    def _compute_counts(self):
        for wizard in self:
            wizard.error_count = len(wizard.line_ids.filtered(lambda line: line.status == 'error'))
            wizard.selected_count = len(wizard.line_ids.filtered(lambda line: line.selected and line.status != 'error'))

    @api.depends('import_type')
    def _compute_tips(self):
        for wizard in self:
            company = self.env.company
            wizard.tips = company.axv_stock_tips if wizard.import_type == 'stock' else company.axv_price_tips

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.location_id.partner_id != self.partner_id:
            self.location_id = self.env['axv.vendor.location'].search(
                [('partner_id', '=', self.partner_id.id)], limit=1)

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new', 'name': _('Import Vendor Data')}

    # ------------------------------------------------------------------ templates
    @api.model
    def _template_content(self, kind):
        import xlsxwriter
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = book.add_worksheet(_('Prices') if kind == 'price' else _('Stock'))
        header = book.add_format({'bold': True, 'bg_color': '#E5E7EB', 'border': 1})
        date = book.add_format({'num_format': 'yyyy-mm-dd'})
        for col, title in enumerate(COLUMNS[kind]):
            sheet.write(0, col, title, header)
            sheet.set_column(col, col, max(14, len(title) + 4))
        for row, values in enumerate(EXAMPLES[kind], start=1):
            for col, value in enumerate(values):
                if isinstance(value, datetime.date):
                    sheet.write_datetime(row, col, datetime.datetime(value.year, value.month, value.day), date)
                elif value is not None:
                    sheet.write(row, col, value)
        sheet.freeze_panes(1, 0)
        book.close()
        return output.getvalue()

    @api.model
    def _template_action(self, kind):
        filename = 'vendor_prices_template.xlsx' if kind == 'price' else 'vendor_stock_template.xlsx'
        attachment = self.env['ir.attachment'].sudo().create({
            'name': filename, 'raw': self._template_content(kind),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'res_model': 'axv.import.wizard', 'public': False,
        })
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s?download=true' % attachment.id}

    def action_download_template(self):
        self.ensure_one()
        return self._template_action(self.import_type)

    # ------------------------------------------------------------------ parsing
    def _vendor(self):
        return self.partner_id.commercial_partner_id

    def _find_vendor_product(self, code, name):
        VendorProduct = self.env['axv.vendor.product'].with_context(active_test=False)
        domain = [('partner_id', '=', self._vendor().id),
                  '|', ('company_id', '=', False), ('company_id', '=', self.env.company.id)]
        if code:
            return VendorProduct.search(domain + [('code', '=', code)], limit=1)
        return VendorProduct.search(domain + [('code', '=', False), ('name', '=', name)], limit=1)

    def _find_product(self, reference):
        Product = self.env['product.product']
        found = Product.search([('default_code', '=', reference)], limit=2)
        if not found:
            found = Product.search([('barcode', '=', reference)], limit=2)
        return found

    def _find_uom(self, name):
        # The unit name is translated: search broadly, then keep the exact name, ignoring case.
        candidates = self.env['uom.uom'].search([('name', 'ilike', name)])
        return candidates.filtered(lambda uom: (uom.name or '').lower() == name.lower())[:1]

    def _find_currency(self, name):
        return self.env['res.currency'].search(['|', ('name', '=ilike', name), ('symbol', '=', name)], limit=1)

    def _parse_row(self, number, row):
        kind = self.import_type
        size = len(COLUMNS[kind])
        row = list(row) + [None] * (size - len(row))
        vals = {'row': number, 'code': as_text(row[0]), 'name': as_text(row[1]), 'odoo_ref': as_text(row[2]),
                'barcode': as_text(row[3]), 'uom_name': as_text(row[4])}
        errors = []
        if not vals['code'] and not vals['name']:
            errors.append(_('Vendor Code or Vendor Product is required.'))
        if vals['uom_name'] and not self._find_uom(vals['uom_name']):
            errors.append(_('Unknown unit "%s".', vals['uom_name']))
        if vals['odoo_ref']:
            found = self._find_product(vals['odoo_ref'])
            if len(found) != 1:
                errors.append(_('No product with the reference or barcode "%s".', vals['odoo_ref']) if not found
                              else _('Several products have the reference or barcode "%s".', vals['odoo_ref']))
        try:
            if kind == 'price':
                vals['price'] = as_number(row[5])
                vals['currency_name'] = as_text(row[6])
                vals['min_qty'] = as_number(row[7]) or 0.0
                delay = as_number(row[8])
                vals['delay'] = int(delay) if delay is not None else 0
                vals['has_delay'] = delay is not None
                vals['date_start'] = as_date(row[9])
                vals['date_end'] = as_date(row[10])
                if vals['price'] is None:
                    errors.append(_('Price is required.'))
                elif vals['price'] < 0 or vals['min_qty'] < 0:
                    errors.append(_('Prices and quantities cannot be negative.'))
                if vals['currency_name'] and not self._find_currency(vals['currency_name']):
                    errors.append(_('Unknown or inactive currency "%s".', vals['currency_name']))
                if vals['date_start'] and vals['date_end'] and vals['date_end'] < vals['date_start']:
                    errors.append(_('Valid To is before Valid From.'))
            else:
                vals['location_name'] = as_text(row[5])
                vals['quantity'] = as_number(row[6])
                if vals['quantity'] is None:
                    errors.append(_('Quantity is required.'))
                elif vals['quantity'] < 0:
                    errors.append(_('Quantity cannot be negative.'))
                if not vals['location_name'] and not self.location_id:
                    errors.append(_('Location is required: fill the column or choose a default location.'))
                elif vals['location_name'] and not self.create_locations and not self._find_location(
                        vals['location_name']):
                    errors.append(_('Unknown location "%s".', vals['location_name']))
        except ValueError as error:
            errors.append(_('"%s" is not a valid number or date.', error.args[0]))
        existing = self._find_vendor_product(vals['code'], vals['name']) if not errors or vals['code'] or vals['name'] \
            else False
        if errors:
            vals.update(status='error', message=' '.join(errors), selected=False)
        else:
            vals.update(status='update' if existing else 'new', selected=True,
                        message=_('Update %s', existing.complete_name) if existing else _('New vendor product'))
        return vals

    def _find_location(self, name):
        return self.env['axv.vendor.location'].with_context(active_test=False).search(
            [('partner_id', '=', self._vendor().id), ('name', '=ilike', name)], limit=1)

    def action_parse(self):
        self.ensure_one()
        content = binary_bytes(self.file)
        if not content:
            raise UserError(_('Choose the file to import.'))
        rows = read_rows(self, content, self.filename)
        if len(rows) < 2:
            raise UserError(_('The file has no rows to import below the title row.'))
        lines = []
        seen = {}
        for number, row in enumerate(rows[1:], start=2):
            if not any(as_text(value) for value in row):
                continue
            vals = self._parse_row(number, row)
            if self.import_type == 'stock' and vals['status'] != 'error':
                key = (vals['code'] or vals['name'], (vals['location_name'] or '').lower())
                if key in seen:
                    vals.update(status='error', selected=False,
                                message=_('Same product and location as row %s.', seen[key]))
                else:
                    seen[key] = number
            lines.append((0, 0, vals))
        self.line_ids.unlink()
        self.write({'line_ids': lines, 'state': 'preview'})
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({'state': 'upload', 'result': False})
        return self._reopen()

    def action_select_all(self):
        self.line_ids.filtered(lambda line: line.status != 'error').write({'selected': True})
        return self._reopen()

    def action_select_none(self):
        self.line_ids.write({'selected': False})
        return self._reopen()

    # ------------------------------------------------------------------ import
    def action_import(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: line.selected and line.status != 'error').sorted('row')
        if not lines:
            raise UserError(_('Select at least one row without error.'))
        vendor = self._vendor()
        ctx = dict(self.env.context, axv_no_notify=True, mail_create_nolog=True, tracking_disable=True)
        VendorProduct = self.env['axv.vendor.product'].with_context(ctx)
        touched_products = VendorProduct.browse()
        touched_prices = self.env['axv.vendor.price'].browse()
        touched_stock = self.env['axv.vendor.stock'].browse()
        created = updated = 0
        cache = {}
        for line in lines:
            key = line.code or ('name', line.name)
            vendor_product = cache.get(key)
            if not vendor_product:
                vendor_product = self.with_context(ctx)._find_vendor_product(line.code, line.name)
                if vendor_product:
                    updated += 1
                else:
                    vendor_product = VendorProduct.create(self._new_product_vals(line))
                    created += 1
                cache[key] = vendor_product
            vendor_product.write(self._product_update_vals(line, vendor_product))
            touched_products |= vendor_product
            if self.import_type == 'price':
                touched_prices |= self.with_context(ctx)._import_price(line, vendor_product)
            else:
                touched_stock |= self.with_context(ctx)._import_stock(line, vendor_product)
        archived = outdated = 0
        domain = [('partner_id', '=', vendor.id), '|', ('company_id', '=', False),
                  ('company_id', '=', self.env.company.id)]
        if self.archive_previous:
            others = VendorProduct.search(domain + [('id', 'not in', touched_products.ids)])
            archived = len(others)
            others.write({'active': False})
        if self.outdate_previous:
            if self.import_type == 'price':
                previous = self.env['axv.vendor.price'].with_context(ctx).search(
                    domain + [('outdated', '=', False), ('id', 'not in', touched_prices.ids)])
            else:
                previous = self.env['axv.vendor.stock'].with_context(ctx).search(
                    domain + [('outdated', '=', False), ('id', 'not in', touched_stock.ids)])
            outdated = len(previous)
            previous.write({'outdated': True})
        kind = 'price' if self.import_type == 'price' else 'stock'
        summary = _('Updated by the import of %(file)s: %(count)s rows.', file=self.filename or _('a file'),
                    count=len(lines))
        for vendor_product in touched_products:
            vendor_product.with_context(axv_no_notify=False)._notify(summary, kind)
        vendor.message_post(body=_(
            'Vendor data import (%(kind)s) from %(file)s: %(created)s vendor products created, %(updated)s updated, '
            '%(archived)s archived, %(outdated)s outdated, %(skipped)s rows skipped.',
            kind=dict(self._fields['import_type']._description_selection(self.env))[self.import_type],
            file=self.filename or '-', created=created, updated=updated, archived=archived, outdated=outdated,
            skipped=len(self.line_ids) - len(lines)))
        self.write({'state': 'done', 'result': self._result_html(created, updated, archived, outdated, lines)})
        return self._reopen()

    def _result_html(self, created, updated, archived, outdated, lines):
        errors = self.line_ids.filtered(lambda line: line.status == 'error')
        skipped = self.line_ids - lines - errors
        items = [
            (_('Rows imported'), len(lines)), (_('Vendor products created'), created),
            (_('Vendor products updated'), updated), (_('Archived (not in the file)'), archived),
            (_('Marked outdated'), outdated), (_('Rows not selected'), len(skipped)),
            (_('Rows with errors'), len(errors)),
        ]
        html = Markup('<table class="table table-sm o_axv_result"><tbody>')
        for label, value in items:
            html += Markup('<tr><td>%s</td><td class="text-end fw-bold">%s</td></tr>') % (label, value)
        html += Markup('</tbody></table>')
        if errors:
            html += Markup('<p class="fw-bold">%s</p><ul>') % _('Errors')
            for line in errors:
                html += Markup('<li>%s</li>') % _('Row %(row)s: %(message)s', row=line.row, message=line.message)
            html += Markup('</ul>')
        return html

    def _new_product_vals(self, line):
        vals = {'partner_id': self._vendor().id, 'code': line.code or False,
                'name': line.name or line.code, 'company_id': self.env.company.id}
        if line.import_type == 'price':
            currency = self._find_currency(line.currency_name) if line.currency_name else self.currency_id
            vals['currency_id'] = (currency or self.env.company.currency_id).id
        return vals

    def _product_update_vals(self, line, vendor_product):
        vals = {}
        if not vendor_product.active:
            vals['active'] = True
        if line.name and line.name != vendor_product.name:
            vals['name'] = line.name
        if line.barcode and line.barcode != vendor_product.barcode:
            vals['barcode'] = line.barcode
        # Prices are quoted in the unit of the row; stock rows only convert their quantity, except for a new product.
        new_product = not vendor_product.price_ids and not vendor_product.stock_ids
        if line.uom_name and (self.import_type == 'price' or new_product):
            uom = self._find_uom(line.uom_name)
            if uom and uom != vendor_product.uom_id:
                vals['uom_id'] = uom.id
        product = self.env['product.product']
        if line.odoo_ref:
            product = self._find_product(line.odoo_ref)
        elif self.link_products and not vendor_product.product_id and not vendor_product.product_tmpl_id:
            Product = self.env['product.product']
            candidates = Product.search([('barcode', '=', line.barcode)], limit=2) if line.barcode else Product
            if not candidates and line.code:
                candidates = Product.search([('default_code', '=', line.code)], limit=2)
            product = candidates if len(candidates) == 1 else Product
        if len(product) == 1 and product != vendor_product.product_id:
            vals['product_id'] = product.id
            vals['product_tmpl_id'] = product.product_tmpl_id.id
        return vals

    def _import_price(self, line, vendor_product):
        currency = self._find_currency(line.currency_name) if line.currency_name else \
            (vendor_product.currency_id or self.currency_id)
        Price = self.env['axv.vendor.price']
        existing = vendor_product.price_ids.filtered(
            lambda price: price.currency_id == currency and price.min_qty == line.min_qty
            and price.date_start == (line.date_start or False))[:1]
        vals = {'price': currency.round(line.price), 'date_end': line.date_end or False, 'outdated': False}
        if line.has_delay:
            vals['delay'] = line.delay
        if existing:
            existing.write(vals)
            return existing
        vals.update({'vendor_product_id': vendor_product.id, 'currency_id': currency.id, 'min_qty': line.min_qty,
                     'date_start': line.date_start or False})
        if not line.has_delay:
            vals['delay'] = int(vendor_product.delivery_days) or 1
        return Price.create(vals)

    def _import_stock(self, line, vendor_product):
        location = self.location_id
        if line.location_name:
            location = self._find_location(line.location_name)
            if not location:
                location = self.env['axv.vendor.location'].create({
                    'name': line.location_name, 'partner_id': self._vendor().id, 'company_id': self.env.company.id})
            elif not location.active:
                location.active = True
        Stock = self.env['axv.vendor.stock']
        quantity = line.quantity
        if line.uom_name:
            row_uom = self._find_uom(line.uom_name)
            if row_uom and row_uom != vendor_product.uom_id:
                quantity = row_uom._compute_quantity(quantity, vendor_product.uom_id, round=False)
        stock = Stock.search([('vendor_product_id', '=', vendor_product.id), ('location_id', '=', location.id)],
                             limit=1)
        if stock:
            stock.write({'quantity': quantity, 'outdated': False, 'update_date': fields.Datetime.now()})
            return stock
        return Stock.create({'vendor_product_id': vendor_product.id, 'location_id': location.id,
                             'quantity': quantity})

    def action_open_products(self):
        return self.partner_id.commercial_partner_id.action_axv_vendor_products()


class AxvImportLine(models.TransientModel):
    _name = 'axv.import.line'
    _description = 'Vendor Data Import Row'
    _order = 'row'

    wizard_id = fields.Many2one('axv.import.wizard', required=True, ondelete='cascade')
    import_type = fields.Selection(related='wizard_id.import_type', string='Import Kind')
    row = fields.Integer()
    selected = fields.Boolean('Import', default=True)
    status = fields.Selection([('new', 'New'), ('update', 'Update'), ('error', 'Error')])
    message = fields.Char()
    code = fields.Char('Vendor Code')
    name = fields.Char('Vendor Product')
    odoo_ref = fields.Char('Odoo Product')
    barcode = fields.Char()
    uom_name = fields.Char('Unit')
    price = fields.Float()
    currency_name = fields.Char('Currency')
    min_qty = fields.Float('Minimum Quantity')
    delay = fields.Integer('Delivery Days')
    has_delay = fields.Boolean()
    date_start = fields.Date('Valid From')
    date_end = fields.Date('Valid To')
    location_name = fields.Char('Location')
    quantity = fields.Float()
