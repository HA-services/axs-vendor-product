# AXSync Vendor Products: Technical Guide

Module `axs_vendor_product`, version 1.0.0, license OPL-1. Depends on `purchase`.

## Models

| Model | Purpose |
|---|---|
| `axv.vendor.product` | Vendor catalog product: vendor, code, name, barcode, vendor unit, link to `product.product` and/or `product.template`, currency; stored stock totals and status; mail thread |
| `axv.vendor.price` | Price line: price per vendor unit, currency, minimum quantity, dates, lead time, outdated, link to its `product.supplierinfo` |
| `axv.vendor.location` | Vendor warehouse: address, average delivery days |
| `axv.vendor.stock` | Quantity of a vendor product in a vendor location, in the vendor unit and the product unit (stored), update date, outdated |
| `axv.import.wizard`, `axv.import.line` (transient) | Spreadsheet import with preview rows |
| `product.supplierinfo` (inherited) | `axv_price_id`; write-back and unlink handling; catalog creation on create |
| `product.template`, `product.product` (inherited) | Vendor products, vendor stock lines, totals, actions |
| `res.partner` (inherited) | Counts, actions, vendor update subscription |
| `purchase.order.line` (inherited) | Vendor stock of the order vendor (computed, one query per recordset) |
| `res.company`, `res.config.settings` (inherited) | Automatic catalog, stale days, import tips |

## Price synchronisation

`axv.vendor.price._sync_supplierinfo()` creates, updates or removes one `product.supplierinfo` per price line:

- removed when the vendor product is archived, has no product template, or its unit cannot be converted to the
  product unit (`_sync_problem()`);
- otherwise written with vendor, template, variant (when the template has several variants), vendor name and code,
  price, minimum quantity, currency, dates, lead time, company and sequence;
- outdated lines get an end date of yesterday (or their start date), so Odoo's seller selection ignores them;
- on Odoo 16 to 18 the supplier info unit is the purchase unit of the product: price and minimum quantity are
  converted with `uom._compute_price` and `_compute_quantity`; on Odoo 19 and 20 the supplier info keeps the vendor
  unit (`uom_id` or `product_uom_id`).

The context key `axv_sync` marks writes coming from the catalog. Without it, a write on a linked supplier info
updates the price line (converted back to the vendor unit), and an unlink marks the line as outdated.

## Catalog creation

`axv.vendor.product._generate_from_supplierinfo(infos=None)` groups supplier infos without catalog link by vendor,
company, code, variant and template, creates vendor products and price lines, and links each existing supplier info
to its line (no duplicate). It runs in the post-init hook, from the setting button, and from
`product.supplierinfo.create` when `res.company.axv_auto_catalog` is set.

## Units

`models/tools.py`:

- `uom_compatible(a, b)`: same category up to Odoo 18, `_has_common_reference` on Odoo 19 and 20.
- `supplierinfo_uom_field(env)`: `uom_id` (20), `product_uom_id` (19) or `None` (16 to 18, related to the template).
- `product_purchase_uom(template)`: `uom_po_id` when it exists, otherwise `uom_id`.
- `binary_bytes(value)`: base64 up to 19, binary value objects on 20.

## Imports

`read_rows()` reads CSV (sniffed separator), XLSX (openpyxl when available, otherwise xlrd 1.2 on Odoo 16 and 17) and
XLS (xlrd). Rows are parsed into `axv.import.line` with status and message; numbers accept both decimal styles and are
rounded to remove float artefacts; dates accept cells and ISO or day-first text. Units are matched by exact name,
case-insensitive, among active units. Import groups rows per vendor product, matches prices by minimum quantity,
currency and start date, upserts stock per location (converting a row unit to the vendor unit), then applies the
archive and outdate options and posts summaries with the `axv_no_notify` context to avoid one message per row.

## Notifications

Subtypes on `axv.vendor.product` (created, price, stock) and on `res.partner` (opt-in vendor subscriptions).
`_notify(body, kind)` posts on the vendor product and adds, as recipients, the followers of the vendor subscribed to
the matching partner subtype. `action_axv_subscribe` adds the subtypes to the follower (or creates it).

## Security

| Group | Vendor data | Import |
|---|---|---|
| `base.group_user` | read | no |
| `purchase.group_purchase_manager` | create, write, delete | yes |

Company rules on vendor products, prices, locations and stock. Supplier infos are written with `sudo()` after the
catalog write was allowed by the access rights. Odoo 20 uses `ir.access` lines with the same rights.

## Version differences handled in the branches

| Area | 16 | 17 | 18 | 19 | 20 |
|---|---|---|---|---|---|
| List views | `tree` | `tree` | `list` | `list` | `list` |
| Visibility | `attrs` | expressions | expressions | expressions | expressions |
| Chatter | `oe_chatter` | `oe_chatter` | `<chatter/>` | `<chatter/>` | `<chatter/>` |
| Settings layout | `app_settings_block` | `app` blocks | `app` blocks | `app` blocks | `app` blocks |
| Cron | `numbercall` | `numbercall` | no | no | no |
| Post-init hook | `(cr, registry)` | `(env)` | `(env)` | `(env)` | `(env)` |
| Units | categories | categories | categories | reference units | reference units |
| Supplier info unit | product purchase unit | same | same | `product_uom_id` | `uom_id` |
| Action groups | `groups_id` | same | same | `group_ids` | `group_ids` |
| SQL constraints | `_sql_constraints` | same | same | `models.Constraint` | `models.Constraint` |
| Access rights | `ir.model.access` + rules | same | same | same | `ir.access` |
| Icons | Font Awesome | same | same | same | Material Symbols |

## Tests

`tests/test_vendor_product.py`, tag `axs_vendor_product`, 15 tests: catalog from existing vendor prices and from new
ones, price use in purchases (selection, updates, outdated, unlink, relink, archive), unit conversion and mismatch,
write-back from the product, locations and stock, product, vendor and purchase order integration, notifications and
subscriptions, XLSX price import with all options, CSV stock import with unit conversion and duplicates, templates and
file reading, linking and creating products and RFQs, access rights and company rule, constraints and stale stock,
500-row import.

    odoo-bin -d <db> -u axs_vendor_product --test-tags axs_vendor_product --stop-after-init
