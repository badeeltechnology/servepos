"""
ServePOS Centralized API Registry
=================================
Single source of truth for all list/fetch APIs used by ServePOS clients
(web, Electron desktop, Flutter waiter app).

Design rules:
  1. Every endpoint REQUIRES a `pos_profile` parameter. Missing = error.
  2. All filtering happens here on the server. Clients never filter lists.
  3. Each filterable doctype uses a `servepos_visible_profiles` custom field
     (Small Text, comma-separated POS Profile names):
        empty       -> visible on every profile
        "A"         -> only on profile A
        "A,B,C"     -> visible on profiles A, B and C
  4. Doctypes that already carry a `branch` field (Tables, Rooms, Waiters)
     are additionally filtered by the POS Profile's branch when present.

To change a filtering rule for ANY client, change it here. Nothing else.
"""
import frappe
from frappe import _


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _assert_profile(pos_profile):
    """Validate and return the POS Profile doc. Throws if missing/invalid."""
    if not pos_profile:
        frappe.throw(_("pos_profile is required"))
    if not frappe.db.exists("POS Profile", pos_profile):
        frappe.throw(_("POS Profile {0} not found").format(pos_profile))
    return frappe.get_cached_doc("POS Profile", pos_profile)


def _visible_to_profile(visible_profiles, pos_profile):
    """
    Return True if a row with the given `servepos_visible_profiles` string
    should be visible on the given POS Profile.
    Empty string -> visible everywhere.
    """
    if not visible_profiles:
        return True
    profiles = [p.strip() for p in str(visible_profiles).split(",") if p.strip()]
    if not profiles:
        return True
    return pos_profile in profiles


def _filter_by_visible_profiles(rows, pos_profile, field="servepos_visible_profiles"):
    """Filter a list of dict rows by the visible_profiles whitelist field."""
    return [r for r in rows if _visible_to_profile(r.get(field), pos_profile)]


def _branch_filter(profile_doc):
    """
    Return a filter dict `{"branch": X}` if the POS Profile has a branch set,
    else an empty dict (no branch constraint).
    """
    branch = getattr(profile_doc, "branch", None)
    return {"branch": branch} if branch else {}


def _has_field(doctype, fieldname):
    """Check if a doctype has a given field (custom or standard)."""
    try:
        meta = frappe.get_meta(doctype)
        return bool(meta.get_field(fieldname))
    except Exception:
        return False


def _get_availability_map(channel="pos"):
    """
    Build a lookup of item visibility from the ServePOS Item Availability
    child table.  Returns a dict:
        { item_name: [(branch, pos_profile, show_on_pos, show_on_website), ...] }
    Only populated for items that have at least one availability row.
    Items NOT in this dict should fall back to legacy servepos_visible_profiles.
    """
    if not frappe.db.exists("DocType", "ServePOS Item Availability"):
        return {}
    try:
        rows = frappe.get_all(
            "ServePOS Item Availability",
            filters={"parenttype": "Item"},
            fields=["parent", "branch", "pos_profile", "show_on_pos", "show_on_website"],
            limit=0,
        )
    except Exception:
        return {}
    result = {}
    for r in rows:
        result.setdefault(r["parent"], []).append(r)
    return result


def _item_visible_via_availability(avail_rows, pos_profile, profile_branch, channel="pos"):
    """
    Given a list of availability rows for a single item, determine if
    the item is visible on the given pos_profile + channel.

    channel: "pos" or "website"
    """
    field = "show_on_pos" if channel == "pos" else "show_on_website"
    for row in avail_rows:
        # Branch check: row.branch blank = matches all branches
        if row.get("branch") and profile_branch and row["branch"] != profile_branch:
            continue
        # Profile check: row.pos_profile blank = matches all profiles in the branch
        if row.get("pos_profile") and row["pos_profile"] != pos_profile:
            continue
        # Channel check
        if row.get(field):
            return True
    return False


# --------------------------------------------------------------------------- #
# Items & Item Groups
# --------------------------------------------------------------------------- #

def _menu_group_rows(pos_profile):
    """Item groups that make up this outlet's menu: leaf groups marked as menu groups (all leaf
    groups while none is marked) that this outlet may show. An item outside these groups
    (packaging, raw materials) is not on the menu."""
    filters = {"is_group": 0}
    if _has_field("Item Group", "servepos_is_menu_group"):
        any_menu = frappe.db.count("Item Group", {"servepos_is_menu_group": 1})
        if any_menu:
            filters["servepos_is_menu_group"] = 1

    fields = ["name", "parent_item_group"]
    if _has_field("Item Group", "servepos_visible_profiles"):
        fields.append("servepos_visible_profiles")
    if _has_field("Item Group", "image"):
        fields.append("image")

    rows = frappe.get_all("Item Group", filters=filters, fields=fields, limit=0)
    return _filter_by_visible_profiles(rows, pos_profile)


@frappe.whitelist()
def get_item_groups(pos_profile):
    """Menu item groups visible on the given POS Profile.

    A group is returned only if BOTH conditions are met:
      1. Its own servepos_visible_profiles whitelist allows this profile.
      2. It contains at least one item that is visible to this profile
         (so empty categories never show up on the POS / Waiter App).
    """
    profile_doc = _assert_profile(pos_profile)

    rows = _menu_group_rows(pos_profile)

    # Drop groups that have zero visible items for this profile.
    item_filters = [["disabled", "=", 0]]
    if _has_field("Item", "servepos_is_available"):
        item_filters.append(["servepos_is_available", "=", 1])
    if _has_field("Item", "servepos_is_disabled"):
        item_filters.append(["servepos_is_disabled", "=", 0])
    item_fields = ["name", "item_group"]
    if _has_field("Item", "servepos_visible_profiles"):
        item_fields.append("servepos_visible_profiles")
    items = frappe.get_all("Item", filters=item_filters, fields=item_fields, limit=0)

    # Dual-read: check availability child table first, fall back to legacy field.
    avail_map = _get_availability_map("pos")
    profile_branch = getattr(profile_doc, "branch", None)
    groups_with_items = set()
    for it in items:
        avail_rows = avail_map.get(it["name"])
        if avail_rows is not None:
            # New model: item has availability rows — use them
            if _item_visible_via_availability(avail_rows, pos_profile, profile_branch, "pos"):
                groups_with_items.add(it["item_group"])
        else:
            # Legacy fallback: use comma-separated servepos_visible_profiles
            if _visible_to_profile(it.get("servepos_visible_profiles"), pos_profile):
                groups_with_items.add(it["item_group"])

    result = [r for r in rows if r["name"] in groups_with_items]
    return _apply_category_sort_order(result, pos_profile)


@frappe.whitelist()
def get_items(pos_profile, item_group=None, search=None, limit=0, modified_after=None):
    """
    Items visible on the given POS Profile.
    Optional: filter by item_group, search text, or incremental sync via
    `modified_after` timestamp.
    """
    profile_doc = _assert_profile(pos_profile)

    filters = [["disabled", "=", 0]]
    if _has_field("Item", "servepos_is_available"):
        filters.append(["servepos_is_available", "=", 1])
    if _has_field("Item", "servepos_is_disabled"):
        filters.append(["servepos_is_disabled", "=", 0])
    if item_group:
        filters.append(["item_group", "=", item_group])
    if search:
        filters.append(["item_name", "like", f"%{search}%"])
    if modified_after:
        filters.append(["modified", ">", modified_after])

    fields = [
        "name", "item_name", "item_code", "item_group", "standard_rate",
        "description", "image", "stock_uom", "has_variants", "modified",
    ]
    for f in (
        "servepos_item_name_ar",
        "servepos_description_ar",
        "servepos_visible_profiles",
        "servepos_is_available",
        "servepos_kitchen_station",
        "servepos_preparation_time",
    ):
        if _has_field("Item", f):
            fields.append(f)

    rows = frappe.get_all(
        "Item",
        filters=filters,
        fields=fields,
        limit=int(limit) or 0,
        order_by="item_name asc",
    )

    # Dual-read: check availability child table first, fall back to legacy field.
    avail_map = _get_availability_map("pos")
    profile_branch = getattr(profile_doc, "branch", None)
    menu_groups = {g["name"] for g in _menu_group_rows(pos_profile)}
    result = []
    for row in rows:
        if row["item_group"] not in menu_groups:
            continue  # not on the menu: no category tab for it, so it does not show either
        avail_rows = avail_map.get(row["name"])
        if avail_rows is not None:
            if _item_visible_via_availability(avail_rows, pos_profile, profile_branch, "pos"):
                result.append(row)
        else:
            # Legacy fallback
            if _visible_to_profile(row.get("servepos_visible_profiles"), pos_profile):
                result.append(row)
    # Apply per-profile sort order if configured
    return _apply_profile_sort_order(result, pos_profile)


@frappe.whitelist()
def get_active_item_codes(pos_profile):
    """Item codes the given POS Profile may sell right now (enabled, available and visible).
    The till uses this to remove items that were disabled, deleted or hidden after it synced them,
    which the incremental get_items(modified_after=...) cannot report."""
    return [r["name"] for r in get_items(pos_profile)]


MAX_PINNED_ITEMS = 24


def _get_pinned_codes(pos_profile):
    """Stored pinned item codes for a POS Profile (servepos_pinned_items JSON), in order."""
    import json as _json
    if not _has_field("POS Profile", "servepos_pinned_items"):
        return []
    raw = frappe.db.get_value("POS Profile", pos_profile, "servepos_pinned_items")
    try:
        data = _json.loads(raw) if raw else []
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out, seen = [], set()
    for v in data:
        v = str(v or "").strip()
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out


@frappe.whitelist()
def get_pinned_items(pos_profile):
    """Pinned favourite item codes for the outlet, in display order, keeping only items
    the outlet can sell right now (see get_active_item_codes). At most 24."""
    _assert_profile(pos_profile)
    pinned = _get_pinned_codes(pos_profile)
    if not pinned:
        return []
    active = set(get_active_item_codes(pos_profile))
    return [c for c in pinned if c in active][:MAX_PINNED_ITEMS]


def _get_menu_item_order(pos_profile):
    """Return the parsed menu item order dict for a POS Profile, or empty dict.
    Structure: { "_category_order": ["Cat1", "Cat2"], "Cat1": ["ITEM-1", "ITEM-2"], ... }"""
    import json as _json
    try:
        raw = frappe.db.get_value("POS Profile", pos_profile, "servepos_menu_item_order")
        if raw:
            return _json.loads(raw)
    except Exception:
        pass
    return {}


def _apply_profile_sort_order(items, pos_profile):
    """Sort items using the per-profile menu item order JSON.
    Items listed in the order come first (in their specified order),
    unlisted items follow alphabetically."""
    order_map = _get_menu_item_order(pos_profile)
    if not order_map:
        return items

    # Build a lookup: item_code -> position within its category
    item_position = {}
    for category, ordered_codes in order_map.items():
        if category.startswith("_"):
            continue
        if isinstance(ordered_codes, list):
            for idx, code in enumerate(ordered_codes):
                item_position[code] = idx

    def sort_key(item):
        pos = item_position.get(item.get("name") or item.get("item_code"))
        if pos is not None:
            return (0, pos, item.get("item_name", ""))
        return (1, 0, item.get("item_name", ""))

    return sorted(items, key=sort_key)


def _apply_category_sort_order(groups, pos_profile):
    """Sort item groups/categories using the per-profile category order."""
    order_map = _get_menu_item_order(pos_profile)
    cat_order = order_map.get("_category_order")
    if not cat_order or not isinstance(cat_order, list):
        return groups

    order_lookup = {name: idx for idx, name in enumerate(cat_order)}

    def sort_key(g):
        pos = order_lookup.get(g.get("name"))
        if pos is not None:
            return (0, pos)
        return (1, g.get("name", ""))

    return sorted(groups, key=sort_key)


@frappe.whitelist()
def get_items_availability():
    """Return per-item availability rows for all items.
    Returns: { item_code: [{ pos_profile, show_on_pos, show_on_website }, ...] }"""
    avail_map = _get_availability_map("pos")
    # Simplify: only return pos_profile + flags (drop branch/parent)
    result = {}
    for item_name, rows in avail_map.items():
        result[item_name] = [
            {"pos_profile": r["pos_profile"], "show_on_pos": r.get("show_on_pos", 0), "show_on_website": r.get("show_on_website", 0)}
            for r in rows
        ]
    return result


@frappe.whitelist()
def save_menu_item_order(pos_profile, item_group, ordered_items):
    """Save the display order of items within a category for a POS Profile.
    ordered_items: JSON array of item codes in desired order."""
    import json as _json
    _assert_profile(pos_profile)

    if isinstance(ordered_items, str):
        ordered_items = _json.loads(ordered_items)

    order_map = _get_menu_item_order(pos_profile)
    order_map[item_group] = ordered_items

    frappe.db.set_value("POS Profile", pos_profile, "servepos_menu_item_order", _json.dumps(order_map))
    frappe.db.commit()
    return {"ok": True}


@frappe.whitelist()
def save_category_order(pos_profile, ordered_categories):
    """Save the display order of categories for a POS Profile.
    ordered_categories: JSON array of category names in desired order."""
    import json as _json
    _assert_profile(pos_profile)

    if isinstance(ordered_categories, str):
        ordered_categories = _json.loads(ordered_categories)

    order_map = _get_menu_item_order(pos_profile)
    order_map["_category_order"] = ordered_categories

    frappe.db.set_value("POS Profile", pos_profile, "servepos_menu_item_order", _json.dumps(order_map))
    frappe.db.commit()
    return {"ok": True}


@frappe.whitelist()
def get_menu_item_order(pos_profile):
    """Return the menu item order JSON for a POS Profile."""
    _assert_profile(pos_profile)
    return _get_menu_item_order(pos_profile)


# --------------------------------------------------------------------------- #
# Modifier Groups
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_modifier_groups(pos_profile):
    """Modifier groups (with their child modifiers) visible on the given POS Profile."""
    _assert_profile(pos_profile)

    meta = frappe.get_meta("ServePOS Modifier Group")
    fields = ["name", "group_name"]
    for f in ("selection_type", "is_required", "max_selections", "servepos_visible_profiles"):
        if meta.get_field(f):
            fields.append(f)

    groups = frappe.get_all("ServePOS Modifier Group", fields=fields, limit=0)
    groups = _filter_by_visible_profiles(groups, pos_profile)

    # Attach child modifiers for each visible group.
    for g in groups:
        g["modifiers"] = frappe.get_all(
            "ServePOS Modifier",
            filters={"parent": g["name"]},
            fields=["modifier_name", "price", "is_default"],
        )
    return groups


# --------------------------------------------------------------------------- #
# Waiters
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_waiters(pos_profile):
    """Active waiters visible on the given POS Profile."""
    profile = _assert_profile(pos_profile)

    filters = {"is_active": 1}
    # Branch match when both sides define it.
    if _has_field("ServePOS Waiter", "branch"):
        filters.update(_branch_filter(profile))

    fields = ["name", "waiter_name", "is_active"]
    if _has_field("ServePOS Waiter", "branch"):
        fields.append("branch")
    if _has_field("ServePOS Waiter", "servepos_visible_profiles"):
        fields.append("servepos_visible_profiles")

    rows = frappe.get_all("ServePOS Waiter", filters=filters, fields=fields, limit=0)
    return _filter_by_visible_profiles(rows, pos_profile)


# --------------------------------------------------------------------------- #
# Tables & Rooms
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_tables(pos_profile):
    profile = _assert_profile(pos_profile)

    filters = {}
    if _has_field("ServePOS Table", "branch"):
        filters.update(_branch_filter(profile))

    fields = ["name", "table_name"]
    for f in ("room", "seats", "capacity", "is_active", "branch", "servepos_visible_profiles"):
        if _has_field("ServePOS Table", f):
            fields.append(f)

    rows = frappe.get_all("ServePOS Table", filters=filters, fields=fields, limit=0)
    return _filter_by_visible_profiles(rows, pos_profile)


@frappe.whitelist()
def get_rooms(pos_profile):
    profile = _assert_profile(pos_profile)

    filters = {}
    if _has_field("ServePOS Room", "branch"):
        filters.update(_branch_filter(profile))

    fields = ["name", "room_name"]
    for f in ("description", "is_active", "branch", "servepos_visible_profiles"):
        if _has_field("ServePOS Room", f):
            fields.append(f)

    rows = frappe.get_all("ServePOS Room", filters=filters, fields=fields, limit=0)
    return _filter_by_visible_profiles(rows, pos_profile)


# --------------------------------------------------------------------------- #
# Kitchen Stations
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_kitchen_stations(pos_profile):
    profile = _assert_profile(pos_profile)

    filters = {"is_active": 1}
    if _has_field("ServePOS Kitchen Station", "branch"):
        filters.update(_branch_filter(profile))

    fields = ["name", "station_name", "display_order"]
    for f in ("branch", "servepos_visible_profiles"):
        if _has_field("ServePOS Kitchen Station", f):
            fields.append(f)

    rows = frappe.get_all(
        "ServePOS Kitchen Station",
        filters=filters,
        fields=fields,
        order_by="display_order asc",
        limit=0,
    )
    return _filter_by_visible_profiles(rows, pos_profile)


# --------------------------------------------------------------------------- #
# Promos
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_promos(pos_profile):
    _assert_profile(pos_profile)

    filters = {"enabled": 1} if _has_field("ServePOS Promo", "enabled") else {}

    fields = ["name"]
    meta = frappe.get_meta("ServePOS Promo")
    for f in (
        "promo_name", "discount_type", "discount_value", "description",
        "valid_from", "valid_to", "enabled",
        "pos_profile",  # legacy single-profile link
        "servepos_visible_profiles",  # new multi-profile whitelist
    ):
        if meta.get_field(f):
            fields.append(f)

    rows = frappe.get_all("ServePOS Promo", filters=filters, fields=fields, limit=0)
    # Apply both the legacy pos_profile link and the new whitelist.
    has_legacy = meta.get_field("pos_profile") is not None
    result = []
    for r in rows:
        if has_legacy and r.get("pos_profile") and r["pos_profile"] != pos_profile:
            continue
        if not _visible_to_profile(r.get("servepos_visible_profiles"), pos_profile):
            continue
        result.append(r)
    return result


# --------------------------------------------------------------------------- #
# Void Reasons
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_void_reasons(pos_profile=None):
    """Return enabled void reasons sorted by display_order."""
    filters = {"enabled": 1} if _has_field("ServePOS Void Reason", "enabled") else {}
    return frappe.get_all(
        "ServePOS Void Reason",
        filters=filters,
        fields=["name", "reason_name", "display_order"],
        order_by="display_order asc",
        limit=0,
    )


# --------------------------------------------------------------------------- #
# Payment Methods & Taxes (derived from POS Profile itself)
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_payment_methods(pos_profile):
    profile = _assert_profile(pos_profile)
    return [
        {
            "mode_of_payment": p.mode_of_payment,
            "default": p.default,
            "allow_in_returns": getattr(p, "allow_in_returns", 0),
        }
        for p in (profile.payments or [])
    ]


@frappe.whitelist()
def get_taxes(pos_profile):
    profile = _assert_profile(pos_profile)
    template = getattr(profile, "taxes_and_charges", None)
    if not template:
        return []
    doc = frappe.get_cached_doc("Sales Taxes and Charges Template", template)
    return [
        {
            "charge_type": t.charge_type,
            "account_head": t.account_head,
            "description": t.description,
            "rate": t.rate,
            "included_in_print_rate": t.included_in_print_rate,
        }
        for t in (doc.taxes or [])
    ]


# --------------------------------------------------------------------------- #
# Orders
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_active_orders(pos_profile, statuses=None, days=1, can_confirm=0):
    """
    Waiter orders for the given profile. `statuses` is an optional list
    (or comma-separated string). Defaults to all non-final states.
    `days` limits results to orders created within the last N days (default: 1 = today).
    Pass days=0 to disable the date filter.
    Guest orders that need a cashier's check go only to a POS that holds them (can_confirm=1):
    an older POS would accept them automatically.
    """
    profile = _assert_profile(pos_profile)

    if isinstance(statuses, str):
        statuses = [s.strip() for s in statuses.split(",") if s.strip()]
    if not statuses:
        statuses = ["Pending", "Accepted", "In Kitchen", "Ready"]

    filters = {"status": ["in", statuses], "pos_profile": pos_profile}
    if not frappe.utils.cint(can_confirm) and _has_field("ServePOS Waiter Order", "needs_confirmation"):
        filters["needs_confirmation"] = 0
    if getattr(profile, "branch", None) and _has_field("ServePOS Waiter Order", "branch"):
        filters["branch"] = profile.branch

    # Date filter — default: only today's orders
    try:
        days_int = int(days)
    except (TypeError, ValueError):
        days_int = 1
    if days_int > 0:
        from frappe.utils import add_days, today
        cutoff = add_days(today(), -(days_int - 1))
        filters["creation"] = [">=", cutoff]

    orders = frappe.get_all(
        "ServePOS Waiter Order",
        filters=filters,
        fields=[
            "name", "status", "waiter", "waiter_name", "table", "room",
            "order_type", "guests", "notes", "pos_profile", "branch",
            "creation", "modified", "pos_order_id",
            "is_guest_order", "payment_status", "needs_confirmation",
        ],
        order_by="creation desc",
        limit=0,
    )
    for o in orders:
        o["items"] = frappe.get_all(
            "ServePOS Waiter Order Item",
            filters={"parent": o["name"]},
            fields=[
                "item_code", "item_name", "qty", "rate",
                "modifiers", "modifier_total", "special_instructions",
            ],
        )
        o["creation_utc"] = _with_zone(o.get("creation"))
    return orders


def _with_zone(value):
    """A server time with its zone (ISO 8601). Frappe stores times in the site's time zone without
    saying so; a POS reading them as UTC is out by the zone's offset."""
    if not value:
        return None
    from zoneinfo import ZoneInfo

    from frappe.utils import get_datetime, get_system_timezone

    dt = get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone()))
    return dt.isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# One-shot bundle (used by clients at startup / full sync)
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def get_pos_bundle(pos_profile):
    """
    Returns everything a client needs to operate the given POS Profile in
    a single call. Use this for initial sync or refresh-all.
    """
    _assert_profile(pos_profile)
    return {
        "pos_profile": pos_profile,
        "item_groups": get_item_groups(pos_profile),
        "items": get_items(pos_profile),
        "modifier_groups": get_modifier_groups(pos_profile),
        "waiters": get_waiters(pos_profile),
        "tables": get_tables(pos_profile),
        "rooms": get_rooms(pos_profile),
        "kitchen_stations": get_kitchen_stations(pos_profile),
        "promos": get_promos(pos_profile),
        "payment_methods": get_payment_methods(pos_profile),
        "taxes": get_taxes(pos_profile),
    }
