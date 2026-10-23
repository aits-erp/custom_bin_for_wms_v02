
"""
Warehouse Bin Manager
Common physical bin validation for standard ERPNext stock documents.

Supported:
- Purchase Receipt and Purchase Return
- Delivery Note and Sales Return
- Sales Invoice and Credit Note (Update Stock)
- Purchase Invoice and Debit Note (Update Stock)

Stock Ledger, GL, valuation and taxes remain controlled by ERPNext.

NOTE:
This module needs the shared multi-document balance integration
in stock_entry_integration.py before hooks are enabled.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt


EPSILON = 0.000001

SUPPORTED_UOMS = ("Nos", "Set")

LOCATION_FIELDS = (
    "custom_physical_location",
    "custom_rack",
    "custom_shelf",
    "custom_bin",
)

DOCUMENTS = {
    "Purchase Receipt": {
        "child_doctype": "Purchase Receipt Item",
        "normal_direction": 1,
    },
    "Delivery Note": {
        "child_doctype": "Delivery Note Item",
        "normal_direction": -1,
    },
    "Sales Invoice": {
        "child_doctype": "Sales Invoice Item",
        "normal_direction": -1,
    },
    "Purchase Invoice": {
        "child_doctype": "Purchase Invoice Item",
        "normal_direction": 1,
    },
}


def is_stock_posting_document(doc):
    """Determine whether this document actually updates stock."""

    if doc.doctype not in DOCUMENTS:
        return False

    if doc.doctype in ("Sales Invoice", "Purchase Invoice"):
        return bool(flt(doc.get("update_stock")))

    return True


def get_document_direction(doc):
    """Returns +1 for inward and -1 for outward."""

    direction = DOCUMENTS[doc.doctype]["normal_direction"]

    if bool(flt(doc.get("is_return"))):
        direction *= -1

    return direction


def get_stock_quantity(row):
    """Return positive quantity expressed in Stock UOM."""

    stock_qty = row.get("stock_qty")

    if stock_qty is None:
        qty = flt(row.get("qty"))
        conversion = flt(row.get("conversion_factor") or 1)
        stock_qty = qty * conversion

    return abs(flt(stock_qty))


def get_location_key(row, warehouse):
    """Identify one item in one exact physical bin."""

    return (
        warehouse or "",
        row.get("custom_physical_location") or "",
        row.get("custom_rack") or "",
        row.get("custom_shelf") or "",
        row.get("custom_bin") or "",
        row.get("item_code") or "",
    )


def get_stock_item_details(item_code, cache):
    """Avoid repeated Item lookups within a document."""

    if item_code not in cache:
        cache[item_code] = frappe.db.get_value(
            "Item",
            item_code,
            ["is_stock_item", "stock_uom"],
            as_dict=True,
        )

    details = cache[item_code]

    if not details:
        frappe.throw(
            _("Item {0} does not exist.").format(item_code)
        )

    return bool(details.is_stock_item), details.stock_uom


def get_document_bin_movements(doc):
    """Calculate document-level signed physical-bin movements.

    This function does not submit, cancel or edit any document.
    """

    movements = defaultdict(float)

    if not is_stock_posting_document(doc):
        return dict(movements)

    # Product bundles can move component stock that is absent
    # from the ordinary item table. Do not undercount it.
    if doc.get("packed_items"):
        frappe.throw(
            _(
                "{0}: Product Bundle / Packed Item stock requires "
                "component-level physical bin allocation. "
                "This workflow is not yet supported."
            ).format(doc.doctype),
            title=_("Unsupported Bin Allocation"),
        )

    direction = get_document_direction(doc)
    item_cache = {}

    from warehouse_bin_manager.stock_entry_integration import (
        validate_location_path,
    )

    for row in doc.get("items") or []:

        if not row.get("item_code"):
            continue

        is_stock_item, stock_uom = get_stock_item_details(
            row.item_code,
            item_cache,
        )

        # Non-stock service items do not need bin allocation.
        if not is_stock_item:
            continue

        qty = get_stock_quantity(row)

        if qty <= EPSILON:
            continue

        if stock_uom not in SUPPORTED_UOMS:
            frappe.throw(
                _(
                    "Row {0}: Item {1} has Stock UOM {2}. "
                    "Bin capacity currently supports Nos and Set."
                ).format(
                    row.idx,
                    row.item_code,
                    stock_uom,
                ),
                title=_("Unsupported Capacity UOM"),
            )

        warehouse = (
            row.get("warehouse")
            or doc.get("set_warehouse")
            or ""
        )

        if not warehouse:
            frappe.throw(
                _("Row {0}: Warehouse is required.").format(
                    row.idx
                )
            )

        # Accepted and rejected receipt stock may enter
        # different warehouses.
        if (
            doc.doctype == "Purchase Receipt"
            and flt(row.get("rejected_qty")) > EPSILON
        ):
            frappe.throw(
                _(
                    "Row {0}: Rejected stock requires a separate "
                    "rejected-warehouse bin allocation. "
                    "This workflow is not yet supported."
                ).format(row.idx),
                title=_("Rejected Stock Bin Not Configured"),
            )

        validate_location_path(
            row,
            warehouse,
            "Warehouse",
            target=False,
        )

        key = get_location_key(row, warehouse)

        movements[key] += direction * qty

    return dict(movements)


def external_stock_rows(
    warehouse,
    location,
    rack,
    shelf=None,
    bin_name=None,
    item_code=None,
):
    """Read submitted stock movements from the four document types.

    Returns movements grouped by Item and Stock UOM.
    This is consumed by the shared bin balance engine.
    """

    totals = defaultdict(float)

    params = {
        "warehouse": warehouse,
        "location": location,
        "rack": rack,
        "shelf": shelf,
        "bin_name": bin_name,
        "item_code": item_code,
    }

    for doctype, config in DOCUMENTS.items():

        child = config["child_doctype"]
        direction = config["normal_direction"]

        conditions = [
            "d.docstatus = 1",
            "r.warehouse = %(warehouse)s",
            "r.custom_physical_location = %(location)s",
            "r.custom_rack = %(rack)s",
            "i.is_stock_item = 1",
        ]

        if shelf is not None:
            conditions.append(
                "COALESCE(r.custom_shelf, '') = %(shelf)s"
            )

        if bin_name is not None:
            conditions.append(
                "COALESCE(r.custom_bin, '') = %(bin_name)s"
            )

        if item_code is not None:
            conditions.append(
                "r.item_code = %(item_code)s"
            )

        if doctype in ("Sales Invoice", "Purchase Invoice"):
            conditions.append("d.update_stock = 1")

        sql = """
            SELECT
                r.item_code,
                i.stock_uom,
                SUM(
                    CASE
                        WHEN COALESCE(d.is_return, 0) = 1
                        THEN -1
                        ELSE 1
                    END
                    * %(direction)s
                    * ABS(
                        COALESCE(
                            r.stock_qty,
                            r.qty * COALESCE(r.conversion_factor, 1),
                            0
                        )
                    )
                ) AS balance_qty

            FROM `tab{child}` r

            INNER JOIN `tab{parent}` d
                ON d.name = r.parent

            INNER JOIN `tabItem` i
                ON i.name = r.item_code

            WHERE {conditions}

            GROUP BY
                r.item_code,
                i.stock_uom
        """.format(
            child=child,
            parent=doctype,
            conditions=" AND ".join(conditions),
        )

        rows = frappe.db.sql(
            sql,
            dict(params, direction=direction),
            as_dict=True,
        )

        for row in rows:
            key = (row.item_code, row.stock_uom)
            totals[key] += flt(row.balance_qty)

    return [
        {
            "item_code": item,
            "stock_uom": uom,
            "balance_qty": qty,
        }
        for (item, uom), qty in sorted(totals.items())
    ]


def current_bin_balance(key):
    """Use the shared Stock Entry + document balance function."""

    from warehouse_bin_manager.stock_entry_integration import (
        calculate_bin_balance,
    )

    return flt(calculate_bin_balance(*key))


def current_capacity_occupied(
    warehouse,
    location,
    rack,
    shelf=None,
    bin_name=None,
):
    from warehouse_bin_manager.stock_entry_integration import (
        _capacity_totals,
    )

    return flt(
        _capacity_totals(
            warehouse,
            location,
            rack,
            shelf,
            bin_name,
        )
    )


def validate_stock_document(doc, reverse=False, lock=False):
    """Validate projected bin balances and shared capacity.

    reverse=False: Validate original submission.
    reverse=True: Validate cancellation.
    """

    if not is_stock_posting_document(doc):
        return {
            "valid": True,
            "stock_posting": False,
            "message": "Document does not update stock.",
        }

    effects = get_document_bin_movements(doc)

    if reverse:
        effects = {
            key: -quantity
            for key, quantity in effects.items()
        }

    if not effects:
        return {
            "valid": True,
            "stock_posting": True,
            "checked_paths": 0,
        }

    if lock:
        racks = sorted({
            key[2] for key in effects
        })

        for rack in racks:
            frappe.db.sql(
                """
                SELECT name
                FROM `tabRack Master`
                WHERE name = %s
                FOR UPDATE
                """,
                (rack,),
            )

    balance_checks = []

    for key, change in sorted(effects.items()):

        current = current_bin_balance(key)
        projected = current + change

        if projected < -EPSILON:
            frappe.throw(
                _(
                    "{0} {1}: Insufficient physical bin stock. "
                    "Item: {2}; Warehouse: {3}; "
                    "Rack: {4}; Shelf: {5}; Bin: {6}; "
                    "Current: {7}; Movement: {8}; "
                    "Projected: {9}."
                ).format(
                    doc.doctype,
                    doc.name or "(New)",
                    key[5],
                    key[0],
                    key[2],
                    key[3] or "-",
                    key[4] or "-",
                    current,
                    change,
                    projected,
                ),
                title=_("Insufficient Bin Stock"),
            )

        balance_checks.append({
            "warehouse": key[0],
            "physical_location": key[1],
            "rack": key[2],
            "shelf": key[3],
            "bin": key[4],
            "item_code": key[5],
            "current": current,
            "change": change,
            "projected": projected,
        })

    # Sum all item movements at Rack, Shelf and Bin level.
    # This prevents multiple rows bypassing a shared limit.

    capacity_changes = defaultdict(float)

    for key, qty in effects.items():

        warehouse, location, rack, shelf, bin_name, _ = key

        capacity_changes[
            (warehouse, location, rack, None, None)
        ] += qty

        if shelf:
            capacity_changes[
                (warehouse, location, rack, shelf, None)
            ] += qty

        if bin_name:
            capacity_changes[
                (warehouse, location, rack, shelf, bin_name)
            ] += qty

    capacity_checks = []

    for scope_key, change in sorted(
        capacity_changes.items(),
        key=lambda value: str(value[0]),
    ):

        if change <= EPSILON:
            continue

        warehouse, location, rack, shelf, bin_name = scope_key

        if bin_name:
            master = "Bin Master"
            name = bin_name
        elif shelf:
            master = "Shelf Master"
            name = shelf
        else:
            master = "Rack Master"
            name = rack

        limit = flt(
            frappe.db.get_value(
                master,
                name,
                "capacity",
            )
        )

        # Zero child capacity inherits its parent's limit.
        # Do not give every child a new full allowance.
        if limit <= EPSILON:

            if master == "Rack Master":
                frappe.throw(
                    _("Rack {0} has no valid capacity.").format(rack)
                )

            continue

        occupied = current_capacity_occupied(
            warehouse,
            location,
            rack,
            shelf,
            bin_name,
        )

        projected = occupied + change

        if projected > limit + EPSILON:
            frappe.throw(
                _(
                    "{0} {1}: Storage capacity exceeded. "
                    "Maximum: {2}; Occupied: {3}; "
                    "Net incoming: {4}; Projected: {5}."
                ).format(
                    master,
                    name,
                    limit,
                    occupied,
                    change,
                    projected,
                ),
                title=_("Storage Capacity Exceeded"),
            )

        capacity_checks.append({
            "scope": master,
            "name": name,
            "capacity": limit,
            "occupied": occupied,
            "change": change,
            "projected": projected,
        })

    return {
        "valid": True,
        "stock_posting": True,
        "checked_paths": len(effects),
        "balance_checks": balance_checks,
        "capacity_checks": capacity_checks,
        "message": "Physical bin validation passed.",
    }


def before_submit(doc, method=None):
    """Additional bin validation; ERPNext retains native logic."""

    return validate_stock_document(
        doc,
        reverse=False,
        lock=True,
    )


def before_cancel(doc, method=None):
    """Additional cancellation safety."""

    stored_status = frappe.db.get_value(
        doc.doctype,
        doc.name,
        "docstatus",
    )

    if stored_status != 1:
        frappe.throw(
            _("Only submitted documents can be cancelled.")
        )

    return validate_stock_document(
        doc,
        reverse=True,
        lock=True,
    )


def test_document(doctype, document_name, cancel=False):
    """Read-only test. Does not submit or cancel the document."""

    if doctype not in DOCUMENTS:
        frappe.throw(
            _("Unsupported document type: {0}").format(doctype)
        )

    doc = frappe.get_doc(doctype, document_name)
    doc.check_permission("read")

    is_cancel = bool(int(cancel))

    stored_status = frappe.db.get_value(
        doctype,
        document_name,
        "docstatus",
    )

    expected_status = 1 if is_cancel else 0

    if stored_status != expected_status:
        frappe.throw(
            _(
                "Expected {0} document for this test."
            ).format(
                "Submitted" if is_cancel else "Draft"
            )
        )

    return validate_stock_document(
        doc,
        reverse=is_cancel,
        lock=False,
    )
