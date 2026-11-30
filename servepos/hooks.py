app_name = "servepos"
app_title = "ServePOS"
app_publisher = "Badeel Technology"
app_description = "An intuitive POS solution built for restaurants to handle orders, payments, and kitchen coordination seamlessly."
app_email = "developer@badeeltechnology.com"
app_license = "agpl-3.0"

# Apps
# ------------------

required_apps = ["erpnext"]

# Fixtures
fixtures = [
	{"dt": "Custom Field", "filters": [["fieldname", "like", "servepos%"]]},
	{"dt": "Custom Field", "filters": [["fieldname", "like", "custom_pos_invoice%"]]},
	{"dt": "Custom Field", "filters": [["fieldname", "=", "custom_sales_invoice"]]},
	# only this app's fields: "branch" is also the name ERPNext gives the Branch accounting dimension on ~100 doctypes
	{"dt": "Custom Field", "filters": [["dt", "=", "POS Profile"], ["fieldname", "in", ["enable_kds", "auto_generate_kot", "auto_deduct_stock", "kot_warning_minutes", "kot_urgent_minutes"]]]},
	{"dt": "Custom Field", "filters": [["dt", "in", ["ServePOS Room", "ServePOS Table"]], ["fieldname", "=", "branch"]]},
	{"dt": "Role", "filters": [["name", "like", "ServePOS%"]]},
]

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
	{
		"name": "servepos",
		"logo": "/assets/servepos/images/logo.svg",
		"title": "ServePOS",
		"route": "/pos",
		"has_permission": "servepos.servepos.api.permission.has_app_permission"
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/servepos/css/servepos.css"
app_include_js = "/assets/servepos/js/stock_desk_guard.js"

# include js, css files in header of web template
# web_include_css = "/assets/servepos/css/servepos.css"
# web_include_js = "/assets/servepos/js/servepos.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "servepos/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
doctype_js = {"Purchase Order": "public/js/purchase_order.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "servepos/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
role_home_page = {
	"ServePOS Manager": "pos",
	"ServePOS Cashier": "pos",
	"ServePOS Waiter": "pos",
	"ServePOS Kitchen": "pos",
	"ServePOS Reporter": "pos",
	"ServePOS Supervisor": "stock",
	"ServePOS Outlet Admin": "manage",
}

# Website Routes
# --------------
website_route_rules = [
	{"from_route": "/pos/<path:app_path>", "to_route": "pos"},
	{"from_route": "/pos", "to_route": "pos"},
	{"from_route": "/call-waiter/<path:app_path>", "to_route": "call_waiter"},
	{"from_route": "/call-waiter", "to_route": "call_waiter"},
	{"from_route": "/stock/<path:app_path>", "to_route": "stock"},
	{"from_route": "/stock", "to_route": "stock"},
	{"from_route": "/manage/<path:app_path>", "to_route": "manage"},
	{"from_route": "/manage", "to_route": "manage"},
]

# The old /store tool was replaced by Stock Orders; keep old links working
website_redirects = [
	{"source": r"/store(/.*)?", "target": "/manage/stock"},
]

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
jinja = {
	"methods": ["servepos.stock_orders.exports.stock_print_html"],
}
# jinja = {
# 	"methods": "servepos.utils.jinja_methods",
# 	"filters": "servepos.utils.jinja_filters"
# }

# Installation
# ------------

after_install = "servepos.setup.setup_all"
after_migrate = "servepos.setup.setup_all"

# Uninstallation
# ------------

# before_uninstall = "servepos.uninstall.before_uninstall"
# after_uninstall = "servepos.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "servepos.utils.before_app_install"
# after_app_install = "servepos.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "servepos.utils.before_app_uninstall"
# after_app_uninstall = "servepos.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "servepos.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"POS Invoice": {
		"before_submit": "servepos.api.stock.create_manufacture_entries_before_submit",
		"on_submit": "servepos.api.kot.auto_generate_kot_on_submit",
		"on_cancel": "servepos.api.stock.reverse_stock_on_cancel"
	},
	"Sales Invoice": {
		"before_validate": "servepos.api.pos_session.keep_pos_sale_date",
		"before_submit": "servepos.api.stock.create_manufacture_entries_before_submit",
		"on_submit": "servepos.api.kot.auto_generate_kot_on_submit",
		"on_cancel": "servepos.api.stock.reverse_stock_on_cancel"
	},
	"User Permission": {
		"after_insert": "servepos.stock_orders.access.on_user_permission"
	},
	"ServePOS Waiter Order": {
		"on_update": "servepos.api.mobile.push.on_waiter_order_update"
	},
	# day close: stock arriving posts waiting shortfalls; a stock count settles them
	"Stock Entry": {"on_submit": "servepos.recipes.day_close.on_stock_in"},
	"Purchase Receipt": {"on_submit": "servepos.recipes.day_close.on_stock_in"},
	"Stock Reconciliation": {"on_submit": "servepos.recipes.day_close.on_stock_count"}
}

# Waiter App (Mobile API v2): `Authorization: Bearer spw_...` device tokens
auth_hooks = ["servepos.api.mobile.security.validate_bearer"]

# Scheduled Tasks
# ---------------

on_session_creation = "servepos.stock_orders.access.on_session_creation"
# Waiter logins work only in the waiter app, never in a browser (Desk, /manage)
on_login = "servepos.api.mobile.web_guard.on_login"
before_request = ["servepos.api.mobile.web_guard.before_request"]
extend_bootinfo = "servepos.stock_orders.access.extend_bootinfo"

scheduler_events = {
	"hourly": [
		"servepos.stock_orders.jobs.auto_close_received",
		"servepos.recipes.day_close.auto_close"
	],
	"cron": {
		"*/5 * * * *": [
			"servepos.api.guest.expire_stale_calls"
		]
	}
}

# Testing
# -------

# before_tests = "servepos.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "servepos.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "servepos.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "servepos.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["servepos.utils.before_request"]
# after_request = ["servepos.utils.after_request"]

# Job Events
# ----------
# before_job = ["servepos.utils.before_job"]
# after_job = ["servepos.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"servepos.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

