def post_init_hook(cr, registry):
    from odoo import SUPERUSER_ID, api
    env = api.Environment(cr, SUPERUSER_ID, {})
    """Build the vendor catalog from the vendor prices already set on products."""
    env['axv.vendor.product']._generate_from_supplierinfo()
