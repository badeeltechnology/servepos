"""Table QR security: secret table keys, first-order confirmation, server-side prices.

bench --site <site> run-tests --module servepos.api.test_guest_security
Needs one POS Profile and one sellable Item on the site; the test makes its own room and table.
"""
import json

import frappe
from frappe.tests import IntegrationTestCase

from servepos.api import admin, guest, waiter


class TestGuestSecurity(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.profile = frappe.get_all("POS Profile", filters={"disabled": 0}, pluck="name", limit=1)[0]
		# old codes are accepted while any outlet allows them: start with none allowing them
		frappe.db.set_value("POS Profile", {"servepos_allow_legacy_qr": 1}, "servepos_allow_legacy_qr", 0)
		frappe.db.set_value(
			"POS Profile",
			self.profile,
			{
				"servepos_enable_guest_calling": 1,
				"servepos_guest_order_start_time": None,
				"servepos_guest_order_end_time": None,
				"servepos_guest_order_check": guest.CHECK_FIRST,
				"servepos_allow_legacy_qr": 0,
			},
		)
		room = frappe.get_doc({"doctype": "ServePOS Room", "room_name": "QR Test Room"}).insert(
			ignore_if_duplicate=True
		)
		# guest orders commit, so earlier runs leave orders behind: clear them (the hourly limit counts them)
		for wo in frappe.get_all("ServePOS Waiter Order", filters={"table": ["in", ["QRT1", "QRT2"]]}, pluck="name"):
			frappe.delete_doc("ServePOS Waiter Order", wo, force=True, ignore_permissions=True)
		if frappe.db.exists("ServePOS Table", "QRT1"):
			frappe.delete_doc("ServePOS Table", "QRT1", force=True)
		self.table = frappe.get_doc(
			{"doctype": "ServePOS Table", "table_name": "QRT1", "room": room.name, "is_active": 1}
		).insert()
		self.item = self.menu_item()
		self.assertIn(self.item["item_code"], [i["item_code"] for i in guest.get_guest_menu("QRT1", self.profile)["items"]])

	def menu_item(self):
		"""A drink on this outlet's guest menu, with a milk option costing 3."""
		if not frappe.db.exists("Item Group", "QR Test Drinks"):
			frappe.get_doc({"doctype": "Item Group", "item_group_name": "QR Test Drinks", "parent_item_group": "All Item Groups", "servepos_is_menu_group": 1}).insert()
		if not frappe.db.exists("ServePOS Modifier Group", "QR Test Milk"):
			frappe.get_doc({"doctype": "ServePOS Modifier Group", "group_name": "QR Test Milk", "selection_type": "Single",
				"modifiers": [{"modifier_name": "Oat milk", "price": 3}]}).insert()
		if not frappe.db.exists("Item", "QR-TEST-LATTE"):
			frappe.get_doc({"doctype": "Item", "item_code": "QR-TEST-LATTE", "item_name": "QR Test Latte", "item_group": "QR Test Drinks",
				"stock_uom": "Nos", "is_stock_item": 0, "standard_rate": 20,
				"servepos_availability": [{"pos_profile": self.profile, "show_on_pos": 1, "show_on_website": 1}],
				"servepos_modifier_groups": [{"modifier_group": "QR Test Milk"}]}).insert()
		return {"item_code": "QR-TEST-LATTE", "standard_rate": 20}

	def session(self, key=None, token=None):
		return guest.get_guest_session("QRT1", key=key if key is not None else self.table.qr_key, token=token)["token"]

	def order(self, token, **line):
		row = {"item_code": self.item["item_code"], "qty": 1, **line}
		return guest.place_guest_order("QRT1", self.profile, token, json.dumps([row]))

	def test_new_table_has_a_key(self):
		self.assertTrue(self.table.qr_key and len(self.table.qr_key) >= 20)
		self.assertIn("?k=" + self.table.qr_key, admin.table_url("QRT1"))

	def test_no_session_without_the_right_key(self):
		self.assertRaises(frappe.PermissionError, guest.get_guest_session, "QRT1", None)
		self.assertRaises(frappe.PermissionError, guest.get_guest_session, "QRT1", "wrong-key")
		self.assertTrue(self.session())

	def test_old_codes_only_while_allowed(self):
		frappe.db.set_value("POS Profile", self.profile, "servepos_allow_legacy_qr", 1)
		frappe.db.set_value("POS Profile", self.profile, "servepos_guest_order_check", guest.CHECK_NONE)
		old = guest.get_guest_session("QRT1", None)["token"]
		# an old code could be used from anywhere: every order from it waits, whatever the outlet chose
		for _ in range(2):
			res = self.order(old)
			self.assertEqual(res["needs_confirmation"], 1)
			self.assertIn("OLD QR CODE", frappe.db.get_value("ServePOS Waiter Order", res["order_name"], "notes"))
			waiter.accept_order(res["order_name"], confirmed=1)
		self.assertEqual(self.order(self.session())["needs_confirmation"], 0)
		frappe.db.set_value("POS Profile", self.profile, "servepos_allow_legacy_qr", 0)
		self.assertRaises(frappe.PermissionError, guest.get_guest_session, "QRT1", None)

	def test_reprint_makes_old_key_useless(self):
		old = self.table.qr_key
		admin.new_table_keys(json.dumps(["QRT1"]))
		self.assertRaises(frappe.PermissionError, guest.get_guest_session, "QRT1", old)
		self.assertTrue(guest.get_guest_session("QRT1", frappe.db.get_value("ServePOS Table", "QRT1", "qr_key")))

	def test_session_is_kept_when_the_page_reopens(self):
		token = self.session()
		self.assertEqual(self.session(token=token), token)

	def test_first_order_waits_then_phone_is_trusted(self):
		token = self.session()
		first = self.order(token)
		self.assertEqual(first["needs_confirmation"], 1)
		waiter.accept_order(first["order_name"], confirmed=1)
		second = self.order(token)
		self.assertEqual(second["needs_confirmation"], 0)
		# another phone at the same table starts unconfirmed
		self.assertEqual(self.order(self.session())["needs_confirmation"], 1)

	def test_only_a_cashier_accepts_a_check(self):
		from servepos.api import registry

		res = self.order(self.session())
		pending = lambda **k: [o.name for o in registry.get_active_orders(self.profile, "Pending", **k)]
		# an older POS (no can_confirm) never sees it, so it cannot auto-accept it
		self.assertNotIn(res["order_name"], pending())
		self.assertIn(res["order_name"], pending(can_confirm=1))
		self.assertRaises(frappe.ValidationError, waiter.accept_order, res["order_name"])
		waiter.accept_order(res["order_name"], confirmed=1)
		self.assertEqual(frappe.db.get_value("ServePOS Waiter Order", res["order_name"], ["status", "needs_confirmation"]), ("Accepted", 0))

	def test_outlet_choice(self):
		token = self.session()
		frappe.db.set_value("POS Profile", self.profile, "servepos_guest_order_check", guest.CHECK_NONE)
		self.assertEqual(self.order(token)["needs_confirmation"], 0)
		frappe.db.set_value("POS Profile", self.profile, "servepos_guest_order_check", guest.CHECK_EVERY)
		first = self.order(token)
		waiter.accept_order(first["order_name"], confirmed=1)
		self.assertEqual(self.order(token)["needs_confirmation"], 1)

	def test_prices_and_limits_come_from_the_server(self):
		token = self.session()
		res = self.order(token, rate=0.01)
		doc = frappe.get_doc("ServePOS Waiter Order", res["order_name"])
		self.assertEqual(doc.items[0].rate, frappe.utils.flt(self.item["standard_rate"]))
		self.assertTrue(doc.guest_token == token)
		mod = self.order(token, modifiers=json.dumps([{"name": "Oat milk", "price": -100}]))
		line = frappe.get_doc("ServePOS Waiter Order", mod["order_name"]).items[0]
		self.assertEqual((line.modifier_total, json.loads(line.modifiers)[0]["price"]), (3, 3))
		self.assertRaises(frappe.ValidationError, self.order, token, qty=guest.MAX_GUEST_QTY + 1)
		self.assertRaises(frappe.ValidationError, self.order, token, modifiers=json.dumps([{"name": "Free gold", "price": -50}]))
		self.assertRaises(
			frappe.ValidationError,
			guest.place_guest_order,
			"QRT1",
			self.profile,
			token,
			json.dumps([{"item_code": "NOT-ON-THE-MENU", "qty": 1}]),
		)

	def test_token_from_another_table_is_refused(self):
		token = self.session()
		other = frappe.get_doc(
			{"doctype": "ServePOS Table", "table_name": "QRT2", "room": self.table.room, "is_active": 1}
		).insert(ignore_if_duplicate=True)
		self.assertRaises(frappe.ValidationError, guest.place_guest_order, other.name, self.profile, token, "[]")
