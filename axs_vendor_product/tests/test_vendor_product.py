import base64
import datetime
import io
from time import perf_counter

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger

from ..models.tools import supplierinfo_uom_field, uom_compatible


@tagged('post_install', '-at_install', 'axs_vendor_product')
class VendorCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.env.company.axv_auto_catalog = False
        cls.units = cls.env.ref('uom.product_uom_unit')
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.dozen.active = True  # archived by default on recent versions; imports accept active units only
        cls.kg = cls.env.ref('uom.product_uom_kgm')
        cls.vendor = cls.env['res.partner'].create({'name': 'Brewline Supplies', 'is_company': True})
        cls.vendor2 = cls.env['res.partner'].create({'name': 'Kettle & Co', 'is_company': True})
        cls.product = cls._product('Espresso Cup 90 ml', 'CUP-90', '5012345678900')
        cls.product2 = cls._product('Milk Jug 350 ml', 'JUG-350', '5012345678917')
        cls.VP = cls.env['axv.vendor.product']
        cls.today = fields.Date.context_today(cls.env['axv.vendor.price'])

    @classmethod
    def _product(cls, name, code, barcode=False, uom=None):
        uom = uom or cls.env.ref('uom.product_uom_unit')
        vals = {'name': name, 'default_code': code, 'barcode': barcode, 'uom_id': uom.id, 'purchase_ok': True}
        if 'uom_po_id' in cls.env['product.template']._fields:
            vals['uom_po_id'] = uom.id
        return cls.env['product.product'].create(vals)

    def _vp(self, **vals):
        return self.VP.create(dict({'name': 'Cup 90', 'code': 'BL-090', 'partner_id': self.vendor.id}, **vals))

    def _seller(self, product, quantity=5):
        found = product._select_seller(partner_id=self.vendor, quantity=quantity, date=self.today,
                                       uom_id=product.uom_id)
        if isinstance(found, dict):  # Odoo 20 returns the vendor price with its computed values
            found = found.get('supplierinfo') or self.env['product.supplierinfo']
        return found

    def _unit_price(self, info, product):
        """Price per product unit and minimum quantity in product units of a vendor price."""
        field = supplierinfo_uom_field(self.env)
        uom = info[field] if field else (info.product_tmpl_id.uom_po_id
                                         if 'uom_po_id' in info.product_tmpl_id._fields else info.product_tmpl_id.uom_id)
        return (uom._compute_price(info.price, product.uom_id),
                uom._compute_quantity(info.min_qty, product.uom_id, round=False))

    def _xlsx(self, rows):
        import xlsxwriter
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = book.add_worksheet()
        date = book.add_format({'num_format': 'yyyy-mm-dd'})
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if isinstance(value, datetime.date):
                    sheet.write_datetime(r, c, datetime.datetime(value.year, value.month, value.day), date)
                elif value is not None:
                    sheet.write(r, c, value)
        book.close()
        return base64.b64encode(output.getvalue()).decode()


class TestCatalog(VendorCase):

    def test_01_catalog_from_existing_vendor_prices(self):
        info = self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id, 'product_tmpl_id': self.product.product_tmpl_id.id, 'price': 4.2,
            'min_qty': 10, 'product_code': 'BL-090', 'product_name': 'Cup 90 ml white', 'delay': 6})
        info2 = self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id, 'product_tmpl_id': self.product.product_tmpl_id.id, 'price': 3.9,
            'min_qty': 100, 'product_code': 'BL-090'})
        created = self.VP._generate_from_supplierinfo()
        vendor_product = created.filtered(lambda p: p.partner_id == self.vendor)
        self.assertEqual(len(vendor_product), 1, 'two price breaks of one vendor code are one vendor product')
        self.assertEqual((vendor_product.code, vendor_product.name, vendor_product.product_id),
                         ('BL-090', 'Cup 90 ml white', self.product))
        self.assertEqual(sorted(vendor_product.price_ids.mapped('min_qty')), [10, 100])
        self.assertEqual((info | info2).axv_price_id, vendor_product.price_ids, 'existing prices are adopted')
        self.assertEqual(self.env['product.supplierinfo'].search_count(
            [('product_tmpl_id', '=', self.product.product_tmpl_id.id)]), 2, 'no duplicate vendor prices')
        self.assertFalse(self.VP._generate_from_supplierinfo(), 'running it again creates nothing')
        self.assertEqual(vendor_product.current_price, 4.2)

    def test_02_new_vendor_price_on_product_creates_vendor_product(self):
        self.env.company.axv_auto_catalog = True
        self.env['product.supplierinfo'].create({
            'partner_id': self.vendor2.id, 'product_tmpl_id': self.product2.product_tmpl_id.id, 'price': 7.5})
        vendor_product = self.VP.search([('partner_id', '=', self.vendor2.id)])
        self.assertEqual(vendor_product.product_id, self.product2)
        self.assertEqual(vendor_product.name, self.product2.display_name)

    def test_03_prices_used_in_purchases(self):
        vendor_product = self._vp(product_id=self.product.id)
        line = self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 4.0,
                                                    'min_qty': 1, 'delay': 3})
        info = line.supplierinfo_id
        self.assertTrue(info)
        self.assertEqual((info.partner_id, info.product_tmpl_id, info.price, info.product_code, info.product_name,
                          info.delay), (self.vendor, self.product.product_tmpl_id, 4.0, 'BL-090', 'Cup 90', 3))
        self.assertEqual(self._seller(self.product), info)
        self.assertEqual(line.sync_state, 'synced')
        line.price = 3.6
        self.assertEqual(info.price, 3.6)
        vendor_product.write({'name': 'Cup 90 ml', 'code': 'BL-090A'})
        self.assertEqual((info.product_name, info.product_code), ('Cup 90 ml', 'BL-090A'))
        line.action_mark_outdated()
        self.assertEqual(line.sync_state, 'outdated')
        self.assertLess(info.date_end, self.today)
        self.assertFalse(self._seller(self.product), 'outdated prices are not used')
        line.action_restore()
        self.assertFalse(info.date_end)
        vendor_product.product_id = False
        vendor_product.product_tmpl_id = False
        self.assertFalse(info.exists(), 'an unlinked vendor product has no product vendor price')
        self.assertEqual(line.sync_state, 'no_product')
        vendor_product.product_id = self.product2
        self.assertEqual(line.supplierinfo_id.product_tmpl_id, self.product2.product_tmpl_id)
        vendor_product.active = False
        self.assertFalse(line.supplierinfo_id, 'archived vendor products are not used')
        vendor_product.active = True
        info = line.supplierinfo_id
        line.unlink()
        self.assertFalse(info.exists())

    def test_04_units_conversion_and_mismatch(self):
        vendor_product = self._vp(product_id=self.product.id, uom_id=self.dozen.id)
        line = self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 48.0,
                                                    'min_qty': 2})
        unit_price, min_units = self._unit_price(line.supplierinfo_id, self.product)
        self.assertAlmostEqual(unit_price, 4.0)
        self.assertAlmostEqual(min_units, 24)
        location = self.env['axv.vendor.location'].create({'name': 'Main warehouse', 'partner_id': self.vendor.id})
        stock = self.env['axv.vendor.stock'].create({'vendor_product_id': vendor_product.id,
                                                     'location_id': location.id, 'quantity': 3})
        self.assertEqual(stock.product_qty, 36)
        self.assertEqual(vendor_product.stock_product_qty, 36)
        self.assertFalse(vendor_product.uom_warning)
        vendor_product.uom_id = self.kg
        self.assertTrue(vendor_product.uom_warning)
        self.assertEqual(line.sync_state, 'uom')
        self.assertFalse(line.supplierinfo_id, 'prices in units that cannot be converted are not used')
        self.assertEqual(stock.product_qty, 0)
        self.assertTrue(uom_compatible(self.units, self.dozen))
        self.assertFalse(uom_compatible(self.units, self.kg))

    def test_05_changes_on_the_product_update_the_catalog(self):
        vendor_product = self._vp(product_id=self.product.id, uom_id=self.dozen.id)
        line = self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 48.0,
                                                    'min_qty': 1})
        info = line.supplierinfo_id
        unit_field = supplierinfo_uom_field(self.env)
        new_price = 54.0 if unit_field else 4.5  # per dozen when the price keeps its unit, per unit otherwise
        info.write({'price': new_price, 'delay': 9})
        self.assertAlmostEqual(line.price, 54.0, msg='converted back to the vendor unit')
        self.assertEqual(line.delay, 9)
        info.unlink()
        self.assertTrue(line.outdated, 'a price removed from the product is kept as outdated history')

    def test_06_locations_and_stock(self):
        vendor_product = self._vp(product_id=self.product.id)
        main = self.env['axv.vendor.location'].create({'name': 'Main', 'partner_id': self.vendor.id,
                                                       'delivery_days': 4})
        port = self.env['axv.vendor.location'].create({'name': 'Port', 'partner_id': self.vendor.id,
                                                       'delivery_days': 9})
        other = self.env['axv.vendor.location'].create({'name': 'Elsewhere', 'partner_id': self.vendor2.id})
        self.assertEqual(vendor_product.stock_state, 'unknown')
        Stock = self.env['axv.vendor.stock']
        a = Stock.create({'vendor_product_id': vendor_product.id, 'location_id': main.id, 'quantity': 0})
        self.assertEqual(vendor_product.stock_state, 'out')
        b = Stock.create({'vendor_product_id': vendor_product.id, 'location_id': port.id, 'quantity': 40})
        self.assertEqual((vendor_product.stock_qty, vendor_product.stock_state, vendor_product.delivery_days),
                         (40, 'available', 9))
        a.quantity = 15
        self.assertEqual(vendor_product.delivery_days, 4, 'the fastest location with stock')
        self.assertEqual(vendor_product.stock_qty, 55)
        b.action_mark_outdated()
        self.assertEqual(vendor_product.stock_qty, 15, 'outdated stock is not counted')
        b.quantity = 20
        self.assertFalse(b.outdated, 'a new quantity is current again')
        self.assertEqual(main.stock_count, 1)
        self.assertEqual(self.product.product_tmpl_id.axv_vendor_qty, 35)
        with self.assertRaises(ValidationError):
            Stock.create({'vendor_product_id': vendor_product.id, 'location_id': other.id, 'quantity': 1})
        with self.assertRaises(ValidationError):
            a.quantity = -1
        with self.assertRaises(Exception), self.cr.savepoint(), mute_logger('odoo.sql_db'):
            Stock.create({'vendor_product_id': vendor_product.id, 'location_id': main.id, 'quantity': 1})

    def test_07_product_partner_and_purchase_order(self):
        vendor_product = self._vp(product_id=self.product.id)
        self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 4.0})
        location = self.env['axv.vendor.location'].create({'name': 'Main', 'partner_id': self.vendor.id})
        self.env['axv.vendor.stock'].create({'vendor_product_id': vendor_product.id, 'location_id': location.id,
                                             'quantity': 30})
        template = self.product.product_tmpl_id
        self.assertEqual((template.axv_vendor_product_count, template.axv_vendor_qty), (1, 30))
        self.assertEqual(template.action_axv_vendor_products()['domain'], [('product_tmpl_id', '=', template.id)])
        self.assertEqual(self.product.action_axv_vendor_products()['domain'], [('product_tmpl_id', '=', template.id)])
        self.assertEqual((self.vendor.axv_vendor_product_count, self.vendor.axv_location_count), (1, 1))
        contact = self.env['res.partner'].create({'name': 'Ann Buyer', 'parent_id': self.vendor.id})
        self.assertEqual(contact.action_axv_vendor_products()['domain'], [('partner_id', '=', self.vendor.id)])
        self.assertEqual(self.vendor.action_axv_stock()['res_model'], 'axv.vendor.stock')
        order = self.env['purchase.order'].create({'partner_id': contact.id, 'order_line': [
            (0, 0, {'product_id': self.product.id, 'product_qty': 50}),
            (0, 0, {'product_id': self.product2.id, 'product_qty': 5})]})
        line, other = order.order_line
        self.assertEqual((line.axv_vendor_known, line.axv_vendor_qty, line.axv_short), (True, 30, True))
        self.assertAlmostEqual(line.price_unit, 4.0, msg='the catalog price is the vendor price of the order')
        self.assertFalse(other.axv_vendor_known)
        line.product_qty = 20
        self.assertFalse(line.axv_short)

    def test_08_notifications_for_subscribers(self):
        buyer = new_test_user(self.env, 'vp_buyer', groups='base.group_user,purchase.group_purchase_manager',
                              email='buyer@example.com')
        self.vendor.with_user(buyer).action_axv_subscribe()
        self.assertTrue(self.vendor.with_user(buyer).axv_subscribed)
        vendor_product = self.VP.create({'name': 'New Mug', 'code': 'BL-MUG', 'partner_id': self.vendor.id})
        created = vendor_product.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref('axs_vendor_product.mt_vendor_product_created'))
        self.assertIn(buyer.partner_id, created.partner_ids)
        line = self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 2.0})
        line.price = 2.4
        price_messages = vendor_product.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref('axs_vendor_product.mt_vendor_product_price'))
        self.assertEqual(len(price_messages), 2)
        self.assertIn(buyer.partner_id, price_messages[0].partner_ids)
        self.assertIn('2.40', price_messages[0].body)
        location = self.env['axv.vendor.location'].create({'name': 'Main', 'partner_id': self.vendor.id})
        stock = self.env['axv.vendor.stock'].create({'vendor_product_id': vendor_product.id,
                                                     'location_id': location.id, 'quantity': 8})
        stock.quantity = 3
        stock_messages = vendor_product.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref('axs_vendor_product.mt_vendor_product_stock'))
        self.assertEqual(len(stock_messages), 2)
        self.assertIn(buyer.partner_id, stock_messages[0].partner_ids)
        self.vendor.with_user(buyer).action_axv_unsubscribe()
        self.vendor.invalidate_recordset()
        self.assertFalse(self.vendor.with_user(buyer).axv_subscribed)
        self.vendor.with_user(buyer).action_axv_subscribe()
        self.vendor.invalidate_recordset()
        self.assertTrue(self.vendor.with_user(buyer).axv_subscribed, 'subscribing again works for an existing follower')
        self.vendor.with_user(buyer).action_axv_unsubscribe()
        stock.quantity = 1
        last = vendor_product.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref('axs_vendor_product.mt_vendor_product_stock'))[0]
        self.assertNotIn(buyer.partner_id, last.partner_ids)

    def test_09_import_prices_from_xlsx(self):
        old = self._vp(code='BL-OLD', name='Old saucer')
        old_price = self.env['axv.vendor.price'].create({'vendor_product_id': old.id, 'price': 1.0})
        existing = self._vp(product_id=self.product.id)
        existing_line = self.env['axv.vendor.price'].create({'vendor_product_id': existing.id, 'price': 4.0,
                                                             'min_qty': 1})
        currency = self.env.company.currency_id.name
        rows = [['Code', 'Name', 'Odoo', 'Barcode', 'Unit', 'Price', 'Currency', 'Min', 'Days', 'From', 'To'],
                ['BL-090', 'Cup 90 ml', None, None, None, 3.8, currency, 1, 4, None, None],
                ['BL-090', 'Cup 90 ml', None, None, None, 3.5, currency, 100, 4, None, None],
                ['BL-350', 'Jug 350', 'JUG-350', None, 'Units', '12,50', currency, 1, None,
                 datetime.date(2027, 1, 1), datetime.date(2027, 12, 31)],
                ['BL-UNK', 'Lid', None, '5012345678900', 'Units', 0.9, currency, 1, None, None, None],
                ['BL-BAD', 'Bad row', None, None, None, 'abc', 'XYZ', None, None, None, None],
                [None, None, None, None, None, None, None, None, None, None, None]]
        wizard = self.env['axv.import.wizard'].create({
            'import_type': 'price', 'partner_id': self.vendor.id, 'file': self._xlsx(rows), 'filename': 'prices.xlsx',
            'outdate_previous': True, 'archive_previous': True})
        wizard.action_parse()
        self.assertEqual(wizard.state, 'preview')
        self.assertEqual(wizard.line_ids.mapped('status'), ['update', 'update', 'new', 'new', 'error'])
        self.assertIn('abc', wizard.line_ids[-1].message)
        self.assertEqual(wizard.error_count, 1)
        wizard.line_ids.filtered(lambda line: line.code == 'BL-UNK').selected = False
        wizard.action_import()
        self.assertEqual(wizard.state, 'done')
        self.assertIn('Rows imported', wizard.result)
        self.assertAlmostEqual(existing_line.price, 3.8, msg='the price with the same minimum quantity is updated')
        self.assertEqual(sorted(existing.price_ids.mapped('min_qty')), [1, 100])
        jug = self.VP.search([('code', '=', 'BL-350')])
        self.assertEqual(jug.product_id, self.product2, 'linked by the Odoo Product column')
        self.assertEqual((jug.price_ids.price, jug.price_ids.date_end), (12.5, datetime.date(2027, 12, 31)))
        self.assertFalse(self.VP.search([('code', 'in', ['BL-UNK', 'BL-BAD'])]), 'unselected and error rows skipped')
        self.assertTrue(old_price.outdated, 'prices not in the file are outdated')
        self.assertFalse(old.active, 'products not in the file are archived')
        self.assertIn('Vendor data import', self.vendor.message_ids[0].body)
        with self.assertRaises(UserError):
            self.env['axv.import.wizard'].create({'partner_id': self.vendor.id}).action_parse()

    def test_10_import_stock_from_csv(self):
        vendor_product = self._vp(product_id=self.product.id, uom_id=self.units.id)
        main = self.env['axv.vendor.location'].create({'name': 'Main warehouse', 'partner_id': self.vendor.id})
        earlier = self.env['axv.vendor.stock'].create({'vendor_product_id': vendor_product.id,
                                                       'location_id': main.id, 'quantity': 5})
        other = self._vp(code='BL-777', name='Tray')
        tray_stock = self.env['axv.vendor.stock'].create({'vendor_product_id': other.id, 'location_id': main.id,
                                                          'quantity': 9})
        content = ('Vendor Code;Vendor Product;Odoo Product;Barcode;Unit;Location;Quantity\n'
                   'BL-090;Cup 90;;;;Main warehouse;120\n'
                   'BL-090;Cup 90;;;%s;Port depot;4\n' % self.dozen.name +
                   'BL-090;Cup 90;;;;port depot;7\n'
                   'BL-200;Saucer;;5012345678917;;;30\n')
        wizard = self.env['axv.import.wizard'].create({
            'import_type': 'stock', 'partner_id': self.vendor.id, 'location_id': main.id, 'outdate_previous': True,
            'file': base64.b64encode(content.encode()).decode(), 'filename': 'stock.csv'})
        wizard.action_parse()
        self.assertEqual(wizard.line_ids.mapped('status'), ['update', 'update', 'error', 'new'])
        self.assertIn('row 3', wizard.line_ids[2].message)
        wizard.action_import()
        self.assertEqual(earlier.quantity, 120)
        port = self.env['axv.vendor.location'].search([('partner_id', '=', self.vendor.id), ('name', '=', 'Port depot')])
        self.assertTrue(port, 'unknown locations are created')
        port_stock = vendor_product.stock_ids.filtered(lambda s: s.location_id == port)
        self.assertEqual(port_stock.quantity, 48, 'row unit converted to the vendor unit')
        saucer = self.VP.search([('code', '=', 'BL-200')])
        self.assertEqual(saucer.product_id, self.product2, 'linked by barcode')
        self.assertEqual(saucer.stock_ids.location_id, main, 'rows without location use the default location')
        self.assertTrue(tray_stock.outdated, 'stock not in the file is outdated')
        self.assertTrue(other.active)

    def test_11_templates_and_file_reading(self):
        from ..wizard.import_wizard import COLUMNS, read_rows
        Wizard = self.env['axv.import.wizard']
        for kind in ('price', 'stock'):
            rows = read_rows(Wizard, Wizard._template_content(kind), 'template.xlsx')
            self.assertEqual(list(rows[0][:len(COLUMNS[kind])]), COLUMNS[kind])
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[1][0], 'VC-1001')
        action = Wizard._template_action('stock')
        self.assertTrue(action['url'].startswith('/web/content/'))
        with self.assertRaises(UserError):
            read_rows(Wizard, b'data', 'catalog.pdf')
        settings = self.env['res.config.settings'].create({})
        self.assertIn('/web/content/', settings.action_axv_price_template()['url'])
        self.assertIn('Keep the order', self.env.company.axv_price_tips)
        wizard = Wizard.create({'partner_id': self.vendor.id, 'import_type': 'stock'})
        self.assertEqual(wizard.tips, self.env.company.axv_stock_tips)

    def test_12_link_create_product_and_rfq(self):
        by_barcode = self._vp(code='BL-1', barcode='5012345678917')
        by_code = self._vp(code='CUP-90', name='Cup by code')
        nothing = self._vp(code='BL-3', name='Unknown')
        result = (by_barcode | by_code | nothing).action_link_products()
        self.assertEqual(result['params']['type'], 'success')
        self.assertEqual((by_barcode.product_id, by_code.product_id, nothing.product_id),
                         (self.product2, self.product, self.env['product.product']))
        action = nothing.action_create_product()
        self.assertEqual(nothing.product_tmpl_id.id, action['res_id'])
        self.assertEqual(nothing.product_id.name, 'Unknown')
        with self.assertRaises(UserError):
            nothing.action_create_product()
        self.env['axv.vendor.price'].create({'vendor_product_id': by_code.id, 'price': 4.4, 'min_qty': 24})
        rfq = self.env['purchase.order'].browse(by_code.action_create_rfq()['res_id'])
        self.assertEqual((rfq.partner_id, rfq.order_line.product_id, rfq.order_line.product_qty),
                         (self.vendor, self.product, 24))
        self.assertAlmostEqual(rfq.order_line.price_unit, 4.4)
        with self.assertRaises(UserError):
            self._vp(code='BL-9').action_create_rfq()

    def test_13_access_rights_and_companies(self):
        user = new_test_user(self.env, 'vp_user', groups='base.group_user,purchase.group_purchase_user')
        manager = new_test_user(self.env, 'vp_manager', groups='base.group_user,purchase.group_purchase_manager')
        vendor_product = self._vp(product_id=self.product.id)
        self.assertEqual(vendor_product.with_user(user).name, 'Cup 90')
        with self.assertRaises(AccessError):
            vendor_product.with_user(user).write({'name': 'Changed'})
        with self.assertRaises(AccessError):
            self.VP.with_user(user).create({'name': 'X', 'partner_id': self.vendor.id})
        with self.assertRaises(AccessError):
            self.env['axv.import.wizard'].with_user(user).create({'partner_id': self.vendor.id})
        line = self.env['axv.vendor.price'].with_user(manager).create({'vendor_product_id': vendor_product.id,
                                                                       'price': 5.0})
        self.assertTrue(line.supplierinfo_id, 'a purchase manager can maintain prices')
        other_company = self.env['res.company'].create({'name': 'Second Roastery'})
        vendor_product.company_id = other_company
        self.assertNotIn(vendor_product, self.VP.with_user(user).search([]))

    def test_14_constraints_and_stale_stock(self):
        self._vp()
        with self.assertRaises(ValidationError):
            self._vp(name='Duplicate code')
        self._vp(partner_id=self.vendor2.id)  # the same code at another vendor is allowed
        with self.assertRaises(ValidationError):
            self._vp(code='BL-T', product_id=self.product.id, product_tmpl_id=self.product2.product_tmpl_id.id)
        vendor_product = self._vp(code='BL-S')
        with self.assertRaises(ValidationError):
            self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': -1})
        with self.assertRaises(ValidationError):
            self.env['axv.vendor.price'].create({'vendor_product_id': vendor_product.id, 'price': 1,
                                                 'date_start': '2027-02-01', 'date_end': '2027-01-01'})
        location = self.env['axv.vendor.location'].create({'name': 'Main', 'partner_id': self.vendor.id})
        stock = self.env['axv.vendor.stock'].create({'vendor_product_id': vendor_product.id, 'location_id': location.id,
                                                     'quantity': 4})
        stock.with_context(axv_no_notify=True).write({'update_date': fields.Datetime.now() - datetime.timedelta(days=40)})
        self.env['axv.vendor.stock']._cron_outdate_stale()
        self.assertFalse(stock.outdated, 'off by default')
        self.env.company.axv_stale_days = 30
        self.env['axv.vendor.stock']._cron_outdate_stale()
        self.assertTrue(stock.outdated)

    def test_15_many_rows(self):
        rows = [['Code', 'Name', 'Odoo', 'Barcode', 'Unit', 'Price', 'Currency', 'Min', 'Days', 'From', 'To']]
        rows += [['BL-%04d' % i, 'Item %s' % i, None, None, None, 1 + i % 20, None, 1, 3, None, None]
                 for i in range(500)]
        wizard = self.env['axv.import.wizard'].create({
            'import_type': 'price', 'partner_id': self.vendor.id, 'file': self._xlsx(rows), 'filename': 'big.xlsx'})
        start = perf_counter()
        wizard.action_parse()
        wizard.action_import()
        elapsed = perf_counter() - start
        self.assertEqual(self.VP.search_count([('partner_id', '=', self.vendor.id)]), 500)
        self.assertEqual(self.env['axv.vendor.price'].search_count([('partner_id', '=', self.vendor.id)]), 500)
        self.assertLess(elapsed, 120)
