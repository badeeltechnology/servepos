"""Add outlet: one call makes the branch, warehouse, POS Profile, tables and POS user.

bench --site <site> run-tests --module servepos.api.test_outlets
Needs a company with a Cash payment method account (the ERPNext setup wizard makes one).
"""
import frappe
from frappe.tests import IntegrationTestCase

from servepos.api import guest, outlets


class TestOutlets(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.get_all("Company", pluck="name", limit=1)[0]
		self.abbr = frappe.get_cached_value("Company", self.company, "abbr")

	def tearDown(self):
		frappe.set_user("Administrator")

	def outlet(self, name, **extra):
		data = {
			"name": name,
			"company": self.company,
			"warehouse": {"mode": "new"},
			"payments": [{"mode_of_payment": "Cash", "default": 1}],
			"guest_ordering": 1,
			"tables": {"room": f"{name} Hall", "prefix": name[:2].upper() + "-", "count": 3},
			**extra,
		}
		return outlets.create_outlet(data)

	def test_whole_outlet_in_one_call(self):
		r = self.outlet("Test Harbour", pos_user={"mode": "new", "email": "pos.test-harbour@example.com"})
		prof = frappe.get_doc("POS Profile", "Test Harbour")
		self.assertEqual((prof.branch, prof.warehouse, prof.customer), ("Test Harbour", f"Test Harbour - {self.abbr}", "Walk In"))
		self.assertEqual(prof.servepos_guest_order_check, guest.CHECK_FIRST)
		self.assertTrue(frappe.db.exists("Branch", "Test Harbour"))
		self.assertEqual(frappe.db.count("ServePOS Table", {"branch": "Test Harbour"}), 3)
		self.assertTrue(all(frappe.get_all("ServePOS Table", filters={"branch": "Test Harbour"}, pluck="qr_key")))
		roles = set(frappe.get_roles("pos.test-harbour@example.com"))
		self.assertTrue({"ServePOS Cashier", "Accounts User"} <= roles)
		self.assertTrue(frappe.db.exists("User Permission", {"user": "pos.test-harbour@example.com", "allow": "POS Profile", "for_value": "Test Harbour"}))
		self.assertTrue(r["api_key"] and r["api_secret"])
		self.assertIn("Test Harbour", [o.name for o in outlets.list_outlets()])

	def test_name_must_be_new(self):
		self.outlet("Test Twice")
		self.assertRaises(frappe.ValidationError, self.outlet, "Test Twice")

	def test_copy_keeps_settings_and_menu(self):
		self.outlet("Test Source")
		frappe.db.set_value("POS Profile", "Test Source", "servepos_guest_order_check", guest.CHECK_EVERY)
		item = frappe.get_all("Item", filters={"disabled": 0}, pluck="name", limit=1)
		if item:
			doc = frappe.get_doc("Item", item[0])
			doc.append("servepos_availability", {"pos_profile": "Test Source", "show_on_pos": 1})
			doc.save()
		self.outlet("Test Copy", copy_from="Test Source")
		self.assertEqual(frappe.db.get_value("POS Profile", "Test Copy", "servepos_guest_order_check"), guest.CHECK_EVERY)
		if item:
			self.assertTrue(frappe.db.exists("ServePOS Item Availability", {"parent": item[0], "pos_profile": "Test Copy", "show_on_pos": 1}))

	def test_rights(self):
		user = "outlet.admin.test@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "Outlet Admin", "send_welcome_email": 0,
				"roles": [{"role": "ServePOS Outlet Admin"}]}).insert()
		manager = "manager.only.test@example.com"
		if not frappe.db.exists("User", manager):
			frappe.get_doc({"doctype": "User", "email": manager, "first_name": "Manager", "send_welcome_email": 0,
				"roles": [{"role": "ServePOS Manager"}]}).insert()

		frappe.set_user(manager)
		self.assertFalse(outlets.can_add())
		self.assertRaises(frappe.PermissionError, self.outlet, "Test Not Allowed")

		frappe.set_user(user)
		self.assertTrue(outlets.can_add())
		self.assertFalse(outlets.can_manage_users())
		self.assertRaises(frappe.PermissionError, self.outlet, "Test No Users", pos_user={"mode": "new", "email": "x@example.com"})
		r = self.outlet("Test By Outlet Admin")
		self.assertEqual(r["pos_profile"], "Test By Outlet Admin")

	def test_change_and_close(self):
		self.outlet("Test Changes")
		outlets.update_outlet("Test Changes", {"servepos_guest_order_check": guest.CHECK_EVERY, "servepos_enable_guest_calling": 0})
		self.assertEqual(
			frappe.db.get_value("POS Profile", "Test Changes", ["servepos_guest_order_check", "servepos_enable_guest_calling"]),
			(guest.CHECK_EVERY, 0),
		)
		outlets.update_outlet("Test Changes", {"disabled": 1})
		self.assertEqual(frappe.db.get_value("POS Profile", "Test Changes", "disabled"), 1)
		self.assertRaises(frappe.ValidationError, outlets.update_outlet, "Test Changes", {"servepos_guest_order_check": "Anything"})
