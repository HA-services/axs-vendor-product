# AXSync Vendor Products: User Manual

Version 1.0.0, for Odoo 16, 17, 18, 19 and 20. Published by AXSync (https://axsync.com).

## Contents

1. Product introduction
2. Product overview
3. Main benefits
4. Complete feature list
5. Feature guide
6. AXSync exclusive enhancements
7. System requirements
8. Installation
9. Step-by-step configuration
10. User manual by role
11. Administrator guide
12. Real-world usage examples
13. Practical workflows
14. Security and permissions
15. Performance considerations
16. Troubleshooting
17. Frequently asked questions
18. Supported versions
19. Version-specific notes and limitations
20. Technical information
21. Release notes
22. Support

## 1. Product introduction

Your vendors do not use your product names. They send price lists with their own codes, quote in boxes or dozens,
and tell you by email what they have in which warehouse. AXSync Vendor Products keeps that information in Odoo, in
the vendor's own terms, and connects it to your products. Buyers see who sells a product, at which price, how much
each vendor has in stock and how long delivery takes, and purchase orders use the vendor prices without retyping
them.

## 2. Product overview

The module adds a Vendor Catalog menu to Purchase:

- **Vendor Products.** One record per product of a vendor catalog: vendor name and code, barcode, vendor unit, the
  product of yours it is bought as, prices and stock.
- **Vendor Prices.** Prices with minimum quantities, validity dates and lead times. Linked to a product, current
  prices become the vendor prices of that product, which Odoo uses in purchase orders.
- **Vendor Stock and Vendor Locations.** The stock of each vendor product in each vendor warehouse, with the
  average delivery time of the warehouse. This stock is information only: it never changes your own inventory.
- **Import Vendor Data.** Price lists and stock lists from spreadsheets, checked row by row before import.

The information appears where buyers work: on product forms, on vendor forms and on purchase order lines.

## 3. Main benefits

- Buyers match "their" products with "ours" once, and every later price list updates the right products.
- Purchase orders use current vendor prices, including quantity breaks, without double data entry.
- Buyers see which vendor can deliver now and how fast before they order.
- A whole price list or stock list is updated in minutes, with errors listed instead of half-imported files.
- Price and stock changes are notified to the people who follow them.

## 4. Complete feature list

**Vendor products**

- Vendor name, vendor code, vendor barcode, vendor page link, description, company, currency.
- Link to a product variant, or to a product template with variants as a whole; several vendor products can be
  linked to one product.
- Vendor unit, converted to the product unit when both measure the same thing (units and dozens), with a warning
  when they cannot be converted.
- Current price, stock in the vendor unit and in the product unit, stock status, fastest delivery time, last update.
- Actions: Create RFQ, Create Product, Link by Barcode or Reference, Vendor Page.
- A vendor code is unique per vendor and company.

**Vendor prices**

- Price per vendor unit, currency, minimum quantity, valid from and to, lead time, sequence.
- Outdated prices kept for history; Mark as Outdated from the list.
- Kept in step with the vendor prices of the linked product; prices and quantities converted when the product buys
  in another unit; changes made on the product form flow back to the catalog.
- Purchase Use status: used in purchases, outdated, no linked product, units do not match, archived.

**Vendor locations and stock**

- Unlimited locations per vendor, with address and average delivery time.
- One stock line per vendor product and location, with quantity, update date, note and outdated flag.
- Stock in the product unit, totals per vendor product, per product and per vendor.
- Optional nightly outdating of stock not updated for a number of days.
- Vendor stock analysis in list, pivot and graph views.

**Imports**

- Products and prices; products and stock.
- XLSX, XLS and CSV files (comma, semicolon or tab separated).
- Templates to download from the wizard and from Settings; editable import tips in Settings, shown in the wizard.
- Preview of every row with its status (new, update, error) and message; select the rows to import.
- Link to your products by the Odoo Product column (internal reference or barcode), or automatically by barcode or
  vendor code.
- Options: archive vendor products not in the file, mark previous prices or stock as outdated, create unknown
  locations, default currency, default location.
- Result summary, a note on the vendor and a notification on each updated vendor product.

**Everywhere else**

- Product form: Vendor Products button with total vendor stock, Vendor Stock tab.
- Vendor form: Vendor Products, Vendor Stock, Vendor Locations, Subscribe to Updates, Import Vendor Data buttons.
- Purchase order lines: vendor stock of the vendor of the order, highlighted when the order needs more.
- Notifications of new vendor products, price changes and stock changes.
- Catalog created from existing vendor prices at installation, and optionally from every new vendor price.

## 5. Feature guide

### 5.1 Vendor products

**What it does.** Records a product as your vendor sells it.

**Where.** Purchase > Vendor Catalog > Vendor Products, or Vendor Products on a vendor or product form.

**How to use.**

1. Click New. Enter the Vendor Product Name and the Vendor Code from the vendor's price list.
2. Choose the Vendor. Contacts of a company are replaced by the company.
3. Choose the Product it is bought as. For a product with variants that the vendor sells as one, leave Product empty
   and choose the Product Template.
4. Choose the Vendor Unit: the unit of the vendor's prices and stock, for example Dozens.
5. Add prices in the Prices tab and stock in the Stock tab.

**Result.** The vendor product shows its current price, its stock and its status. Linked to a product, its prices
are used in purchase orders.

**Example.** Brewline Supplies sells your Espresso Cup 90 ml as "BL-0090 Espresso cup 90 ml, white porcelain".

**Common problems.** "The vendor already has a product with the code": codes are unique per vendor; open the
existing vendor product (also among archived ones).

### 5.2 Vendor prices and purchase orders

**What it does.** Keeps the vendor's prices and makes Odoo use them.

**Where.** Prices tab of a vendor product; Purchase > Vendor Catalog > Vendor Prices.

**How to use.** Add a line per price break: Minimum Quantity (in the vendor unit), Price (per vendor unit),
Currency, Valid From, Valid To and Delivery Lead Time. Mark old prices as outdated instead of deleting them.

**Result.** For a linked vendor product, each current price is also a vendor price of the product (Purchase tab of
the product). Odoo picks it in purchase orders according to the vendor, the quantity and the date. The Purchase Use
column shows whether a line is used. Editing the price on the product form updates the catalog; removing it there
marks the catalog price as outdated.

**Example.** 3.05 from 1 unit and 2.75 from 12 units: an order of 130 cups is priced at 2.75.

**Common problems.** Purchase Use "Units do not match": the vendor unit cannot be converted to the product unit
(kilograms and units); change the vendor unit or the link.

### 5.3 Units of measure

Vendor quantities and prices are in the vendor unit. When the product uses another unit of the same kind, Odoo
converts: 15 dozens of stock show as 180 units, a price of 30.00 per dozen is 2.50 per unit for products that keep
vendor prices in their own unit. When the units cannot be converted, the vendor product shows a warning, its prices
are not used in purchase orders and its stock is not converted.

### 5.4 Vendor locations

**What it does.** Records the vendor's warehouses.

**Where.** Purchase > Vendor Catalog > Vendor Locations, or Vendor Locations on a vendor form.

**How.** Enter the name, the vendor, the address and the Average Delivery Time in days.

**Result.** Stock is entered per location. The vendor product shows the shortest delivery time of a location that
has stock. Vendor locations are not your warehouses and do not move stock.

### 5.5 Vendor stock

**What it does.** Shows what each vendor has, where.

**Where.** Stock tab of a vendor product; Purchase > Vendor Catalog > Vendor Stock (list, pivot, graph); Vendor
Stock tab of a product; Vendor Stock on purchase order lines.

**How.** Enter the quantity per location, or import a stock list. A new quantity sets the update date and makes the
line current again. Mark lines as outdated when the vendor says the figures are no longer correct.

**Result.** Current stock is added up per vendor product, product and vendor; outdated stock is not counted.

**Common problems.** Stock not counted: the line is outdated, or the units cannot be converted.

### 5.6 Importing price lists and stock lists

**Where.** Purchase > Vendor Catalog > Import Vendor Data, or Import Vendor Data on a vendor form.

**How.**

1. Choose Products and prices or Products and stock, the vendor and the file. Download the template from the Help
   tab if you need one.
2. Set the options: default currency or location, Create Unknown Locations, Link Products by Barcode or Reference,
   Archive Products Not in the File, Mark Previous Data as Outdated.
3. Click Check File. Every row is listed with New, Update or Error and a message.
4. Untick the rows you do not want, then click Import Selected Rows.

Price columns: Vendor Code, Vendor Product, Odoo Product, Barcode, Unit, Price, Currency, Minimum Quantity, Delivery
Days, Valid From, Valid To. Stock columns: Vendor Code, Vendor Product, Odoo Product, Barcode, Unit, Location,
Quantity. The first row holds titles; keep the order of the columns.

**Result.** A summary of rows imported, vendor products created and updated, archived and outdated data, skipped
rows and errors; a note on the vendor; a notification on every updated vendor product.

**Example.** Kettle & Co sends a new price list: Check File shows two updated cup prices, three new products and one
row with "auf Anfrage" instead of a price, which is not imported.

**Common problems.**

- "Unknown unit": the unit must exist and be active in Odoo (Inventory or Purchase settings, Units of Measure).
- "Unknown or inactive currency": activate the currency in Accounting settings.
- "Several products have the reference": make internal references unique, or use the barcode.
- A file times out on a small server: split it into several files.

### 5.7 Product linking

- In the file: the Odoo Product column (internal reference, or barcode).
- Automatically: with Link Products by Barcode or Reference, a vendor product without link is linked to the only
  product with the same barcode, or with the vendor code as internal reference.
- Later: Link by Barcode or Reference on a vendor product, or the same action on selected vendor products.
- New products: Create Product on a vendor product creates a product with its name, unit and barcode.

### 5.8 Notifications

**Where.** Subscribe to Updates on a vendor form; Follow on a vendor product.

**Result.** Subscribers of a vendor and followers of a vendor product are notified of new vendor products, price
changes, outdated prices and stock changes, in their inbox or by email according to their preferences. Imports send
one notification per vendor product instead of one per row. Click Subscribed to stop.

### 5.9 Vendor catalog from existing vendor prices

At installation, the vendor prices already set on products become vendor products and catalog prices; nothing is
duplicated. With Vendor Catalog from Product Prices (on by default), every vendor price added later on a product
also creates a vendor product. Add Existing Vendor Prices in Settings adds vendor prices created while the option
was off.

### 5.10 Purchase orders

On purchase order lines, Vendor Stock shows the current stock of the order's vendor for the product, in the product
unit. It is highlighted when the line orders more than that stock. Lines of products without vendor stock show
nothing. Create RFQ on a vendor product creates a request for quotation with its minimum quantity.

## 6. AXSync exclusive enhancements

- Quantity breaks, validity dates and lead times on catalog prices, with a Purchase Use status per line.
- Two-way sync with product vendor prices: edits on the product form update the catalog.
- Price and quantity conversion between vendor and product units.
- Vendor stock on purchase order lines, highlighted when the order exceeds it.
- Preview of every import row with its status and message, and row selection.
- XLSX, XLS and CSV files, with semicolon and comma separators and both decimal styles.
- Automatic linking by barcode or code, and Create Product and Create RFQ actions.
- Subscribe to all updates of a vendor in one click.
- Nightly outdating of old vendor stock.
- Vendor stock analysis in pivot and graph views.

## 7. System requirements

- Odoo 16, 17, 18, 19 or 20.
- The Purchase app (installed automatically).
- Spreadsheet imports use the libraries delivered with Odoo (openpyxl or xlrd for XLSX, xlrd for XLS).

## 8. Installation

1. Copy the `axs_vendor_product` folder into your addons path (Odoo.sh: commit it to your repository).
2. Restart Odoo, enable developer mode, open Apps and click Update Apps List.
3. Search for "AXSync Vendor Products" and click Install.

Vendor Catalog appears in the Purchase menu. Vendor prices already set on products are added to the catalog.

## 9. Step-by-step configuration

1. Purchase > Configuration > Settings, Vendor Catalog: keep Vendor Catalog from Product Prices on, and set Outdate
   Old Vendor Stock if vendors update their stock regularly (for example 14 days).
2. Adapt the Price Import Tips and Stock Import Tips to your own instructions.
3. Create the vendor locations of your main vendors with their delivery times.
4. Download the templates, send them to your vendors or fill them from their price lists, and import.
5. Ask buyers to subscribe to the vendors they manage.

## 10. User manual by role

**Purchase users.** See vendor products, prices, stock and locations; see vendor stock on products and orders;
create RFQs from vendor products; follow vendor products and subscribe to vendors.

**Purchase managers (Purchase Administrator).** Everything above, plus creating, editing, archiving and importing
vendor products, prices, locations and stock, linking and creating products, and the settings.

**Other internal users.** Can read vendor data where they can open the screens (for example the product form).

## 11. Administrator guide

- Rights follow the Purchase rights: Purchase / User reads, Purchase / Administrator maintains.
- Multi-company: vendor products, prices, locations and stock have a company and are visible in the allowed
  companies; leave the company empty to share them.
- The nightly action "Vendor Products: outdate old vendor stock" runs when a company has a number of days set.
- Uninstalling removes the catalog, prices, locations and stock. Vendor prices created on products by the catalog
  stay on the products as ordinary vendor prices.

## 12. Real-world usage examples

- **Coffee equipment distributor.** Two vendors sell the same espresso cup with different codes and price breaks;
  buyers compare them on the product and order from the one with stock in a nearby warehouse.
- **Drop shipping.** Customer orders are shipped by the vendor; vendor stock shows which vendor can ship today.
- **Weekly stock lists.** A vendor emails a stock list every Monday; one import with Mark Previous Data as Outdated
  keeps only current figures.
- **Annual price list.** A new price list with Valid From 1 January is imported in December; old prices are marked
  outdated with the option, and orders switch prices on the date.

## 13. Practical workflows

**Take over a new vendor catalog.**

1. Import the price list with Link Products by Barcode or Reference.
2. Filter Not Linked vendor products, link the rest with Link by Barcode or Reference or by hand, or use Create
   Product.

**Update stock from a vendor list.**

1. Import Vendor Data on the vendor, Products and stock, the file, Mark Previous Data as Outdated.
2. Check File, Import Selected Rows.

**Order from the vendor with stock.**

1. Open the product, Vendor Stock tab: see stock and delivery days per vendor location.
2. Open the vendor product of the chosen vendor and click Create RFQ, or create the order and check Vendor Stock on
   the line.

## 14. Security and permissions

- Reading vendor data: internal users; the Vendor Catalog menu: Purchase users.
- Creating, editing, archiving, importing: Purchase Administrator, checked on the server.
- Company rules on vendor products, prices, locations and stock.
- Product vendor prices created by the catalog are written by the server for managers who changed the catalog.
- Import files are only read; nothing in them is executed.

## 15. Performance considerations

- Catalog prices and product vendor prices are kept in step line by line when they change; reading vendor data does
  not recompute anything heavy.
- Stock totals are stored and recomputed only when stock changes.
- Purchase order lines read vendor stock with one query for all lines of the order.
- Server tests import 500 rows and create 500 vendor products with prices in one run; very large files can be split
  if the server time-out is short.

## 16. Troubleshooting

| Problem | Solution |
|---|---|
| The price is not used in purchase orders | Check Purchase Use on the price line: link a product, match the units, restore an outdated price, or reactivate the vendor product. |
| The order uses another price | Odoo chooses among the valid vendor prices by quantity, date and price. Check minimum quantities and dates. |
| Stock shows 0 in the product unit | The units cannot be converted; see the warning on the vendor product. |
| Stock disappeared from totals | It was marked outdated, by hand, by an import option or by the nightly rule. |
| Import row "Unknown unit" | The unit name must match an active unit, for example Units or Dozens. |
| Import row "not a valid number or date" | Use number and date cells, or write dates as 2026-12-31. |
| New vendor prices on products do not appear in the catalog | Turn on Vendor Catalog from Product Prices, then Add Existing Vendor Prices. |
| No notifications | Subscribe to the vendor or follow the vendor product; check your notification preferences. |

## 17. Frequently asked questions

**Does vendor stock change my inventory?** No. Vendor stock is information about the vendor's warehouses and never
creates stock moves.

**Can one product have several vendor products?** Yes, from the same or different vendors.

**Can one vendor product be linked to a product with variants?** Yes: link it to a variant, or to the product
template when the vendor sells all variants as one.

**Do purchase orders use the catalog prices?** Yes, current prices of linked vendor products are vendor prices of the
product, used by Odoo in orders.

**What happens with prices I already had on products?** They become the first catalog at installation, without
duplicates.

**Can I import from Excel?** Yes: XLSX and XLS, and CSV files.

**Can I import only part of a file?** Yes, untick rows in the preview.

**What does Archive Products Not in the File do?** It archives the vendor's other vendor products: the file becomes
the complete catalog. Archived vendor products are no longer used in orders.

**What does Mark Previous Data as Outdated do?** For prices, earlier prices of the vendor that are not in the file are
outdated. For stock, quantities of the vendor that are not in the file are outdated.

**Can vendors update their data themselves?** Not in this module: vendor data is maintained by your purchase team and
by imports of the files vendors send.

**Can I be told when a vendor changes prices?** Yes: Subscribe to Updates on the vendor.

**Does it work with several companies?** Yes, with company rules; vendor data without company is shared.

**Which units work together?** Units of the same kind, such as units and dozens, or kilograms and grams.

## 18. Supported versions

| Odoo version | Supported |
|---|---|
| 16.0 | Yes |
| 17.0 | Yes |
| 18.0 | Yes |
| 19.0 | Yes |
| 20.0 | Yes |

Each version has its own branch and package.

## 19. Version-specific notes and limitations

- On Odoo 16 to 18, vendor prices of products are kept in the purchase unit of the product: catalog prices in
  another unit are converted. On Odoo 19 and 20, vendor prices keep the vendor unit.
- On Odoo 19 and 20, some units such as Dozens are archived by default: activate them to use them in imports.
- On Odoo 20, vendor price selection returns the price with its computed values; the module follows each
  version's own rules for choosing a vendor price.
- The screens follow each version's own layout.
- Not included: a vendor portal where vendors edit their own data, and automatic downloads of vendor files.

## 20. Technical information

See `TECHNICAL.md` for the models, the price synchronisation, imports, security, version differences and tests.

## 21. Release notes

**1.0.0 (29 December 2026).** First release for Odoo 16 to 20.

## 22. Support

AXSync provides support for installation, configuration questions and defects.

- Email: hunain@axsync.com
- Website: https://axsync.com

Please include your Odoo version and, for imports, the file (or a few rows of it) and the message shown.
