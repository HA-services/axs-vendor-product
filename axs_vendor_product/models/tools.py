"""Helpers that behave the same way on every supported Odoo version."""
import base64


def binary_bytes(value):
    """Raw bytes of a binary field value: base64 up to Odoo 19, a binary value object on Odoo 20."""
    if not value:
        return b''
    if hasattr(value, 'content'):
        return value.content
    return base64.b64decode(value)


def uom_compatible(uom, other):
    """True when quantities can be converted between the two units."""
    if not uom or not other:
        return False
    if uom == other:
        return True
    if hasattr(uom, '_has_common_reference'):  # Odoo 19 and later: unit trees instead of categories
        return uom._has_common_reference(other)
    return uom.category_id == other.category_id


def supplierinfo_uom_field(env):
    """Name of the editable unit field of vendor prices, or None when the unit follows the product."""
    fields = env['product.supplierinfo']._fields
    for name in ('uom_id', 'product_uom_id'):
        if name in fields and not fields[name].related:
            return name
    return None


def product_purchase_uom(template):
    """Unit in which vendor prices of a product are expressed when they follow the product."""
    if 'uom_po_id' in template._fields and template.uom_po_id:
        return template.uom_po_id
    return template.uom_id
