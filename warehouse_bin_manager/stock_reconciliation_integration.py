import frappe
from frappe import _
from frappe.utils import flt

from erpnext.stock.utils import get_stock_balance

from warehouse_bin_manager.stock_entry_integration import (
    calculate_bin_balance,
    get_rack_capacity_summary,
)


@frappe.whitelist()
def preview_reconciliation(
    item_code,
    warehouse,
    physical_location,
    rack,
    shelf=None,
    bin_name=None,
    target_qty=None,
):
    """
    Read-only preview for a simple, current-time
    Stock Reconciliation quantity adjustment.

    Does not save, submit, cancel or create ledger entries.
    """

    if not all([
        item_code,
        warehouse,
        physical_location,
        rack,
    ]):
        frappe.throw(
            _("Item, Warehouse, Physical Location and Rack are required.")
        )

    item = frappe.get_cached_doc("Item", item_code)

    if item.has_serial_no or item.has_batch_no:
        frappe.throw(
            _("Serialized and batched items are not supported by this preview.")
        )

    if item.stock_uom not in ("Nos", "Set"):
        frappe.throw(
            _("This preview supports only Nos and Set stock UOM.")
        )

    location = frappe.get_doc(
        "Bin Master Location",
        physical_location,
    )

    if location.warehouse != warehouse:
        frappe.throw(
            _("Physical Location does not belong to the selected Warehouse.")
        )

    path_exists = any(
        p.rack == rack
        and (p.shelf or "") == (shelf or "")
        and (p.bin or "") == (bin_name or "")
        for p in location.physical_locations
    )

    if not path_exists:
        frappe.throw(
            _("The selected Rack/Shelf/Bin path is not configured in this location.")
        )

    current_warehouse_qty = flt(
        get_stock_balance(item_code, warehouse)
    )

    current_bin_qty = flt(
        calculate_bin_balance(
            warehouse=warehouse,
            physical_location=physical_location,
            rack=rack,
            shelf=shelf,
            bin_name=bin_name,
            item_code=item_code,
        )
    )

    rack_summary = get_rack_capacity_summary(
        warehouse=warehouse,
        physical_location=physical_location,
        rack=rack,
    )

    if target_qty is None:
        target_qty = current_warehouse_qty

    target_qty = flt(target_qty)

    adjustment_qty = flt(
        target_qty - current_warehouse_qty
    )

    projected_bin_qty = flt(
        current_bin_qty + adjustment_qty
    )

    current_occupied = flt(
        rack_summary.get("occupied_slots")
    )

    rack_capacity = flt(
        rack_summary.get("capacity_slots")
    )

    projected_occupied = flt(
        current_occupied + adjustment_qty
    )

    warnings = []

    if projected_bin_qty < 0:
        warnings.append(
            "Insufficient recorded stock in the selected physical bin."
        )

    if rack_capacity > 0 and projected_occupied > rack_capacity:
        warnings.append(
            "Projected Rack occupancy exceeds Rack capacity."
        )

    if not rack_summary.get("complete_for_enforcement"):
        warnings.append(
            "Physical-bin coverage is incomplete. "
            "Historical or unallocated stock may not be represented."
        )

    return {
        "mode": "READ_ONLY_PREVIEW",
        "item_code": item_code,
        "warehouse": warehouse,
        "stock_uom": item.stock_uom,
        "physical_location": physical_location,
        "rack": rack,
        "shelf": shelf,
        "bin": bin_name,
        "current_warehouse_qty": current_warehouse_qty,
        "target_warehouse_qty": target_qty,
        "adjustment_qty": adjustment_qty,
        "current_bin_qty": current_bin_qty,
        "projected_bin_qty": projected_bin_qty,
        "rack_capacity": rack_capacity,
        "current_rack_occupied": current_occupied,
        "projected_rack_occupied": projected_occupied,
        "warnings": warnings,
        "message": (
            "Read-only estimate. Not a submission or "
            "cancellation validation."
        ),
    }

def reconciliation_stock_rows(
    warehouse,
    location,
    rack,
    shelf=None,
    bin_name=None,
    item_code=None,
):
    """
    Read submitted Stock Reconciliation adjustments.

    Returns the same structure as external_stock_rows().
    Only submitted documents with an assigned physical path
    are included.
    """

    conditions = [
        "d.docstatus = 1",
        "r.warehouse = %(warehouse)s",
        "r.custom_physical_location = %(location)s",
        "r.custom_rack = %(rack)s",
        "i.is_stock_item = 1",
    ]

    params = {
        "warehouse": warehouse,
        "location": location,
        "rack": rack,
        "shelf": shelf,
        "bin_name": bin_name,
        "item_code": item_code,
    }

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

    sql = """
        SELECT
            r.item_code,
            i.stock_uom,
            SUM(
                COALESCE(r.quantity_difference, 0)
            ) AS balance_qty

        FROM `tabStock Reconciliation Item` r

        INNER JOIN `tabStock Reconciliation` d
            ON d.name = r.parent

        INNER JOIN `tabItem` i
            ON i.name = r.item_code

        WHERE {conditions}

        GROUP BY
            r.item_code,
            i.stock_uom

        ORDER BY
            r.item_code
    """.format(
        conditions=" AND ".join(conditions)
    )

    return frappe.db.sql(
        sql,
        params,
        as_dict=True,
    )