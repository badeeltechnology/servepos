"""Waiter logins are for the waiter app only.

A waiter's user (made by Waiters > Create login) has only the ServePOS Waiter role, but it is a
System User, so its username and password would also open ERPNext Desk and the manager app in a
browser. These hooks keep it to the app:

- on_login: a browser sign-in with a waiter-only user is refused with a message.
- before_request: a browser session such a user already has is ended.

The waiter app is not affected: it signs in with servepos.api.mobile.auth.login (no browser
session) and sends a device token, which validate_bearer turns into the user for that request.
"""
import frappe
from frappe import _

from servepos.api.mobile.security import WAITER_ROLE

# roles every user gets; a user with nothing beyond these and the waiter role is waiter-only
AUTOMATIC_ROLES = {"All", "Guest", "Desk User", WAITER_ROLE}
MESSAGE = "This login is for the Serve POS waiter app. Please sign in on the waiter app on your phone."


def is_waiter_only(user):
	if not user or user in ("Administrator", "Guest"):
		return False
	roles = set(frappe.get_roles(user))
	return WAITER_ROLE in roles and not (roles - AUTOMATIC_ROLES)


def on_login(login_manager=None):
	user = getattr(login_manager, "user", None) or frappe.session.user
	if is_waiter_only(user):
		frappe.throw(_(MESSAGE), frappe.AuthenticationError)


def before_request():
	if getattr(frappe.local, "servepos_device_session", None):
		return  # the waiter app, with its device token
	session = getattr(frappe.local, "session", None)
	sid = getattr(session, "sid", None)
	user = getattr(session, "user", None)
	if not sid or sid == "Guest" or not is_waiter_only(user):
		return
	frappe.sessions.delete_session(sid, reason="Waiter login used in a browser")
	frappe.local.session = frappe._dict(user="Guest", sid="Guest", data=frappe._dict())
	frappe.set_user("Guest")
	if frappe.local.request.path.startswith("/api/"):
		frappe.throw(_(MESSAGE), frappe.AuthenticationError)
	# a page (Desk, /manage): carry on as a guest, so it shows the sign-in page, which refuses
	# the waiter login with the message above
