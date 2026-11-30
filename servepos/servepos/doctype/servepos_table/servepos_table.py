# Copyright (c) 2026, Badeel Technology and contributors
# For license information, please see license.txt

import secrets

from frappe.model.document import Document


def new_qr_key():
	"""The secret printed in a table's QR code: 128 random bits, URL safe."""
	return secrets.token_urlsafe(16)


class ServePOSTable(Document):
	def before_insert(self):
		self.qr_key = new_qr_key()

	def validate(self):
		if not self.qr_key:
			self.qr_key = new_qr_key()
