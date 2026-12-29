from odoo import fields, models

PRICE_TIPS = """<ul>
<li>Keep the order of the columns. You may change the titles in the first row and the example rows.</li>
<li>Vendor Code or Vendor Product identifies the product of this vendor. A product found by its code is updated.</li>
<li>Odoo Product links the vendor product to your product: an internal reference or a barcode.</li>
<li>Units and currencies must exist and be active in Odoo, for example Units or USD.</li>
<li>Dates use the date format of the cell, or the form 2026-12-31.</li>
</ul>"""
STOCK_TIPS = """<ul>
<li>Keep the order of the columns. You may change the titles in the first row and the example rows.</li>
<li>Location is the name of the vendor warehouse. Unknown locations are created when the option is set.</li>
<li>Quantity is in the vendor unit of the row, or in the unit of the vendor product when the unit is empty.</li>
<li>Mark previous stock as outdated to keep only the quantities of this file.</li>
</ul>"""


class ResCompany(models.Model):
    _inherit = 'res.company'

    axv_auto_catalog = fields.Boolean('Vendor Catalog from Product Prices', default=True,
                                      help='Every vendor price added to a product also creates a vendor product.')
    axv_stale_days = fields.Integer('Outdate Vendor Stock After (days)', default=0,
                                    help='Stock not updated for this number of days is marked as outdated every '
                                         'night. 0 keeps stock until it is updated.')
    axv_price_tips = fields.Html('Price Import Tips', default=PRICE_TIPS, translate=True)
    axv_stock_tips = fields.Html('Stock Import Tips', default=STOCK_TIPS, translate=True)
