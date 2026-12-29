def post_init_hook(env):
    """Build the vendor catalog from the vendor prices already set on products."""
    env['axv.vendor.product']._generate_from_supplierinfo()
