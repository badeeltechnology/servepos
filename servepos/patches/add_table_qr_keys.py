import frappe

from servepos.servepos.doctype.servepos_table.servepos_table import new_qr_key


def execute():
	"""Give every existing table a secret QR key. Old printed codes need reprinting, unless an
	outlet turns on "Accept old QR codes" in its POS Profile while the new codes go up."""
	for name in frappe.get_all("ServePOS Table", filters={"qr_key": ["in", ["", None]]}, pluck="name"):
		frappe.db.set_value("ServePOS Table", name, "qr_key", new_qr_key(), update_modified=False)
