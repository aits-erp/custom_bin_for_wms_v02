
# Copyright (c) 2026, Sukku and contributors
# Warehouse Bin Manager - Native ERPNext Warehouse Sync

import hashlib

import frappe
from frappe import _
from frappe.utils import cint


def _hash(*parts):
    raw = "|".join(str(p or "") for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10].upper()


def _warehouse_name(level, location_name, *parts):
    """Generate a stable, unique ERPNext warehouse label."""
    key = _hash(location_name, level, *parts)

    labels = {
        "location": "LOC",
        "rack": "R",
        "shelf": "S",
        "bin": "B",
    }

    return "WBM-{0}-{1}".format(labels[level], key)


def _get_company_root(source_warehouse):
    """
    Find the existing top-level Group Warehouse
    for the source warehouse's company.
    """
    warehouse = frappe.get_doc("Warehouse", source_warehouse)

    if cint(warehouse.disabled):
        frappe.throw(_("Source Warehouse is disabled."))

    if cint(warehouse.is_group):
        frappe.throw(
            _("Select a stock-holding source Warehouse, not a Group Warehouse.")
        )

    company = warehouse.company

    current = warehouse
    visited = set()

    while current.parent_warehouse:
        if current.name in visited:
            frappe.throw(_("Invalid Warehouse hierarchy detected."))

        visited.add(current.name)

        current = frappe.get_doc(
            "Warehouse",
            current.parent_warehouse
        )

        if current.company != company:
            frappe.throw(_("Warehouse company mismatch."))

    if not cint(current.is_group):
        frappe.throw(_("Top-level Warehouse must be a Group Warehouse."))

    if cint(current.disabled):
        frappe.throw(_("Top-level Group Warehouse is disabled."))

    return company, current.name


def _get_existing_warehouse(warehouse_name, company):
    return frappe.db.get_value(
        "Warehouse",
        {
            "warehouse_name": warehouse_name,
            "company": company,
        },
        [
            "name",
            "warehouse_name",
            "parent_warehouse",
            "company",
            "is_group",
            "disabled",
        ],
        as_dict=True,
    )


def _add_node(nodes, key, parent_key, name, is_group):
    """
    One planned ERPNext Warehouse per hierarchy node.
    """
    if key in nodes:
        node = nodes[key]

        if (
            node["parent_key"] != parent_key
            or node["warehouse_name"] != name
            or node["is_group"] != is_group
        ):
            frappe.throw(
                _("Conflicting physical warehouse hierarchy: {0}").format(key)
            )

        return

    nodes[key] = {
        "key": key,
        "parent_key": parent_key,
        "warehouse_name": name,
        "is_group": is_group,
    }


def _build_plan(location_name):
    """
    Read existing Bin Master Location.
    Does not write to the database.
    """
    location = frappe.get_doc(
        "Bin Master Location",
        location_name
    )

    company, root_warehouse = _get_company_root(
        location.warehouse
    )

    rows = location.physical_locations or []

    if not rows:
        frappe.throw(
            _("Bin Master Location has no Physical Locations.")
        )

    nodes = {}

    location_key = "location"

    _add_node(
        nodes,
        location_key,
        None,
        _warehouse_name("location", location.name),
        1,
    )

    rack_cache = {}
    shelf_cache = {}
    bin_cache = {}

    seen_paths = set()
    leaf_keys = {}

    for row in rows:
        rack_name = row.rack
        shelf_name = row.shelf or ""
        bin_name = row.bin or ""

        if not rack_name:
            frappe.throw(
                _("Row {0}: Rack is required.").format(row.idx)
            )

        path = (rack_name, shelf_name, bin_name)

        if path in seen_paths:
            frappe.throw(
                _("Row {0}: Duplicate physical location.").format(row.idx)
            )

        seen_paths.add(path)

        if rack_name not in rack_cache:
            rack_cache[rack_name] = frappe.get_doc(
                "Rack Master",
                rack_name
            )

        rack = rack_cache[rack_name]

        rack_key = "rack:" + rack_name

        _add_node(
            nodes,
            rack_key,
            location_key,
            _warehouse_name(
                "rack",
                location.name,
                rack_name
            ),
            cint(rack.has_shelf),
        )

        # RACK-ONLY LEAF
        if not cint(rack.has_shelf):
            if shelf_name or bin_name:
                frappe.throw(
                    _("Row {0}: Rack does not allow Shelf/Bin.").format(
                        row.idx
                    )
                )

            leaf_keys[path] = rack_key
            continue

        if not shelf_name:
            frappe.throw(
                _("Row {0}: Shelf is required for this Rack.").format(
                    row.idx
                )
            )

        if shelf_name not in shelf_cache:
            shelf_cache[shelf_name] = frappe.get_doc(
                "Shelf Master",
                shelf_name
            )

        shelf = shelf_cache[shelf_name]

        if shelf.rack != rack_name:
            frappe.throw(
                _("Row {0}: Shelf belongs to another Rack.").format(
                    row.idx
                )
            )

        shelf_key = "shelf:" + rack_name + ":" + shelf_name

        _add_node(
            nodes,
            shelf_key,
            rack_key,
            _warehouse_name(
                "shelf",
                location.name,
                rack_name,
                shelf_name
            ),
            cint(shelf.has_bin),
        )

        # SHELF-ONLY LEAF
        if not cint(shelf.has_bin):
            if bin_name:
                frappe.throw(
                    _("Row {0}: Shelf does not allow Bin.").format(
                        row.idx
                    )
                )

            leaf_keys[path] = shelf_key
            continue

        if not bin_name:
            frappe.throw(
                _("Row {0}: Bin is required for this Shelf.").format(
                    row.idx
                )
            )

        if bin_name not in bin_cache:
            bin_cache[bin_name] = frappe.get_doc(
                "Bin Master",
                bin_name
            )

        bin_doc = bin_cache[bin_name]

        if (
            bin_doc.rack != rack_name
            or bin_doc.shelf != shelf_name
        ):
            frappe.throw(
                _("Row {0}: Bin belongs to another Rack/Shelf.").format(
                    row.idx
                )
            )

        bin_key = (
            "bin:" + rack_name + ":" +
            shelf_name + ":" + bin_name
        )

        _add_node(
            nodes,
            bin_key,
            shelf_key,
            _warehouse_name(
                "bin",
                location.name,
                rack_name,
                shelf_name,
                bin_name
            ),
            0,
        )

        leaf_keys[path] = bin_key

    return {
        "location": location.name,
        "source_warehouse": location.warehouse,
        "company": company,
        "root_warehouse": root_warehouse,
        "nodes": list(nodes.values()),
        "leaf_keys": leaf_keys,
    }


def _validate_existing(node, existing, expected_parent):
    """Never reuse an incompatible existing Warehouse."""
    if cint(existing.disabled):
        frappe.throw(
            _("Mapped Warehouse {0} is disabled.").format(
                existing.name
            )
        )

    if cint(existing.is_group) != cint(node["is_group"]):
        frappe.throw(
            _("Warehouse {0} has an incompatible Group setting.").format(
                existing.name
            )
        )

    if existing.parent_warehouse != expected_parent:
        frappe.throw(
            _("Warehouse {0} belongs to a different parent.").format(
                existing.name
            )
        )


def _run_sync(location_name, create=False):
    """
    Preview or create Warehouses.

    Existing source stock and warehouses are never edited.
    """
    plan = _build_plan(location_name)

    company = plan["company"]

    resolved = {}
    results = []

    for node in plan["nodes"]:
        if node["parent_key"] is None:
            parent = plan["root_warehouse"]
        else:
            parent = resolved.get(node["parent_key"])

        existing = _get_existing_warehouse(
            node["warehouse_name"],
            company
        )

        if existing:
            # During preview, a parent may not exist yet.
            if parent:
                _validate_existing(node, existing, parent)

            resolved[node["key"]] = existing.name

            results.append({
                "level": node["key"],
                "warehouse": existing.name,
                "parent": existing.parent_warehouse,
                "is_group": cint(existing.is_group),
                "action": "REUSE",
            })
            continue

        if not create:
            resolved[node["key"]] = None

            results.append({
                "level": node["key"],
                "warehouse": node["warehouse_name"],
                "parent": (
                    parent or "Will be created by this sync"
                ),
                "is_group": cint(node["is_group"]),
                "action": "CREATE",
            })
            continue

        if not parent:
            frappe.throw(
                _("Parent Warehouse could not be resolved.")
            )

        warehouse = frappe.get_doc({
            "doctype": "Warehouse",
            "warehouse_name": node["warehouse_name"],
            "company": company,
            "parent_warehouse": parent,
            "is_group": cint(node["is_group"]),
            "disabled": 0,
        })

        warehouse.insert()

        resolved[node["key"]] = warehouse.name

        results.append({
            "level": node["key"],
            "warehouse": warehouse.name,
            "parent": parent,
            "is_group": cint(node["is_group"]),
            "action": "CREATED",
        })

    return {
        "physical_location": plan["location"],
        "original_warehouse": plan["source_warehouse"],
        "company": company,
        "warehouse_group": plan["root_warehouse"],
        "mode": "CREATE" if create else "PREVIEW",
        "warehouses": results,
    }


def preview_warehouse_sync(location_name):
    """
    Safe preview: no database changes.

    Example:
    preview_warehouse_sync("ctj4unoo3l")
    """
    return _run_sync(location_name, create=False)


def sync_warehouses(location_name):
    """
    Explicitly create/reuse physical Warehouses.

    Run only after reviewing the preview.
    No Stock Entry or stock movement is created here.
    """
    frappe.only_for("System Manager")

    # Validate all physical paths first.
    _build_plan(location_name)

    savepoint = "wbm_warehouse_sync"

    frappe.db.savepoint(savepoint)

    try:
        return _run_sync(location_name, create=True)
    except Exception:
        frappe.db.rollback(save_point=savepoint)
        raise


def get_physical_stock_warehouse(
    location_name,
    rack,
    shelf=None,
    bin=None,
):
    """
    Resolve an existing physical leaf Warehouse.

    This function does not create Warehouses.
    Later, Stock Entry integration will call this.
    """
    plan = _build_plan(location_name)

    path = (rack, shelf or "", bin or "")

    leaf_key = plan["leaf_keys"].get(path)

    if not leaf_key:
        frappe.throw(
            _("Rack/Shelf/Bin combination is not configured.")
        )

    nodes = {
        n["key"]: n
        for n in plan["nodes"]
    }

    node = nodes[leaf_key]

    existing = _get_existing_warehouse(
        node["warehouse_name"],
        plan["company"]
    )

    if not existing:
        frappe.throw(
            _("Physical stock Warehouse is not generated yet.")
        )

    if cint(existing.is_group) or cint(existing.disabled):
        frappe.throw(
            _("Physical stock Warehouse is not an active leaf Warehouse.")
        )

    # Verify the Warehouse is still in the expected hierarchy.
    chain = []
    key = leaf_key

    while key is not None:
        chain.append(key)
        key = nodes[key]["parent_key"]

    chain.reverse()

    expected_parent = plan["root_warehouse"]

    for key in chain:
        current_node = nodes[key]

        current = _get_existing_warehouse(
            current_node["warehouse_name"],
            plan["company"]
        )

        if not current:
            frappe.throw(
                _("Physical Warehouse hierarchy is incomplete.")
            )

        _validate_existing(
            current_node,
            current,
            expected_parent
        )

        expected_parent = current.name

    return existing.name
