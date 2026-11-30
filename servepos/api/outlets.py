"""Outlets in the manager app: open a new outlet in one step, change its guest ordering, close it.

An outlet is plain ERPNext data: a Branch, a Warehouse, a POS Profile (and the Walk In customer).
The wizard creates them under the signed-in user's own permissions, so ERPNext's checks apply:

- Adding an outlet needs create rights on POS Profile, Branch and Warehouse (System Manager has
  them; the ServePOS Outlet Admin role grants exactly these).
- Creating the POS user, its API key, and giving people access to the outlet change users and
  roles, so they need a System Manager. Others get the outlet and are told what is left.
Everything happens in one request: if a step fails, nothing is kept.
"""
import json
import re

import frappe
from frappe import _
from frappe.utils import cint, flt, validate_email_address

OUTLET_ADMIN = "ServePOS Outlet Admin"
WALK_IN = "Walk In"
POS_USER_ROLES = ("ServePOS Cashier", "Accounts User")
# roles the wizard may give to people for this outlet, and whether they work on stock
ACCESS_ROLES = {
	"ServePOS Manager": False,
	"ServePOS Reporter": False,
	"ServePOS Supervisor": True,
	"ServePOS Outlet User": True,
}
CHECKS = ("Confirm the first order from each phone", "Confirm every order", "Send every order to the POS")


def _data(data):
	return frappe._dict(json.loads(data) if isinstance(data, str) else (data or {}))


def can_add():
	if frappe.session.user == "Administrator":
		return True
	return all(frappe.has_permission(dt, "create") for dt in ("POS Profile", "Branch", "Warehouse"))


def can_manage_users():
	return frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles()


def _require_add():
	if not can_add():
		frappe.throw(
			_("Adding an outlet needs the System Manager or ServePOS Outlet Admin role"), frappe.PermissionError
		)


def _require_view():
	roles = set(frappe.get_roles())
	if frappe.session.user != "Administrator" and not (roles & {"System Manager", "ServePOS Manager", OUTLET_ADMIN}):
		frappe.throw(_("You need the ServePOS Manager role"), frappe.PermissionError)


# ---------------------------------------------------------------- reading


def _payment_methods(company):
	accounts = {
		r.parent: r.default_account
		for r in frappe.get_all(
			"Mode of Payment Account",
			filters={"company": company},
			fields=["parent", "default_account"],
		)
	}
	return [
		{"name": m.name, "type": m.type, "account": accounts.get(m.name) or ""}
		for m in frappe.get_all("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"], order_by="name")
	]


@frappe.whitelist()
def get_options(company=None):
	"""Everything the Add outlet wizard offers, for one company."""
	_require_view()
	companies = frappe.get_all("Company", pluck="name", order_by="name")
	company = company if company in companies else (
		frappe.defaults.get_user_default("Company") or (companies[0] if companies else None)
	)
	if not company:
		frappe.throw(_("Finish the ERPNext setup wizard first: there is no company yet."))
	c = frappe.get_cached_doc("Company", company)
	cash = frappe.db.get_value("Account", {"company": company, "account_type": "Cash", "is_group": 0}, "name")
	return {
		"can_add": can_add(),
		"can_manage_users": can_manage_users(),
		"companies": companies,
		"company": company,
		"abbr": c.abbr,
		"currency": c.default_currency,
		"warehouses": frappe.get_all(
			"Warehouse", filters={"company": company, "is_group": 0, "disabled": 0}, pluck="name", order_by="name"
		),
		"payment_methods": _payment_methods(company),
		"accounts": frappe.get_all(
			"Account",
			filters={"company": company, "is_group": 0, "account_type": ["in", ["Cash", "Bank"]]},
			fields=["name", "account_type"],
			order_by="name",
		),
		"tax_templates": frappe.get_all(
			"Sales Taxes and Charges Template", filters={"company": company, "disabled": 0}, pluck="name"
		),
		"outlets": frappe.get_all(
			"POS Profile", filters={"company": company}, fields=["name", "disabled"], order_by="name"
		),
		"defaults": {
			"write_off_account": c.write_off_account,
			"cost_center": c.cost_center,
			"cash_account": c.default_cash_account or cash,
		},
		"has_stock_locations": bool(frappe.db.count("ServePOS Stock Location")),
		"pos_users": _pos_users(),
		"people": _people() if can_manage_users() else [],
		"access_roles": list(ACCESS_ROLES),
	}


def _pos_users():
	"""Enabled users with the ServePOS Cashier role: the accounts a desktop POS can sign in as."""
	users = frappe.get_all("Has Role", filters={"role": "ServePOS Cashier", "parenttype": "User"}, pluck="parent")
	return frappe.get_all(
		"User", filters={"name": ["in", users or [""]], "enabled": 1}, fields=["name", "full_name"], order_by="name"
	)


def _people():
	return frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]},
		fields=["name", "full_name"],
		order_by="full_name",
		limit=500,
	)


@frappe.whitelist()
def list_outlets():
	"""Every outlet with what it is made of, its POS users and its guest ordering."""
	_require_view()
	fields = [
		"name", "company", "branch", "warehouse", "disabled", "currency",
		"servepos_enable_guest_calling", "servepos_guest_order_check", "servepos_allow_legacy_qr",
		"servepos_guest_order_start_time", "servepos_guest_order_end_time", "servepos_restaurant_display_name",
	]
	fields = [f for f in fields if frappe.get_meta("POS Profile").has_field(f) or f in ("name", "disabled")]
	rows = frappe.get_all("POS Profile", fields=fields, order_by="disabled asc, name asc")
	cashiers = {u.name for u in _pos_users()}
	perms = frappe.get_all("User Permission", filters={"allow": "POS Profile"}, fields=["user", "for_value"])
	for r in rows:
		users = [p.user for p in perms if p.for_value == r.name]
		r["pos_users"] = [u for u in users if u in cashiers]
		r["people"] = [u for u in users if u not in cashiers]
		r["tables"] = frappe.db.count("ServePOS Table", {"branch": r.get("branch")}) if r.get("branch") else 0
		for t in ("servepos_guest_order_start_time", "servepos_guest_order_end_time"):
			if r.get(t) is not None:
				r[t] = str(r[t])[:5]
	return rows


# ---------------------------------------------------------------- creating


@frappe.whitelist(methods=["POST"])
def create_outlet(data):
	"""Create a whole outlet. data: name, company, warehouse {mode: new|existing, name},
	payments [{mode_of_payment, default, account}], taxes_and_charges, copy_from, guest_ordering,
	tables {room, count, prefix, capacity}, pos_user {mode: new|existing|skip, email, full_name, name},
	people [{user, role}]."""
	_require_add()
	d = _data(data)
	name = re.sub(r"\s+", " ", (d.name or "").strip())
	if not name or len(name) > 100 or re.search(r"[<>\"%/\\]", name):
		frappe.throw(_("Give the outlet a name (letters, numbers and spaces)"))
	company = d.company
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("Choose a company"))
	if frappe.db.exists("POS Profile", name):
		frappe.throw(_("An outlet called {0} already exists").format(name))

	user_step = d.pos_user or {}
	if (user_step.get("mode") == "new" or d.people) and not can_manage_users():
		frappe.throw(_("Creating the POS user and giving people access needs a System Manager"), frappe.PermissionError)

	_ensure_branch_dimension()
	done = []
	c = frappe.get_cached_doc("Company", company)

	# 1. Branch: the outlet's own profit and loss
	if not frappe.db.exists("Branch", name):
		frappe.get_doc({"doctype": "Branch", "branch": name}).insert()
		done.append({"doctype": "Branch", "name": name, "label": _("Branch")})

	# 2. Warehouse: the outlet's own stock (or an existing one)
	wh = d.warehouse or {}
	if wh.get("mode") == "existing":
		warehouse = wh.get("name")
		if not frappe.db.exists("Warehouse", {"name": warehouse, "company": company, "is_group": 0}):
			frappe.throw(_("Choose a warehouse of {0}").format(company))
	else:
		warehouse = f"{name} - {c.abbr}"
		if not frappe.db.exists("Warehouse", warehouse):
			parent = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["in", ["", None]]}, "name")
			frappe.get_doc({"doctype": "Warehouse", "warehouse_name": name, "company": company, "parent_warehouse": parent}).insert()
			done.append({"doctype": "Warehouse", "name": warehouse, "label": _("Warehouse")})

	# 3. Walk In: the customer on sales without a named guest (shared by all outlets)
	if not frappe.db.exists("Customer", WALK_IN):
		frappe.get_doc({
			"doctype": "Customer", "customer_name": WALK_IN, "customer_type": "Individual",
			"customer_group": frappe.db.get_single_value("Selling Settings", "customer_group")
			or frappe.db.get_value("Customer Group", {"is_group": 0}, "name"),
			"territory": frappe.db.get_single_value("Selling Settings", "territory")
			or frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
		}).insert(ignore_permissions=True)
		done.append({"doctype": "Customer", "name": WALK_IN, "label": _("Walk-in customer")})

	# 4. Payment method accounts that are missing (System Manager only: it is accounting setup)
	payments = [p for p in (d.payments or []) if p.get("mode_of_payment")]
	if not payments:
		frappe.throw(_("Choose at least one payment method"))
	for p in payments:
		has = frappe.db.get_value("Mode of Payment Account", {"parent": p["mode_of_payment"], "company": company}, "default_account")
		if has:
			continue
		if not p.get("account"):
			frappe.throw(_("{0} has no account for {1}. Choose the account it pays into.").format(p["mode_of_payment"], company))
		if not frappe.has_permission("Mode of Payment", "write"):
			frappe.throw(_("Ask your accountant to add an account for {0}").format(p["mode_of_payment"]), frappe.PermissionError)
		mop = frappe.get_doc("Mode of Payment", p["mode_of_payment"])
		mop.append("accounts", {"company": company, "default_account": p["account"]})
		mop.save()
		done.append({"doctype": "Mode of Payment", "name": mop.name, "label": _("Payment account")})
	if not any(cint(p.get("default")) for p in payments):
		payments[0]["default"] = 1

	# 5. POS Profile: the outlet itself. Copying another outlet keeps its settings and menu order.
	source = d.copy_from if d.copy_from and frappe.db.exists("POS Profile", {"name": d.copy_from, "company": company}) else None
	if source:
		prof = frappe.copy_doc(frappe.get_doc("POS Profile", source))
		prof.set("applicable_for_users", [])
	else:
		prof = frappe.new_doc("POS Profile")
		prof.selling_price_list = frappe.db.get_single_value("Selling Settings", "selling_price_list") or "Standard Selling"
		prof.write_off_limit = 1
	prof.update({
		"company": company,
		"customer": WALK_IN,
		"warehouse": warehouse,
		"currency": c.default_currency,
		"write_off_account": prof.get("write_off_account") if source else c.write_off_account,
		"write_off_cost_center": prof.get("write_off_cost_center") if source else c.cost_center,
		"cost_center": prof.get("cost_center") if source else c.cost_center,
		"account_for_change_amount": prof.get("account_for_change_amount") or c.default_cash_account,
		"taxes_and_charges": d.taxes_and_charges or (prof.get("taxes_and_charges") if source else None),
		"disabled": 0,
	})
	if not prof.write_off_account or not prof.write_off_cost_center:
		frappe.throw(_("Set the Write Off Account and Cost Center on company {0} first").format(company))
	prof.set("payments", [{"mode_of_payment": p["mode_of_payment"], "default": 1 if cint(p.get("default")) else 0} for p in payments])
	# only one default
	seen = False
	for row in prof.payments:
		row.default = 0 if seen else row.default
		seen = seen or bool(row.default)
	prof.set("branch", name)
	if prof.meta.has_field("servepos_enable_guest_calling"):
		prof.servepos_enable_guest_calling = 1 if cint(d.guest_ordering) else 0
		prof.servepos_restaurant_display_name = name
		if d.get("guest_order_check") in CHECKS:
			prof.servepos_guest_order_check = d.guest_order_check
	prof.insert(set_name=name)
	done.append({"doctype": "POS Profile", "name": prof.name, "label": _("Outlet (POS Profile)")})

	# 6. Copy menu availability from the source outlet
	if source:
		n = _copy_availability(source, prof.name)
		if n:
			done.append({"doctype": "Item", "name": "", "label": _("{0} menu items made available here").format(n)})

	# 7. Tables, with their QR keys
	t = d.tables or {}
	if cint(t.get("count")) > 0:
		made = _add_tables(name, t.get("room") or _("Main hall"), t.get("prefix") or "T", cint(t.get("count")), cint(t.get("capacity")) or 4)
		done.append({"doctype": "ServePOS Table", "name": "", "label": _("{0} tables").format(made)})

	# 8. Stock orders, when the site uses them
	if frappe.db.count("ServePOS Stock Location") and not frappe.db.exists("ServePOS Stock Location", {"warehouse": warehouse}):
		frappe.get_doc({
			"doctype": "ServePOS Stock Location", "location_name": name, "location_type": "Outlet",
			"warehouse": warehouse, "branch": name, "pos_profile": prof.name, "enabled": 1,
		}).insert()
		done.append({"doctype": "ServePOS Stock Location", "name": name, "label": _("Stock orders location")})

	# 9. The POS user and its API key
	keys = None
	pos_user = None
	if user_step.get("mode") == "new":
		pos_user, keys = _new_pos_user(user_step, prof.name)
		done.append({"doctype": "User", "name": pos_user, "label": _("POS user")})
	elif user_step.get("mode") == "existing" and user_step.get("name"):
		pos_user = user_step["name"]
		if pos_user not in {u.name for u in _pos_users()}:
			frappe.throw(_("{0} is not a POS user (it needs the ServePOS Cashier role)").format(pos_user))

	# 10. People: managers, supervisors, outlet staff
	for person in d.people or []:
		label = _give_access(person.get("user"), person.get("role"), prof.name, warehouse)
		if label:
			done.append({"doctype": "User", "name": person.get("user"), "label": label})

	return {
		"pos_profile": prof.name,
		"branch": name,
		"warehouse": warehouse,
		"pos_user": pos_user,
		"api_key": keys and keys["api_key"],
		"api_secret": keys and keys["api_secret"],
		"site_url": frappe.utils.get_url(),
		"created": done,
	}


def _ensure_branch_dimension():
	if not frappe.db.exists("Accounting Dimension", {"document_type": "Branch"}):
		from servepos.setup import ensure_branch_dimension

		ensure_branch_dimension()


def _copy_availability(source, target):
	rows = frappe.get_all(
		"ServePOS Item Availability",
		filters={"parenttype": "Item", "pos_profile": source},
		fields=["parent", "branch", "show_on_pos", "show_on_website"],
	)
	for r in rows:
		item = frappe.get_doc("Item", r.parent)
		if any(x.pos_profile == target for x in item.get("servepos_availability") or []):
			continue
		item.append("servepos_availability", {
			"pos_profile": target, "branch": "", "show_on_pos": r.show_on_pos, "show_on_website": r.show_on_website,
		})
		item.flags.ignore_permissions = True
		item.save()
	return len(rows)


def _add_tables(branch, room_name, prefix, count, capacity):
	count = min(count, 200)
	room = room_name.strip()
	has_branch = frappe.get_meta("ServePOS Room").has_field("branch")
	if has_branch and frappe.db.exists("ServePOS Room", room) and frappe.db.get_value("ServePOS Room", room, "branch") not in (branch, None, ""):
		room = f"{room} ({branch})"  # another outlet already has a room with this name
	if not frappe.db.exists("ServePOS Room", room):
		doc = {"doctype": "ServePOS Room", "room_name": room}
		if has_branch:
			doc["branch"] = branch
		frappe.get_doc(doc).insert()
	made, n = 0, 1
	while made < count and n < count + 500:
		table_name = f"{prefix}{n}"
		n += 1
		if frappe.db.exists("ServePOS Table", table_name):
			continue
		doc = {"doctype": "ServePOS Table", "table_name": table_name, "room": room, "capacity": capacity, "is_active": 1}
		if frappe.get_meta("ServePOS Table").has_field("branch"):
			doc["branch"] = branch
		frappe.get_doc(doc).insert()
		made += 1
	return made


def _new_pos_user(step, pos_profile):
	email = (step.get("email") or "").strip().lower()
	if not validate_email_address(email):
		frappe.throw(_("Give the POS user an email address, for example pos.outlet@yourcompany.com"))
	if frappe.db.exists("User", email):
		frappe.throw(_("{0} already exists. Choose it as an existing POS user instead.").format(email))
	user = frappe.get_doc({
		"doctype": "User",
		"email": email,
		"first_name": (step.get("full_name") or f"{pos_profile} POS")[:100],
		"user_type": "System User",
		"send_welcome_email": 0,
		"roles": [{"role": r} for r in POS_USER_ROLES],
	}).insert()
	# the POS sees only its own outlet
	_user_permission(user.name, "POS Profile", pos_profile)
	from frappe.core.doctype.user.user import generate_keys

	return user.name, generate_keys(user.name)


def _user_permission(user, allow, value):
	if not frappe.db.exists("User Permission", {"user": user, "allow": allow, "for_value": value}):
		frappe.get_doc({"doctype": "User Permission", "user": user, "allow": allow, "for_value": value, "apply_to_all_doctypes": 1}).insert()


def _give_access(user, role, pos_profile, warehouse):
	"""Give a person a ServePOS role for this outlet. A person who already sees every outlet keeps
	seeing every outlet; one who is limited to some outlets, or is new to Serve POS, gets this one."""
	if not user or role not in ACCESS_ROLES or not frappe.db.exists("User", user):
		frappe.throw(_("Choose a person and a role"))
	doc = frappe.get_doc("User", user)
	had_servepos = any((r.role or "").startswith("ServePOS") for r in doc.roles)
	limited = frappe.db.exists("User Permission", {"user": user, "allow": "POS Profile"})
	if role not in [r.role for r in doc.roles]:
		doc.add_roles(role)
	if limited or not had_servepos:
		_user_permission(user, "POS Profile", pos_profile)
		if ACCESS_ROLES[role]:
			_user_permission(user, "Warehouse", warehouse)
		return _("{0}, for this outlet").format(role)
	return _("{0} (already sees every outlet)").format(role)


# ---------------------------------------------------------------- changing


@frappe.whitelist(methods=["POST"])
def update_outlet(name, data):
	"""Guest ordering, the name guests see, and closing or reopening the outlet."""
	_require_view()
	if not frappe.has_permission("POS Profile", "write", name):
		frappe.throw(_("You cannot change {0}").format(name), frappe.PermissionError)
	d = _data(data)
	prof = frappe.get_doc("POS Profile", name)
	allowed = {
		"servepos_enable_guest_calling": cint,
		"servepos_allow_legacy_qr": cint,
		"servepos_restaurant_display_name": lambda v: (v or "")[:140],
		"servepos_guest_order_start_time": lambda v: v or None,
		"servepos_guest_order_end_time": lambda v: v or None,
		"disabled": cint,
	}
	for field, cast in allowed.items():
		if field in d and prof.meta.has_field(field):
			prof.set(field, cast(d[field]))
	if "servepos_guest_order_check" in d:
		if d.servepos_guest_order_check not in CHECKS:
			frappe.throw(_("Choose how guest orders are checked"))
		prof.servepos_guest_order_check = d.servepos_guest_order_check
	prof.save()
	return {"ok": 1}


@frappe.whitelist(methods=["POST"])
def new_pos_key(user):
	"""Reconnect a POS: a new API secret for its user (the old one stops working)."""
	if not can_manage_users():
		frappe.throw(_("Only a System Manager can make a new POS key"), frappe.PermissionError)
	if user not in {u.name for u in _pos_users()}:
		frappe.throw(_("{0} is not a POS user").format(user))
	from frappe.core.doctype.user.user import generate_keys

	return {**generate_keys(user), "site_url": frappe.utils.get_url()}
