from odoo import _, api, fields, models

SUBTYPES = ('created', 'price', 'stock')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    axv_vendor_product_ids = fields.One2many('axv.vendor.product', 'partner_id', string='Vendor Products')
    axv_location_ids = fields.One2many('axv.vendor.location', 'partner_id', string='Vendor Locations')
    axv_vendor_product_count = fields.Integer('Vendor Product Count', compute='_compute_axv_counts')
    axv_location_count = fields.Integer('Vendor Location Count', compute='_compute_axv_counts')
    axv_subscribed = fields.Boolean('Subscribed to Vendor Updates', compute='_compute_axv_subscribed')

    @api.depends('axv_vendor_product_ids', 'axv_location_ids')
    def _compute_axv_counts(self):
        for partner in self:
            partner.axv_vendor_product_count = len(partner.axv_vendor_product_ids)
            partner.axv_location_count = len(partner.axv_location_ids)

    def _axv_subtypes(self):
        return self.env['mail.message.subtype'].browse([
            self.env.ref('axs_vendor_product.mt_partner_vendor_%s' % kind).id for kind in SUBTYPES])

    @api.depends_context('uid')
    def _compute_axv_subscribed(self):
        subtypes = self._axv_subtypes()
        me = self.env.user.partner_id
        for partner in self:
            follower = partner.sudo().message_follower_ids.filtered(lambda f: f.partner_id == me)
            partner.axv_subscribed = bool(follower and subtypes & follower.subtype_ids)

    def action_axv_subscribe(self):
        """Follow the vendor for catalog, price and stock updates of its vendor products."""
        subtypes = self._axv_subtypes()
        me = self.env.user.partner_id
        for partner in self.commercial_partner_id:
            follower = partner.sudo().message_follower_ids.filtered(lambda f: f.partner_id == me)
            if follower:
                follower.subtype_ids = [(4, subtype.id) for subtype in subtypes]
            else:
                defaults = self.env['mail.message.subtype'].search(
                    [('default', '=', True), ('res_model', 'in', [False, 'res.partner']), ('internal', '=', False)])
                partner.message_subscribe(partner_ids=me.ids, subtype_ids=(defaults | subtypes).ids)
        return True

    def action_axv_unsubscribe(self):
        """Stop the vendor update notifications; other subscriptions to the vendor are kept."""
        subtypes = self._axv_subtypes()
        me = self.env.user.partner_id
        for partner in self.commercial_partner_id:
            follower = partner.sudo().message_follower_ids.filtered(lambda f: f.partner_id == me)
            if not follower:
                continue
            if follower.subtype_ids - subtypes:
                follower.subtype_ids = [(3, subtype.id) for subtype in subtypes]
            else:
                partner.message_unsubscribe(partner_ids=me.ids)
        return True

    def _axv_action(self, xmlid, extra_context=None):
        self.ensure_one()
        vendor = self.commercial_partner_id
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = [('partner_id', '=', vendor.id)]
        action['context'] = dict({'default_partner_id': vendor.id}, **(extra_context or {}))
        return action

    def action_axv_vendor_products(self):
        return self._axv_action('axs_vendor_product.action_vendor_product')

    def action_axv_locations(self):
        return self._axv_action('axs_vendor_product.action_vendor_location')

    def action_axv_stock(self):
        return self._axv_action('axs_vendor_product.action_vendor_stock', {'search_default_current': 1})

    def action_axv_import(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'axv.import.wizard', 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'new', 'name': _('Import Vendor Data'),
            'context': {'default_partner_id': self.commercial_partner_id.id},
        }
