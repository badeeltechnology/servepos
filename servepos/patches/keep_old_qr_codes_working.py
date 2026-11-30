import frappe


def execute():
	"""Sites that already had guest ordering keep working after the update: their outlets accept
	the old QR codes (without a key) until the new codes are printed. Every order from an old code
	waits for the cashier. Turn it off per outlet (manager app > Outlets) once the new codes are up."""
	from servepos.setup import create_custom_fields_for_pos_profile_guest

	create_custom_fields_for_pos_profile_guest()
	if not frappe.db.count("ServePOS Table"):
		return
	for name in frappe.get_all("POS Profile", filters={"servepos_enable_guest_calling": 1}, pluck="name"):
		frappe.db.set_value("POS Profile", name, "servepos_allow_legacy_qr", 1, update_modified=False)
