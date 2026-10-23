# import frappe

# from frappe import _

# from frappe.utils import flt

# SOURCE_FIELDS = (

#     "custom_physical_location", "custom_rack", "custom_shelf", "custom_bin"

# )

# TARGET_FIELDS = (

#     "custom_target_physical_location", "custom_target_rack",

#     "custom_target_shelf", "custom_target_bin"

# )

# EPSILON = 0.000001

# def _has_values(row, fields):

#     return any(row.get(field) for field in fields)

# def _path_key(path):

#     return (

#         path["warehouse"], path["physical_location"], path["rack"],

#         path["shelf"], path["bin"], path["item_code"]

#     )

# def validate_location_path(row, warehouse, warehouse_label, target=False):

#     """Validate either physical path against the actual row warehouse."""

#     fields = TARGET_FIELDS if target else SOURCE_FIELDS

#     location_name = row.get(fields[0])

#     rack_name = row.get(fields[1])

#     shelf_name = row.get(fields[2]) or ""

#     bin_name = row.get(fields[3]) or ""

#     if not warehouse:

#         frappe.throw(_("Row {0}: {1} is required.").format(row.idx, warehouse_label))

#     if not location_name or not rack_name:

#         frappe.throw(

#             _("Row {0}: {1} Physical Location and Rack are required.").format(

#                 row.idx, "Target" if target else "Source/Existing"

#             )

#         )

#     location = frappe.get_doc("Bin Master Location", location_name)

#     location.check_permission("read")

#     if location.warehouse != warehouse:

#         frappe.throw(

#             _("Row {0}: {1} location belongs to {2}, but {1} is {3}.").format(

#                 row.idx, warehouse_label, location.warehouse, warehouse

#             )

#         )

#     found = any(

#         p.rack == rack_name

#         and (p.shelf or "") == shelf_name

#         and (p.bin or "") == bin_name

#         for p in (location.physical_locations or [])

#     )

#     if not found:

#         frappe.throw(

#             _("Row {0}: Rack/Shelf/Bin combination is not configured under {1}.").format(

#                 row.idx, location_name

#             )

#         )

#     rack = frappe.get_doc("Rack Master", rack_name)

#     if rack.has_shelf:

#         if not shelf_name:

#             frappe.throw(_("Row {0}: Shelf is required.").format(row.idx))

#     elif shelf_name or bin_name:

#         frappe.throw(_("Row {0}: Rack does not allow Shelf/Bin.").format(row.idx))

#     if shelf_name:

#         shelf = frappe.get_doc("Shelf Master", shelf_name)

#         if shelf.rack != rack_name:

#             frappe.throw(_("Row {0}: Shelf belongs to another Rack.").format(row.idx))

#         if shelf.has_bin:

#             if not bin_name:

#                 frappe.throw(_("Row {0}: Bin is required.").format(row.idx))

#         elif bin_name:

#             frappe.throw(_("Row {0}: Shelf does not allow Bin.").format(row.idx))

#     if bin_name:

#         bin_doc = frappe.get_doc("Bin Master", bin_name)

#         if bin_doc.rack != rack_name or (bin_doc.shelf or "") != shelf_name:

#             frappe.throw(_("Row {0}: Incorrect Rack/Shelf/Bin hierarchy.").format(row.idx))

#     return {

#         "warehouse": warehouse,

#         "physical_location": location_name,

#         "rack": rack_name,

#         "shelf": shelf_name,

#         "bin": bin_name,

#         "item_code": row.item_code,

#     }

# def calculate_bin_balance(warehouse, physical_location, rack, shelf, bin_name, item_code):

#     """Net recorded Stock Entry quantity in Stock UOM, across ALL Stock Entry types.

#     Outward or transfer source: existing four custom fields (-qty).

#     Inward-only destination: existing four custom fields (+qty).

#     Transfer destination: four custom_target_* fields (+qty).

#     Only docstatus=1 rows count, so cancelled entries are excluded.

#     This excludes ALL OTHER voucher DocTypes and unallocated historical stock.

#     """

#     params = {

#         "warehouse": warehouse,

#         "physical_location": physical_location,

#         "rack": rack,

#         "shelf": shelf or "",

#         "bin_name": bin_name or "",

#         "item_code": item_code,

#     }

#     result = frappe.db.sql(

#         """

#         SELECT COALESCE(SUM(movement.qty_change), 0) AS balance_qty

#         FROM (

#             -- Source deduction: any row with a Source Warehouse

#             SELECT -sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') = %(warehouse)s

#               AND sed.item_code = %(item_code)s

#               AND sed.custom_physical_location = %(physical_location)s

#               AND sed.custom_rack = %(rack)s

#               AND COALESCE(sed.custom_shelf, '') = %(shelf)s

#               AND COALESCE(sed.custom_bin, '') = %(bin_name)s

#             UNION ALL

#             -- Inward-only row: existing fields identify destination

#             SELECT sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') = ''

#               AND sed.t_warehouse = %(warehouse)s

#               AND sed.item_code = %(item_code)s

#               AND sed.custom_physical_location = %(physical_location)s

#               AND sed.custom_rack = %(rack)s

#               AND COALESCE(sed.custom_shelf, '') = %(shelf)s

#               AND COALESCE(sed.custom_bin, '') = %(bin_name)s

#             UNION ALL

#             -- Transfer destination: target fields identify destination

#             SELECT sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') != ''

#               AND sed.t_warehouse = %(warehouse)s

#               AND sed.item_code = %(item_code)s

#               AND sed.custom_target_physical_location = %(physical_location)s

#               AND sed.custom_target_rack = %(rack)s

#               AND COALESCE(sed.custom_target_shelf, '') = %(shelf)s

#               AND COALESCE(sed.custom_target_bin, '') = %(bin_name)s

#         ) movement

#         """,

#         params,

#         as_dict=True,

#     )

#     # return flt(result[0].balance_qty) if result else 0.0
#         # Existing Stock Entry physical-bin balance
#     stock_entry_balance = (
#         flt(result[0].balance_qty) if result else 0.0
#     )

#     # Additional stock movements from Purchase Receipt,
#     # Delivery Note, Sales Invoice and Purchase Invoice.
#     # Invoice movements count only when Update Stock is enabled.
#     from warehouse_bin_manager.stock_document_integration import (
#         external_stock_rows,
#     )

#     external_rows = external_stock_rows(
#         warehouse=warehouse,
#         location=physical_location,
#         rack=rack,
#         shelf=shelf or "",
#         bin_name=bin_name or "",
#         item_code=item_code,
#     )

#     external_balance = sum(
#         flt(row["balance_qty"]) for row in external_rows
#     )

#     return stock_entry_balance + external_balance

# def validate_stock_entry_locations(doc):

#     """Validate all Stock Entry types by each item's source/target warehouses.

#     This is intentionally strict: if a row moves stock, a bin location is

#     required. Document totals are checked in Stock UOM; multiple source rows

#     cannot collectively consume more than the recorded bin balance.

#     """

#     if not doc.items:

#         frappe.throw(_("Stock Entry requires at least one Item."))

#     available = {}

#     requested_out = {}

#     validated = 0

#     movement_counts = {"inward": 0, "outward": 0, "transfer": 0}

#     for row in doc.items:

#         qty = flt(row.transfer_qty)

#         if not row.item_code or flt(row.qty) <= 0 or qty <= 0:

#             frappe.throw(

#                 _("Row {0}: Valid Item, Quantity and Stock UOM quantity required.").format(row.idx)

#             )

#         # Stock Entry Detail has the definitive movement direction per row.*
#         source_warehouse = row.s_warehouse or ""

#         target_warehouse = row.t_warehouse or ""

#         has_source = bool(source_warehouse)

#         has_target = bool(target_warehouse)

#         if not has_source and not has_target:

#             frappe.throw(

#                 _("Row {0}: Source Warehouse or Target Warehouse is required.").format(row.idx)

#             )

#         if has_source and has_target and source_warehouse == target_warehouse:

#             frappe.throw(

#                 _("Row {0}: Same-Warehouse bin transfer is not implemented. "

#                   "Use different warehouses for this Stock Entry; do not use "

#                   "a fake warehouse movement for bin relocation.").format(row.idx)

#             )

#         if has_source:

#             source = validate_location_path(

#                 row, source_warehouse, "Source Warehouse", target=False

#             )

#             movement_counts["outward"] += 1

#         else:

#             # No source: existing fields are the receipt destination.*
#             source = None

#             validate_location_path(

#                 row, target_warehouse, "Target Warehouse", target=False

#             )

#             movement_counts["inward"] += 1

#         if has_source and has_target:

#             target = validate_location_path(

#                 row, target_warehouse, "Target Warehouse", target=True

#             )

#             movement_counts["transfer"] += 1

#         else:

#             target = None

#             if _has_values(row, TARGET_FIELDS):

#                 frappe.throw(

#                     _("Row {0}: Target-specific bin fields are only for transfer rows "

#                       "having both Source and Target Warehouses.").format(row.idx)

#                 )

#         if source:

#             key = _path_key(source)

#             if key not in available:

#                 available[key] = calculate_bin_balance(

#                     source["warehouse"], source["physical_location"],

#                     source["rack"], source["shelf"], source["bin"],

#                     source["item_code"]

#                 )

#             requested_out[key] = requested_out.get(key, 0.0) + qty

#             if requested_out[key] > available[key] + EPSILON:

#                 frappe.throw(

#                     _("Row {0}: Insufficient recorded bin stock. Item: {1}, "

#                       "Warehouse: {2}, Rack: {3}, Shelf: {4}, Bin: {5}. "

#                       "Available: {6}; Total requested in this document: {7}.").format(

#                         row.idx, row.item_code, source_warehouse, source["rack"],

#                         source["shelf"] or "-", source["bin"] or "-",

#                         available[key], requested_out[key]

#                     ),

#                     title=_("Insufficient Bin Stock"),

#                 )

#         validated += 1

#     return {

#         "valid": True,

#         "stock_entry": doc.name,

#         "stock_entry_type": doc.stock_entry_type,

#         "validated_rows": validated,

#         "movement_counts": movement_counts,

#         "message": "Stock Entry physical location validation successful.",

#     }

# def validate_material_receipt(doc):

#     if doc.stock_entry_type != "Material Receipt":

#         frappe.throw(_("This validation supports Material Receipt only."))

#     result = validate_stock_entry_locations(doc)

#     result["message"] = "Material Receipt location validation successful."

#     return result

# def validate_material_issue(doc):

#     if doc.stock_entry_type != "Material Issue":

#         frappe.throw(_("This validation supports Material Issue only."))

#     result = validate_stock_entry_locations(doc)

#     result["message"] = "Material Issue bin stock validation successful."

#     return result

# def validate_material_transfer(doc):

#     if doc.stock_entry_type != "Material Transfer":

#         frappe.throw(_("This validation supports Material Transfer only."))

#     result = validate_stock_entry_locations(doc)

#     result["message"] = "Material Transfer bin stock validation successful."

#     return result

# def before_submit_stock_entry(doc, method=None):

#     """Validate physical movements and tracked quantity-capacity limits."""

#     validate_stock_entry_locations(doc)

#     check_stock_entry_capacity(doc, lock=True)

# def _get_test_draft(stock_entry):

#     doc = frappe.get_doc("Stock Entry", stock_entry)

#     doc.check_permission("read")

#     if doc.docstatus != 0:

#         frappe.throw(_("Only Draft Stock Entries can be tested."))

#     return doc

# def test_stock_entry(stock_entry):

#     """Read-only test for any Stock Entry type."""

#     return validate_stock_entry_locations(_get_test_draft(stock_entry))

# def test_material_receipt(stock_entry):

#     return validate_material_receipt(_get_test_draft(stock_entry))

# def test_material_issue(stock_entry):

#     return validate_material_issue(_get_test_draft(stock_entry))

# def test_material_transfer(stock_entry):

#     return validate_material_transfer(_get_test_draft(stock_entry))

# @frappe.whitelist()

# def get_bin_inward_summary(warehouse=None, item_code=None):

#     """Backward-compatible Material Receipt inward history (not net balance)."""

#     frappe.only_for(("Stock Manager", "System Manager"))

#     filters = {"warehouse": warehouse, "item_code": item_code}

#     conditions = [

#         "se.docstatus = 1",

#         "se.stock_entry_type = 'Material Receipt'",

#         "sed.custom_physical_location IS NOT NULL",

#         "sed.custom_physical_location != ''",

#         "sed.custom_rack IS NOT NULL",

#         "sed.custom_rack != ''",

#     ]

#     if warehouse:

#         conditions.append("sed.t_warehouse = %(warehouse)s")

#     if item_code:

#         conditions.append("sed.item_code = %(item_code)s")

#     return frappe.db.sql(
    

#         """

#         SELECT sed.t_warehouse AS warehouse,

#                sed.custom_physical_location AS physical_location,

#                sed.custom_rack AS rack,

#                sed.custom_shelf AS shelf,

#                sed.custom_bin AS bin,

#                sed.item_code,

#                SUM(sed.transfer_qty) AS inward_qty

#         FROM `tabStock Entry Detail` sed

#         INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#         WHERE {conditions}

#         GROUP BY sed.t_warehouse, sed.custom_physical_location,

#                  sed.custom_rack, sed.custom_shelf, sed.custom_bin, sed.item_code

#         ORDER BY sed.t_warehouse, sed.custom_rack, sed.custom_shelf,

#                  sed.custom_bin, sed.item_code

#         """.format(conditions=" AND ".join(conditions)),

#         filters,

#         as_dict=True,

#     )

# @frappe.whitelist()

# def get_bin_stock_balance(warehouse, physical_location, rack, item_code,

#                           shelf=None, bin_name=None):

#     """Stock Entry-derived bin balance, NOT total ERPNext Warehouse stock."""

#     frappe.only_for(("Stock Manager", "System Manager"))

#     balance = calculate_bin_balance(

#         warehouse, physical_location, rack, shelf or "", bin_name or "", item_code

#     )

#     return {

#         "warehouse": warehouse,

#         "physical_location": physical_location,

#         "rack": rack,

#         "shelf": shelf or "",

#         "bin": bin_name or "",

#         "item_code": item_code,

#         "balance_qty": balance,

#     }

# def check_stock_entry_hook():

#     hooks = frappe.get_hooks("doc_events")

#     handlers = hooks.get("Stock Entry", {}).get("before_submit", [])

#     expected = (

#         "warehouse_bin_manager.stock_entry_integration."

#         "before_submit_stock_entry"

#     )

#     return {

#         "hook_registered": expected in handlers,

#         "before_submit_hooks": handlers,

#     }

# # ---------------------------------------------------------
# # 10. READ-ONLY QUANTITY CAPACITY SUMMARIES
# # ---------------------------------------------------------
# # One Stock UOM "Nos" or "Set" = one capacity slot for testing.
# # A zero/blank child capacity means there is no independent child limit;
# # the parent limit is shared across children.
# # These reports do NOT yet block submission. Only submitted Stock Entries
# # with fields from this app are included. Other voucher types and old
# # unallocated physical stock are NOT included.
# CAPACITY_UOMS = ("Nos", "Set")

# def _capacity_location(warehouse, physical_location, rack, shelf=None, bin_name=None):

#     """Check requested path actually belongs to its physical location."""

#     location = frappe.get_doc("Bin Master Location", physical_location)

#     location.check_permission("read")

#     if location.warehouse != warehouse:

#         frappe.throw(_("Physical Location {0} does not belong to {1}.").format(

#             physical_location, warehouse

#         ))

#     paths = location.physical_locations or []

#     if not any(

#         p.rack == rack

#         and (shelf is None or (p.shelf or "") == shelf)

#         and (bin_name is None or (p.bin or "") == bin_name)

#         for p in paths

#     ):

#         frappe.throw(_("Requested Rack/Shelf/Bin is not configured under {0}.").format(

#             physical_location

#         ))

# def _capacity_stock_rows(warehouse, physical_location, rack, shelf=None, bin_name=None):

#     """Aggregate signed quantities by item/UOM for one physical path or subtree.

#     Source row: -qty. Inward-only row: +qty at existing path.

#     Transfer target row: +qty at custom_target path.

#     SQL intentionally matches only this app's complete location identifiers.

#     """

#     params = {

#         "warehouse": warehouse,

#         "physical_location": physical_location,

#         "rack": rack,

#         "shelf": shelf,

#         "bin_name": bin_name,

#     }

#     conditions = [

#         "m.warehouse = %(warehouse)s",

#         "m.physical_location = %(physical_location)s",

#         "m.rack = %(rack)s",

#     ]

#     if shelf is not None:

#         conditions.append("m.shelf = %(shelf)s")

#     if bin_name is not None:

#         conditions.append("m.bin_name = %(bin_name)s")

#     return frappe.db.sql(

#         """

#         SELECT m.item_code, i.stock_uom, SUM(m.qty_change) AS balance_qty

#         FROM (

#             SELECT sed.item_code, sed.s_warehouse AS warehouse,

#                    sed.custom_physical_location AS physical_location,

#                    sed.custom_rack AS rack,

#                    COALESCE(sed.custom_shelf, '') AS shelf,

#                    COALESCE(sed.custom_bin, '') AS bin_name,

#                    -sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') != ''

#               AND COALESCE(sed.custom_physical_location, '') != ''

#               AND COALESCE(sed.custom_rack, '') != ''

#             UNION ALL

#             SELECT sed.item_code, sed.t_warehouse AS warehouse,

#                    sed.custom_physical_location AS physical_location,

#                    sed.custom_rack AS rack,

#                    COALESCE(sed.custom_shelf, '') AS shelf,

#                    COALESCE(sed.custom_bin, '') AS bin_name,

#                    sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') = ''

#               AND COALESCE(sed.t_warehouse, '') != ''

#               AND COALESCE(sed.custom_physical_location, '') != ''

#               AND COALESCE(sed.custom_rack, '') != ''

#             UNION ALL

#             SELECT sed.item_code, sed.t_warehouse AS warehouse,

#                    sed.custom_target_physical_location AS physical_location,

#                    sed.custom_target_rack AS rack,

#                    COALESCE(sed.custom_target_shelf, '') AS shelf,

#                    COALESCE(sed.custom_target_bin, '') AS bin_name,

#                    sed.transfer_qty AS qty_change

#             FROM `tabStock Entry Detail` sed

#             INNER JOIN `tabStock Entry` se ON se.name = sed.parent

#             WHERE se.docstatus = 1

#               AND COALESCE(sed.s_warehouse, '') != ''

#               AND COALESCE(sed.t_warehouse, '') != ''

#               AND COALESCE(sed.custom_target_physical_location, '') != ''

#               AND COALESCE(sed.custom_target_rack, '') != ''

#         ) m

#         INNER JOIN `tabItem` i ON i.name = m.item_code

#         WHERE {conditions}

#         GROUP BY m.item_code, i.stock_uom

#         ORDER BY m.item_code

#         """.format(conditions=" AND ".join(conditions)),

#         params,

#         as_dict=True,

#     )

# def _build_capacity_summary(scope, name, warehouse, physical_location,

#                             rack, shelf=None, bin_name=None):

#     """Shared read-only summary; checks parent limits, not child duplicates."""

#     rack_doc = frappe.get_doc("Rack Master", rack)

#     rack_limit = flt(rack_doc.capacity)

#     if rack_limit <= 0:

#         frappe.throw(_("Rack {0} must have a positive capacity.").format(rack))

#     _capacity_location(warehouse, physical_location, rack, shelf, bin_name)

#     shelf_limit = 0.0

#     if shelf is not None:

#         shelf_doc = frappe.get_doc("Shelf Master", shelf)

#         if shelf_doc.rack != rack:

#             frappe.throw(_("Shelf {0} does not belong to Rack {1}.").format(shelf, rack))

#         shelf_limit = flt(shelf_doc.capacity)

#     bin_limit = 0.0

#     if bin_name is not None:

#         bin_doc = frappe.get_doc("Bin Master", bin_name)

#         if bin_doc.rack != rack or (bin_doc.shelf or "") != (shelf or ""):

#             frappe.throw(_("Bin {0} does not belong to the selected Rack/Shelf.").format(bin_name))

#         bin_limit = flt(bin_doc.capacity)

#     rows = _capacity_stock_rows(warehouse, physical_location, rack, shelf, bin_name)

#     unsupported = [

#         {"item_code": x.item_code, "stock_uom": x.stock_uom}

#         for x in rows if x.stock_uom not in CAPACITY_UOMS

#     ]

#     negative = [

#         {"item_code": x.item_code, "balance_qty": flt(x.balance_qty)}

#         for x in rows if flt(x.balance_qty) < -EPSILON

#     ]

#     occupied = sum(

#         flt(x.balance_qty) for x in rows if x.stock_uom in CAPACITY_UOMS

#     )

#     # Inherited capacity is NOT a new independent allowance per child.
#     own_limit = (bin_limit if scope == "Bin" else

#                  shelf_limit if scope == "Shelf" else rack_limit)

#     if own_limit <= 0:

#         own_limit = shelf_limit if scope == "Bin" and shelf_limit > 0 else rack_limit

#         inherited = scope != "Rack"

#     else:

#         inherited = False

#     # Available shared parent capacity is based on ALL children, not this child.
#     rack_rows = rows if scope == "Rack" else _capacity_stock_rows(

#         warehouse, physical_location, rack

#     )

#     rack_occupied = sum(

#         flt(x.balance_qty) for x in rack_rows if x.stock_uom in CAPACITY_UOMS

#     )

#     shelf_occupied = None

#     if scope == "Bin" and shelf_limit > 0:

#         shelf_rows = _capacity_stock_rows(

#             warehouse, physical_location, rack, shelf

#         )

#         shelf_occupied = sum(

#             flt(x.balance_qty) for x in shelf_rows if x.stock_uom in CAPACITY_UOMS

#         )

#     # A bin with no own limit inherits the remaining capacity of its
#     # nearest independently limited ancestor, not "limit - bin occupancy".
#     if inherited:

#         remaining = (shelf_limit - shelf_occupied

#                      if scope == "Bin" and shelf_limit > 0

#                      else rack_limit - rack_occupied)

#     else:

#         remaining = own_limit - occupied

#         if scope != "Rack":

#             remaining = min(remaining, rack_limit - rack_occupied)

#             if scope == "Bin" and shelf_limit > 0:

#                 remaining = min(remaining, shelf_limit - shelf_occupied)

#     return {

#         "scope": scope,

#         "name": name,

#         "warehouse": warehouse,

#         "physical_location": physical_location,

#         "rack": rack,

#         "shelf": shelf or "",

#         "bin": bin_name or "",

#         "capacity_slots": own_limit,

#         "capacity_is_inherited": inherited,

#         "occupied_slots": occupied,

#         "available_slots": remaining,

#         "utilization_percent": round(occupied * 100 / own_limit, 2),

#         "rack_capacity_slots": rack_limit,

#         "rack_occupied_slots": rack_occupied,

#         "items": [

#             {"item_code": x.item_code, "stock_uom": x.stock_uom,

#              "balance_qty": flt(x.balance_qty)} for x in rows

#         ],

#         "supported_uoms": list(CAPACITY_UOMS),

#         "unsupported_uoms": unsupported,

#         "negative_item_balances": negative,

#         "complete_for_enforcement": False,

#         "note": "Read-only; Stock Entry-derived recorded stock only. "

#                 "Historical/unallocated stock and other voucher types are excluded. "

#                 "Inherited child capacity is shared at its parent level.",

#     }

# @frappe.whitelist()

# def get_rack_capacity_summary(warehouse, physical_location, rack):

#     frappe.only_for(("Stock Manager", "System Manager"))

#     return _build_capacity_summary(

#         "Rack", rack, warehouse, physical_location, rack

#     )

# @frappe.whitelist()

# def get_shelf_capacity_summary(warehouse, physical_location, rack, shelf):

#     frappe.only_for(("Stock Manager", "System Manager"))

#     return _build_capacity_summary(

#         "Shelf", shelf, warehouse, physical_location, rack, shelf=shelf

#     )

# @frappe.whitelist()

# def get_bin_capacity_summary(warehouse, physical_location, rack, shelf, bin_name):

#     frappe.only_for(("Stock Manager", "System Manager"))

#     return _build_capacity_summary(

#         "Bin", bin_name, warehouse, physical_location, rack,

#         shelf=shelf or "", bin_name=bin_name

#     )

# # ---------------------------------------------------------
# # 11. CAPACITY ENFORCEMENT FOR TRACKED STOCK ENTRY MOVEMENTS
# # ---------------------------------------------------------
# # Important: this is enforcement against Stock Entry-RECORDED allocations,
# # not a guarantee that historical/unallocated warehouse stock fits.
# # Only count-based Stock UOM Nos and Set are supported (1 unit = 1 slot).
# # Other voucher types still require separate integration.
# def _capacity_totals(warehouse, physical_location, rack, shelf=None, bin_name=None):

#     """Actual recorded occupancy for this subtree; refuse unreliable counts."""

#     rows = _capacity_stock_rows(warehouse, physical_location, rack, shelf, bin_name)

#     unsupported = [r for r in rows if r.stock_uom not in CAPACITY_UOMS and

#                    abs(flt(r.balance_qty)) > EPSILON]

#     negatives = [r for r in rows if flt(r.balance_qty) < -EPSILON]

#     if unsupported:

#         frappe.throw(_("Cannot enforce capacity for {0}: unsupported Stock UOM(s): {1}. "

#                        "Supported: Nos, Set.").format(

#             rack, ", ".join(sorted({r.stock_uom for r in unsupported}))

#         ), title=_("Capacity Check Incomplete"))

#     if negatives:

#         frappe.throw(_("Cannot enforce capacity for {0}: recorded stock has "

#                        "negative item balances. Reconcile the physical allocation first.").format(rack),

#                      title=_("Capacity Check Incomplete"))

#     return sum(flt(r.balance_qty) for r in rows)

# def check_stock_entry_capacity(doc, lock=False):

#     """Check maximum projected occupancy of Rack, Shelf and Bin.

#     Net signed movements are aggregated across the entire document, including

#     multiple rows, so splits cannot bypass capacity. This does not change stock.

#     For before_submit, lock affected Rack Master rows until the transaction ends.

#     """

#     if not doc.items:

#         frappe.throw(_("Stock Entry requires at least one Item."))

#     effects = {}

#     incoming_paths = set()

#     def record(path, qty):

#         if not path or not qty:

#             return

#         key = (path["warehouse"], path["physical_location"], path["rack"],

#                path["shelf"], path["bin"])

#         effects[key] = effects.get(key, 0.0) + qty

#         if qty > 0:

#             incoming_paths.add(key)

#     for row in doc.items:

#         qty = flt(row.transfer_qty)

#         if qty <= 0:

#             frappe.throw(_("Row {0}: Stock UOM quantity must be positive.").format(row.idx))

#         source_warehouse = row.s_warehouse or ""

#         target_warehouse = row.t_warehouse or ""

#         if not source_warehouse and not target_warehouse:

#             frappe.throw(_("Row {0}: Source or Target Warehouse required.").format(row.idx))

#         # Require compatible UOM for all rows being capacity-counted.
#         stock_uom = frappe.db.get_value("Item", row.item_code, "stock_uom")

#         if stock_uom not in CAPACITY_UOMS:

#             frappe.throw(_("Row {0}: Item {1} has Stock UOM {2}; capacity "

#                            "supports only Nos and Set.").format(

#                 row.idx, row.item_code, stock_uom or "?"),

#                 title=_("Unsupported Capacity UOM"))

#         if source_warehouse:

#             source = validate_location_path(row, source_warehouse,

#                                             "Source Warehouse", target=False)

#             record(source, -qty)

#         if target_warehouse:

#             # Inward-only uses the existing four fields; transfers use target fields.
#             target = validate_location_path(

#                 row, target_warehouse, "Target Warehouse",

#                 target=bool(source_warehouse)

#             )

#             record(target, qty)

#     if not incoming_paths:

#         return {"valid": True, "capacity_checked": False,

#                 "message": "No incoming capacity to check."}

#     # In a submit transaction, serialize checks among submissions using THIS hook.
#     # Other voucher types are not covered by this lock.
#     if lock:

#         for rack in sorted({key[2] for key in incoming_paths}):

#             frappe.db.sql("SELECT name FROM `tabRack Master` WHERE name = %s FOR UPDATE", rack)

#     def net(warehouse, location, rack, shelf=None, bin_name=None):

#         total = 0.0

#         for (w, l, r, s, b), delta in effects.items():

#             if (w, l, r) != (warehouse, location, rack):

#                 continue

#             if shelf is not None and shelf != s:

#                 continue

#             if bin_name is not None and bin_name != b:

#                 continue

#             total += delta

#         return total

#     checked = set()

#     checks = []

#     for warehouse, location, rack, shelf, bin_name in sorted(incoming_paths):

#         levels = [("Rack", rack, None, None)]

#         if shelf:

#             levels.append(("Shelf", shelf, shelf, None))

#         if bin_name:

#             levels.append(("Bin", bin_name, shelf, bin_name))

#         for scope, name, scope_shelf, scope_bin in levels:

#             scope_key = (warehouse, location, rack, scope_shelf, scope_bin)

#             if scope_key in checked:

#                 continue

#             checked.add(scope_key)

#             _capacity_location(warehouse, location, rack, scope_shelf, scope_bin)

#             rack_limit = flt(frappe.db.get_value("Rack Master", rack, "capacity"))

#             if rack_limit <= 0:

#                 frappe.throw(_("Rack {0} has no valid capacity.").format(rack))

#             limit = rack_limit

#             independently_limited = scope == "Rack"

#             if scope == "Shelf":

#                 configured = flt(frappe.db.get_value("Shelf Master", scope_shelf, "capacity"))

#                 if configured > 0:

#                     limit, independently_limited = configured, True

#             if scope == "Bin":

#                 configured = flt(frappe.db.get_value("Bin Master", scope_bin, "capacity"))

#                 if configured > 0:

#                     limit, independently_limited = configured, True

#             # For inherited Shelf/Bin limits, parent checks do the work; do not
#             # allocate a full Rack allowance independently to each child.
#             if not independently_limited:

#                 continue

#             occupied = _capacity_totals(warehouse, location, rack,

#                                         scope_shelf, scope_bin)

#             change = net(warehouse, location, rack, scope_shelf, scope_bin)

#             projected = occupied + change

#             if projected > limit + EPSILON:

#                 frappe.throw(

#                     _("{0} capacity exceeded: {1}. Warehouse: {2}. "

#                       "Maximum: {3}, Occupied: {4}, "

#                       "Net incoming: {5}, Available: {6}, Projected: {7}.").format(

#                         scope, name, warehouse, limit, occupied,

#                         change, max(0, limit - occupied), projected

#                     ),

#                     title=_("Storage Capacity Exceeded")

#                 )

#             checks.append({"scope": scope, "name": name, "capacity": limit,

#                            "occupied": occupied, "net_change": change,

#                            "projected": projected})

#     return {"valid": True, "capacity_checked": True, "checks": checks,

#             "complete_for_enforcement": False,

#             "note": "Enforced only against current app's recorded Stock Entry bin stock; "

#                     "historical/unallocated stock and other vouchers are excluded."}

# def test_stock_entry_capacity(stock_entry):

#     """Read-only capacity validation for a saved Draft Stock Entry."""

#     return check_stock_entry_capacity(_get_test_draft(stock_entry), lock=False)

# # ---------------------------------------------------------
# # 12. CANCELLATION SAFETY - ADDITIVE; NO CORE ERPNext OVERRIDES
# # ---------------------------------------------------------
# # The document is still submitted while before_cancel runs. The existing
# # calculate_bin_balance() and _capacity_totals() therefore INCLUDE its
# # movements. A cancellation projects the NEGATIVE of each movement.


# def _cancellation_effects(doc):
#     """Aggregate reversing movements by full physical path and item."""
#     effects = {}
#     for row in doc.items or []:
#         qty = flt(row.transfer_qty)
#         if qty <= EPSILON:
#             frappe.throw(_("Row {0}: Stock UOM quantity must be positive.").format(row.idx))

#         source_warehouse = row.s_warehouse or ""
#         target_warehouse = row.t_warehouse or ""
#         if not source_warehouse and not target_warehouse:
#             frappe.throw(_("Row {0}: Source or Target Warehouse is required.").format(row.idx))

#         # An original OUT (-qty) is undone by an IN (+qty).
#         if source_warehouse:
#             src = validate_location_path(row, source_warehouse, "Source Warehouse")
#             key = _path_key(src)
#             effects[key] = effects.get(key, 0.0) + qty

#         # An original IN (+qty) is undone by an OUT (-qty).
#         if target_warehouse:
#             dst = validate_location_path(
#                 row, target_warehouse, "Target Warehouse",
#                 target=bool(source_warehouse),
#             )
#             key = _path_key(dst)
#             effects[key] = effects.get(key, 0.0) - qty

#     return effects


# def validate_stock_entry_cancellation(doc, lock=False):
#     """Read-only projection of bin stock after reversing a submitted entry.

#     The 'lock' option serializes this app's checks on affected Rack Master rows
#     when used by the before_cancel hook. It cannot guard stock transactions
#     made outside this app or replace ERPNext's native cancellation checks.
#     """
#     # if doc.docstatus != 1:
#     #     frappe.throw(_("Only Submitted Stock Entries can be checked for cancellation."))

#     # During ERPNext cancellation, the in-memory docstatus may already be 2.
# # Check the persisted status instead, which should still be Submitted (1).

#     stored_docstatus = frappe.db.get_value(
#         "Stock Entry",
#         doc.name,
#         "docstatus"
#     )

#     if stored_docstatus != 1:
#         frappe.throw(
#             _("Only Submitted Stock Entries can be checked for cancellation.")
#         )

#     effects = _cancellation_effects(doc)
#     if not effects:
#         return {"valid": True, "stock_entry": doc.name, "checks": []}

#     # Order locks deterministically to avoid interleaved check/write races
#     # between this app's Stock Entry operations.
#     if lock:
#         for rack in sorted({key[2] for key in effects}):
#             frappe.db.sql(
#                 "SELECT name FROM `tabRack Master` WHERE name = %s FOR UPDATE",
#                 (rack,),
#             )

#     # First check per-item nonnegative balances across ALL affected paths.
#     balance_checks = []
#     for key, change in sorted(effects.items()):
#         warehouse, location, rack, shelf, bin_name, item_code = key
#         current = calculate_bin_balance(
#             warehouse, location, rack, shelf, bin_name, item_code
#         )
#         projected = current + change
#         if projected < -EPSILON:
#             frappe.throw(
#                 _("Cannot cancel Stock Entry {0}: Bin stock would become negative. "
#                   "Item: {1}; Warehouse: {2}; Rack: {3}; Shelf: {4}; "
#                   "Bin: {5}; Current: {6}; Cancellation change: {7}; "
#                   "Projected: {8}.").format(
#                     doc.name, item_code, warehouse, rack, shelf or "-",
#                     bin_name or "-", current, change, projected,
#                 ),
#                 title=_("Bin Stock Cancellation Blocked"),
#             )
#         balance_checks.append({
#             "warehouse": warehouse, "physical_location": location,
#             "rack": rack, "shelf": shelf, "bin": bin_name,
#             "item_code": item_code, "current": current,
#             "change": change, "projected": projected,
#         })

#     # Capacity only needs checking for locations receiving stock on reversal.
#     # Sum per-item changes before checking capacity, to avoid false positives
#     # when the same cancellation also takes stock out of the same Rack/Shelf.
#     path_deltas = {}
#     for (w, loc, rack, shelf, bin_name, _item), qty in effects.items():
#         path = (w, loc, rack, shelf, bin_name)
#         path_deltas[path] = path_deltas.get(path, 0.0) + qty

#     def net_at(w, loc, rack, shelf=None, bin_name=None):
#         return sum(
#             delta for (pw, pl, pr, ps, pb), delta in path_deltas.items()
#             if (pw, pl, pr) == (w, loc, rack)
#             and (shelf is None or ps == shelf)
#             and (bin_name is None or pb == bin_name)
#         )

#     checked_levels = set()
#     capacity_checks = []
#     for w, loc, rack, shelf, bin_name in sorted(path_deltas):
#         levels = [("Rack", rack, None, None)]
#         if shelf:
#             levels.append(("Shelf", shelf, shelf, None))
#         if bin_name:
#             levels.append(("Bin", bin_name, shelf, bin_name))

#         for scope, name, level_shelf, level_bin in levels:
#             scope_key = (w, loc, rack, level_shelf, level_bin)
#             if scope_key in checked_levels:
#                 continue
#             checked_levels.add(scope_key)

#             change = net_at(w, loc, rack, level_shelf, level_bin)
#             # A zero/negative net effect cannot make this level exceed capacity.
#             if change <= EPSILON:
#                 continue

#             _capacity_location(w, loc, rack, level_shelf, level_bin)
#             rack_limit = flt(frappe.db.get_value("Rack Master", rack, "capacity"))
#             if rack_limit <= 0:
#                 frappe.throw(_("Rack {0} has no valid capacity.").format(rack))

#             if scope == "Rack":
#                 limit = rack_limit
#             elif scope == "Shelf":
#                 limit = flt(frappe.db.get_value("Shelf Master", level_shelf, "capacity"))
#             else:
#                 limit = flt(frappe.db.get_value("Bin Master", level_bin, "capacity"))

#             # Zero child limit is inherited/shared. Ancestor is checked once,
#             # not treated as an independent per-child full allowance.
#             if scope != "Rack" and limit <= 0:
#                 continue

#             current = _capacity_totals(w, loc, rack, level_shelf, level_bin)
#             projected = current + change
#             if projected > limit + EPSILON:
#                 frappe.throw(
#                     _("Cannot cancel Stock Entry {0}: {1} capacity would be "
#                       "exceeded at {2}. Warehouse: {3}; Maximum: {4}; "
#                       "Occupied: {5}; Cancellation net incoming: {6}; "
#                       "Projected: {7}.").format(
#                         doc.name, scope, name, w, limit, current,
#                         change, projected,
#                     ),
#                     title=_("Storage Capacity Cancellation Blocked"),
#                 )
#             capacity_checks.append({
#                 "scope": scope, "name": name, "warehouse": w,
#                 "capacity": limit, "occupied": current,
#                 "net_change": change, "projected": projected,
#             })

#     return {
#         "valid": True,
#         "stock_entry": doc.name,
#         "stock_entry_type": doc.stock_entry_type,
#         "checked_paths": len(balance_checks),
#         "balance_checks": balance_checks,
#         "capacity_checks": capacity_checks,
#         "message": "Cancellation bin-stock and capacity checks passed.",
#         "note": "Stock Entry-derived physical allocations only; native ERPNext "
#                 "cancellation rules still apply.",
#     }


# def before_cancel_stock_entry(doc, method=None):
#     """Add physical-bin safety before ERPNext performs standard cancellation."""
#     validate_stock_entry_cancellation(doc, lock=True)


# def test_stock_entry_cancellation(stock_entry):
#     """Read-only check; DOES NOT cancel or edit a Stock Entry."""
#     doc = frappe.get_doc("Stock Entry", stock_entry)
#     doc.check_permission("read")
#     return validate_stock_entry_cancellation(doc, lock=False)




import frappe

from frappe import _

from frappe.utils import flt

SOURCE_FIELDS = (

    "custom_physical_location", "custom_rack", "custom_shelf", "custom_bin"

)

TARGET_FIELDS = (

    "custom_target_physical_location", "custom_target_rack",

    "custom_target_shelf", "custom_target_bin"

)

EPSILON = 0.000001

def _has_values(row, fields):

    return any(row.get(field) for field in fields)

def _path_key(path):

    return (

        path["warehouse"], path["physical_location"], path["rack"],

        path["shelf"], path["bin"], path["item_code"]

    )

def validate_location_path(row, warehouse, warehouse_label, target=False):

    """Validate either physical path against the actual row warehouse."""

    fields = TARGET_FIELDS if target else SOURCE_FIELDS

    location_name = row.get(fields[0])

    rack_name = row.get(fields[1])

    shelf_name = row.get(fields[2]) or ""

    bin_name = row.get(fields[3]) or ""

    if not warehouse:

        frappe.throw(_("Row {0}: {1} is required.").format(row.idx, warehouse_label))

    if not location_name or not rack_name:

        frappe.throw(

            _("Row {0}: {1} Physical Location and Rack are required.").format(

                row.idx, "Target" if target else "Source/Existing"

            )

        )

    location = frappe.get_doc("Bin Master Location", location_name)

    location.check_permission("read")

    if location.warehouse != warehouse:

        frappe.throw(

            _("Row {0}: {1} location belongs to {2}, but {1} is {3}.").format(

                row.idx, warehouse_label, location.warehouse, warehouse

            )

        )

    found = any(

        p.rack == rack_name

        and (p.shelf or "") == shelf_name

        and (p.bin or "") == bin_name

        for p in (location.physical_locations or [])

    )

    if not found:

        frappe.throw(

            _("Row {0}: Rack/Shelf/Bin combination is not configured under {1}.").format(

                row.idx, location_name

            )

        )

    rack = frappe.get_doc("Rack Master", rack_name)

    if rack.has_shelf:

        if not shelf_name:

            frappe.throw(_("Row {0}: Shelf is required.").format(row.idx))

    elif shelf_name or bin_name:

        frappe.throw(_("Row {0}: Rack does not allow Shelf/Bin.").format(row.idx))

    if shelf_name:

        shelf = frappe.get_doc("Shelf Master", shelf_name)

        if shelf.rack != rack_name:

            frappe.throw(_("Row {0}: Shelf belongs to another Rack.").format(row.idx))

        if shelf.has_bin:

            if not bin_name:

                frappe.throw(_("Row {0}: Bin is required.").format(row.idx))

        elif bin_name:

            frappe.throw(_("Row {0}: Shelf does not allow Bin.").format(row.idx))

    if bin_name:

        bin_doc = frappe.get_doc("Bin Master", bin_name)

        if bin_doc.rack != rack_name or (bin_doc.shelf or "") != shelf_name:

            frappe.throw(_("Row {0}: Incorrect Rack/Shelf/Bin hierarchy.").format(row.idx))

    return {

        "warehouse": warehouse,

        "physical_location": location_name,

        "rack": rack_name,

        "shelf": shelf_name,

        "bin": bin_name,

        "item_code": row.item_code,

    }

def calculate_bin_balance(warehouse, physical_location, rack, shelf, bin_name, item_code):

    """Net recorded quantity in Stock UOM, including supported stock documents.

    Outward or transfer source: existing four custom fields (-qty).

    Inward-only destination: existing four custom fields (+qty).

    Transfer destination: four custom_target_* fields (+qty).

    Only docstatus=1 rows count, so cancelled entries are excluded.

    Historical unallocated stock and unsupported voucher DocTypes are excluded.

    """

    params = {

        "warehouse": warehouse,

        "physical_location": physical_location,

        "rack": rack,

        "shelf": shelf or "",

        "bin_name": bin_name or "",

        "item_code": item_code,

    }

    result = frappe.db.sql(

        """

        SELECT COALESCE(SUM(movement.qty_change), 0) AS balance_qty

        FROM (

            -- Source deduction: any row with a Source Warehouse

            SELECT -sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') = %(warehouse)s

              AND sed.item_code = %(item_code)s

              AND sed.custom_physical_location = %(physical_location)s

              AND sed.custom_rack = %(rack)s

              AND COALESCE(sed.custom_shelf, '') = %(shelf)s

              AND COALESCE(sed.custom_bin, '') = %(bin_name)s

            UNION ALL

            -- Inward-only row: existing fields identify destination

            SELECT sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') = ''

              AND sed.t_warehouse = %(warehouse)s

              AND sed.item_code = %(item_code)s

              AND sed.custom_physical_location = %(physical_location)s

              AND sed.custom_rack = %(rack)s

              AND COALESCE(sed.custom_shelf, '') = %(shelf)s

              AND COALESCE(sed.custom_bin, '') = %(bin_name)s

            UNION ALL

            -- Transfer destination: target fields identify destination

            SELECT sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') != ''

              AND sed.t_warehouse = %(warehouse)s

              AND sed.item_code = %(item_code)s

              AND sed.custom_target_physical_location = %(physical_location)s

              AND sed.custom_target_rack = %(rack)s

              AND COALESCE(sed.custom_target_shelf, '') = %(shelf)s

              AND COALESCE(sed.custom_target_bin, '') = %(bin_name)s

        ) movement

        """,

        params,

        as_dict=True,

    )

    # Preserve existing Stock Entry balance and add other submitted stock vouchers.
    stock_entry_balance = flt(result[0].balance_qty) if result else 0.0

    from warehouse_bin_manager.stock_document_integration import external_stock_rows

    external_rows = external_stock_rows(
        warehouse=warehouse,
        location=physical_location,
        rack=rack,
        shelf=shelf or "",
        bin_name=bin_name or "",
        item_code=item_code,
    )
    # external_balance = sum(flt(row["balance_qty"]) for row in external_rows)
    # return stock_entry_balance + external_balance

    external_balance = sum(
    flt(row["balance_qty"])
    for row in external_rows
)

    # Include submitted Stock Reconciliation adjustments.
    from warehouse_bin_manager.stock_reconciliation_integration import (
        reconciliation_stock_rows,
    )

    reconciliation_rows = reconciliation_stock_rows(
        warehouse=warehouse,
        location=physical_location,
        rack=rack,
        shelf=shelf or "",
        bin_name=bin_name or "",
        item_code=item_code,
    )

    reconciliation_balance = sum(
        flt(row["balance_qty"])
        for row in reconciliation_rows
    )

    return (
        stock_entry_balance
        + external_balance
        + reconciliation_balance
    )

def validate_stock_entry_locations(doc):

    """Validate all Stock Entry types by each item's source/target warehouses.

    This is intentionally strict: if a row moves stock, a bin location is

    required. Document totals are checked in Stock UOM; multiple source rows

    cannot collectively consume more than the recorded bin balance.

    """

    if not doc.items:

        frappe.throw(_("Stock Entry requires at least one Item."))

    available = {}

    requested_out = {}

    validated = 0

    movement_counts = {"inward": 0, "outward": 0, "transfer": 0}

    for row in doc.items:

        qty = flt(row.transfer_qty)

        if not row.item_code or flt(row.qty) <= 0 or qty <= 0:

            frappe.throw(

                _("Row {0}: Valid Item, Quantity and Stock UOM quantity required.").format(row.idx)

            )

        # Stock Entry Detail has the definitive movement direction per row.
        source_warehouse = row.s_warehouse or ""

        target_warehouse = row.t_warehouse or ""

        has_source = bool(source_warehouse)

        has_target = bool(target_warehouse)

        if not has_source and not has_target:

            frappe.throw(

                _("Row {0}: Source Warehouse or Target Warehouse is required.").format(row.idx)

            )

        if has_source and has_target and source_warehouse == target_warehouse:

            frappe.throw(

                _("Row {0}: Same-Warehouse bin transfer is not implemented. "

                  "Use different warehouses for this Stock Entry; do not use "

                  "a fake warehouse movement for bin relocation.").format(row.idx)

            )

        if has_source:

            source = validate_location_path(

                row, source_warehouse, "Source Warehouse", target=False

            )

            movement_counts["outward"] += 1

        else:

            # No source: existing fields are the receipt destination.
            source = None

            validate_location_path(

                row, target_warehouse, "Target Warehouse", target=False

            )

            movement_counts["inward"] += 1

        if has_source and has_target:

            target = validate_location_path(

                row, target_warehouse, "Target Warehouse", target=True

            )

            movement_counts["transfer"] += 1

        else:

            target = None

            if _has_values(row, TARGET_FIELDS):

                frappe.throw(

                    _("Row {0}: Target-specific bin fields are only for transfer rows "

                      "having both Source and Target Warehouses.").format(row.idx)

                )

        if source:

            key = _path_key(source)

            if key not in available:

                available[key] = calculate_bin_balance(

                    source["warehouse"], source["physical_location"],

                    source["rack"], source["shelf"], source["bin"],

                    source["item_code"]

                )

            requested_out[key] = requested_out.get(key, 0.0) + qty

            if requested_out[key] > available[key] + EPSILON:

                frappe.throw(

                    _("Row {0}: Insufficient recorded bin stock. Item: {1}, "

                      "Warehouse: {2}, Rack: {3}, Shelf: {4}, Bin: {5}. "

                      "Available: {6}; Total requested in this document: {7}.").format(

                        row.idx, row.item_code, source_warehouse, source["rack"],

                        source["shelf"] or "-", source["bin"] or "-",

                        available[key], requested_out[key]

                    ),

                    title=_("Insufficient Bin Stock"),

                )

        validated += 1

    return {

        "valid": True,

        "stock_entry": doc.name,

        "stock_entry_type": doc.stock_entry_type,

        "validated_rows": validated,

        "movement_counts": movement_counts,

        "message": "Stock Entry physical location validation successful.",

    }

def validate_material_receipt(doc):

    if doc.stock_entry_type != "Material Receipt":

        frappe.throw(_("This validation supports Material Receipt only."))

    result = validate_stock_entry_locations(doc)

    result["message"] = "Material Receipt location validation successful."

    return result

def validate_material_issue(doc):

    if doc.stock_entry_type != "Material Issue":

        frappe.throw(_("This validation supports Material Issue only."))

    result = validate_stock_entry_locations(doc)

    result["message"] = "Material Issue bin stock validation successful."

    return result

def validate_material_transfer(doc):

    if doc.stock_entry_type != "Material Transfer":

        frappe.throw(_("This validation supports Material Transfer only."))

    result = validate_stock_entry_locations(doc)

    result["message"] = "Material Transfer bin stock validation successful."

    return result

def before_submit_stock_entry(doc, method=None):

    """Validate physical movements and tracked quantity-capacity limits."""

    validate_stock_entry_locations(doc)

    check_stock_entry_capacity(doc, lock=True)

def _get_test_draft(stock_entry):

    doc = frappe.get_doc("Stock Entry", stock_entry)

    doc.check_permission("read")

    if doc.docstatus != 0:

        frappe.throw(_("Only Draft Stock Entries can be tested."))

    return doc

def test_stock_entry(stock_entry):

    """Read-only test for any Stock Entry type."""

    return validate_stock_entry_locations(_get_test_draft(stock_entry))

def test_material_receipt(stock_entry):

    return validate_material_receipt(_get_test_draft(stock_entry))

def test_material_issue(stock_entry):

    return validate_material_issue(_get_test_draft(stock_entry))

def test_material_transfer(stock_entry):

    return validate_material_transfer(_get_test_draft(stock_entry))

@frappe.whitelist()

def get_bin_inward_summary(warehouse=None, item_code=None):

    """Backward-compatible Material Receipt inward history (not net balance)."""

    frappe.only_for(("Stock Manager", "System Manager"))

    filters = {"warehouse": warehouse, "item_code": item_code}

    conditions = [

        "se.docstatus = 1",

        "se.stock_entry_type = 'Material Receipt'",

        "sed.custom_physical_location IS NOT NULL",

        "sed.custom_physical_location != ''",

        "sed.custom_rack IS NOT NULL",

        "sed.custom_rack != ''",

    ]

    if warehouse:

        conditions.append("sed.t_warehouse = %(warehouse)s")

    if item_code:

        conditions.append("sed.item_code = %(item_code)s")

    return frappe.db.sql(

        """

        SELECT sed.t_warehouse AS warehouse,

               sed.custom_physical_location AS physical_location,

               sed.custom_rack AS rack,

               sed.custom_shelf AS shelf,

               sed.custom_bin AS bin,

               sed.item_code,

               SUM(sed.transfer_qty) AS inward_qty

        FROM `tabStock Entry Detail` sed

        INNER JOIN `tabStock Entry` se ON se.name = sed.parent

        WHERE {conditions}

        GROUP BY sed.t_warehouse, sed.custom_physical_location,

                 sed.custom_rack, sed.custom_shelf, sed.custom_bin, sed.item_code

        ORDER BY sed.t_warehouse, sed.custom_rack, sed.custom_shelf,

                 sed.custom_bin, sed.item_code

        """.format(conditions=" AND ".join(conditions)),

        filters,

        as_dict=True,

    )

@frappe.whitelist()

def get_bin_stock_balance(warehouse, physical_location, rack, item_code,

                          shelf=None, bin_name=None):

    """Stock Entry-derived bin balance, NOT total ERPNext Warehouse stock."""

    frappe.only_for(("Stock Manager", "System Manager"))

    balance = calculate_bin_balance(

        warehouse, physical_location, rack, shelf or "", bin_name or "", item_code

    )

    return {

        "warehouse": warehouse,

        "physical_location": physical_location,

        "rack": rack,

        "shelf": shelf or "",

        "bin": bin_name or "",

        "item_code": item_code,

        "balance_qty": balance,

    }

def check_stock_entry_hook():

    hooks = frappe.get_hooks("doc_events")

    handlers = hooks.get("Stock Entry", {}).get("before_submit", [])

    expected = (

        "warehouse_bin_manager.stock_entry_integration."

        "before_submit_stock_entry"

    )

    return {

        "hook_registered": expected in handlers,

        "before_submit_hooks": handlers,

    }

# ---------------------------------------------------------
# 10. READ-ONLY QUANTITY CAPACITY SUMMARIES
# ---------------------------------------------------------
# One Stock UOM "Nos" or "Set" = one capacity slot for testing.
# A zero/blank child capacity means there is no independent child limit;
# the parent limit is shared across children.
# These reports do NOT yet block submission. Only submitted Stock Entries
# with fields from this app are included. Other voucher types and old
# unallocated physical stock are NOT included.
CAPACITY_UOMS = ("Nos", "Set")

def _capacity_location(warehouse, physical_location, rack, shelf=None, bin_name=None):

    """Check requested path actually belongs to its physical location."""

    location = frappe.get_doc("Bin Master Location", physical_location)

    location.check_permission("read")

    if location.warehouse != warehouse:

        frappe.throw(_("Physical Location {0} does not belong to {1}.").format(

            physical_location, warehouse

        ))

    paths = location.physical_locations or []

    if not any(

        p.rack == rack

        and (shelf is None or (p.shelf or "") == shelf)

        and (bin_name is None or (p.bin or "") == bin_name)

        for p in paths

    ):

        frappe.throw(_("Requested Rack/Shelf/Bin is not configured under {0}.").format(

            physical_location

        ))

def _capacity_stock_rows(warehouse, physical_location, rack, shelf=None, bin_name=None):

    """Aggregate signed quantities by item/UOM for one physical path or subtree.

    Source row: -qty. Inward-only row: +qty at existing path.

    Transfer target row: +qty at custom_target path.

    SQL intentionally matches only this app's complete location identifiers.

    """

    params = {

        "warehouse": warehouse,

        "physical_location": physical_location,

        "rack": rack,

        "shelf": shelf,

        "bin_name": bin_name,

    }

    conditions = [

        "m.warehouse = %(warehouse)s",

        "m.physical_location = %(physical_location)s",

        "m.rack = %(rack)s",

    ]

    if shelf is not None:

        conditions.append("m.shelf = %(shelf)s")

    if bin_name is not None:

        conditions.append("m.bin_name = %(bin_name)s")

    stock_entry_rows = frappe.db.sql(

        """

        SELECT m.item_code, i.stock_uom, SUM(m.qty_change) AS balance_qty

        FROM (

            SELECT sed.item_code, sed.s_warehouse AS warehouse,

                   sed.custom_physical_location AS physical_location,

                   sed.custom_rack AS rack,

                   COALESCE(sed.custom_shelf, '') AS shelf,

                   COALESCE(sed.custom_bin, '') AS bin_name,

                   -sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') != ''

              AND COALESCE(sed.custom_physical_location, '') != ''

              AND COALESCE(sed.custom_rack, '') != ''

            UNION ALL

            SELECT sed.item_code, sed.t_warehouse AS warehouse,

                   sed.custom_physical_location AS physical_location,

                   sed.custom_rack AS rack,

                   COALESCE(sed.custom_shelf, '') AS shelf,

                   COALESCE(sed.custom_bin, '') AS bin_name,

                   sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') = ''

              AND COALESCE(sed.t_warehouse, '') != ''

              AND COALESCE(sed.custom_physical_location, '') != ''

              AND COALESCE(sed.custom_rack, '') != ''

            UNION ALL

            SELECT sed.item_code, sed.t_warehouse AS warehouse,

                   sed.custom_target_physical_location AS physical_location,

                   sed.custom_target_rack AS rack,

                   COALESCE(sed.custom_target_shelf, '') AS shelf,

                   COALESCE(sed.custom_target_bin, '') AS bin_name,

                   sed.transfer_qty AS qty_change

            FROM `tabStock Entry Detail` sed

            INNER JOIN `tabStock Entry` se ON se.name = sed.parent

            WHERE se.docstatus = 1

              AND COALESCE(sed.s_warehouse, '') != ''

              AND COALESCE(sed.t_warehouse, '') != ''

              AND COALESCE(sed.custom_target_physical_location, '') != ''

              AND COALESCE(sed.custom_target_rack, '') != ''

        ) m

        INNER JOIN `tabItem` i ON i.name = m.item_code

        WHERE {conditions}

        GROUP BY m.item_code, i.stock_uom

        ORDER BY m.item_code

        """.format(conditions=" AND ".join(conditions)),

        params,

        as_dict=True,

    )

    # Combine Stock Entry occupancy with submitted stock-moving documents.
    from warehouse_bin_manager.stock_document_integration import external_stock_rows

    external_rows = external_stock_rows(
        warehouse=warehouse,
        location=physical_location,
        rack=rack,
        shelf=shelf,
        bin_name=bin_name,
    )
    # combined = {}
    # for row in list(stock_entry_rows) + list(external_rows):

    from warehouse_bin_manager.stock_reconciliation_integration import (
        reconciliation_stock_rows,
    )

    reconciliation_rows = reconciliation_stock_rows(
        warehouse=warehouse,
        location=physical_location,
        rack=rack,
        shelf=shelf,
        bin_name=bin_name,
    )

    combined = {}

    for row in (
        list(stock_entry_rows)
        + list(external_rows)
        + list(reconciliation_rows)
    ):
        
        key = (row["item_code"], row["stock_uom"])
        combined[key] = combined.get(key, 0.0) + flt(row["balance_qty"])

    return [
        frappe._dict({
            "item_code": item_code,
            "stock_uom": stock_uom,
            "balance_qty": balance,
        })
        for (item_code, stock_uom), balance in sorted(combined.items())
    ]

def _build_capacity_summary(scope, name, warehouse, physical_location,

                            rack, shelf=None, bin_name=None):

    """Shared read-only summary; checks parent limits, not child duplicates."""

    rack_doc = frappe.get_doc("Rack Master", rack)

    rack_limit = flt(rack_doc.capacity)

    if rack_limit <= 0:

        frappe.throw(_("Rack {0} must have a positive capacity.").format(rack))

    _capacity_location(warehouse, physical_location, rack, shelf, bin_name)

    shelf_limit = 0.0

    if shelf is not None:

        shelf_doc = frappe.get_doc("Shelf Master", shelf)

        if shelf_doc.rack != rack:

            frappe.throw(_("Shelf {0} does not belong to Rack {1}.").format(shelf, rack))

        shelf_limit = flt(shelf_doc.capacity)

    bin_limit = 0.0

    if bin_name is not None:

        bin_doc = frappe.get_doc("Bin Master", bin_name)

        if bin_doc.rack != rack or (bin_doc.shelf or "") != (shelf or ""):

            frappe.throw(_("Bin {0} does not belong to the selected Rack/Shelf.").format(bin_name))

        bin_limit = flt(bin_doc.capacity)

    rows = _capacity_stock_rows(warehouse, physical_location, rack, shelf, bin_name)

    unsupported = [

        {"item_code": x.item_code, "stock_uom": x.stock_uom}

        for x in rows if x.stock_uom not in CAPACITY_UOMS

    ]

    negative = [

        {"item_code": x.item_code, "balance_qty": flt(x.balance_qty)}

        for x in rows if flt(x.balance_qty) < -EPSILON

    ]

    occupied = sum(

        flt(x.balance_qty) for x in rows if x.stock_uom in CAPACITY_UOMS

    )

    # Inherited capacity is NOT a new independent allowance per child.
    own_limit = (bin_limit if scope == "Bin" else

                 shelf_limit if scope == "Shelf" else rack_limit)

    if own_limit <= 0:

        own_limit = shelf_limit if scope == "Bin" and shelf_limit > 0 else rack_limit

        inherited = scope != "Rack"

    else:

        inherited = False

    # Available shared parent capacity is based on ALL children, not this child.
    rack_rows = rows if scope == "Rack" else _capacity_stock_rows(

        warehouse, physical_location, rack

    )

    rack_occupied = sum(

        flt(x.balance_qty) for x in rack_rows if x.stock_uom in CAPACITY_UOMS

    )

    shelf_occupied = None

    if scope == "Bin" and shelf_limit > 0:

        shelf_rows = _capacity_stock_rows(

            warehouse, physical_location, rack, shelf

        )

        shelf_occupied = sum(

            flt(x.balance_qty) for x in shelf_rows if x.stock_uom in CAPACITY_UOMS

        )

    # A bin with no own limit inherits the remaining capacity of its
    # nearest independently limited ancestor, not "limit - bin occupancy".
    if inherited:

        remaining = (shelf_limit - shelf_occupied

                     if scope == "Bin" and shelf_limit > 0

                     else rack_limit - rack_occupied)

    else:

        remaining = own_limit - occupied

        if scope != "Rack":

            remaining = min(remaining, rack_limit - rack_occupied)

            if scope == "Bin" and shelf_limit > 0:

                remaining = min(remaining, shelf_limit - shelf_occupied)

    return {

        "scope": scope,

        "name": name,

        "warehouse": warehouse,

        "physical_location": physical_location,

        "rack": rack,

        "shelf": shelf or "",

        "bin": bin_name or "",

        "capacity_slots": own_limit,

        "capacity_is_inherited": inherited,

        "occupied_slots": occupied,

        "available_slots": remaining,

        "utilization_percent": round(occupied * 100 / own_limit, 2),

        "rack_capacity_slots": rack_limit,

        "rack_occupied_slots": rack_occupied,

        "items": [

            {"item_code": x.item_code, "stock_uom": x.stock_uom,

             "balance_qty": flt(x.balance_qty)} for x in rows

        ],

        "supported_uoms": list(CAPACITY_UOMS),

        "unsupported_uoms": unsupported,

        "negative_item_balances": negative,

        "complete_for_enforcement": False,

        "note": "Read-only; Stock Entry-derived recorded stock only. "

                "Historical/unallocated stock and other voucher types are excluded. "

                "Inherited child capacity is shared at its parent level.",

    }

@frappe.whitelist()

def get_rack_capacity_summary(warehouse, physical_location, rack):

    frappe.only_for(("Stock Manager", "System Manager"))

    return _build_capacity_summary(

        "Rack", rack, warehouse, physical_location, rack

    )

@frappe.whitelist()

def get_shelf_capacity_summary(warehouse, physical_location, rack, shelf):

    frappe.only_for(("Stock Manager", "System Manager"))

    return _build_capacity_summary(

        "Shelf", shelf, warehouse, physical_location, rack, shelf=shelf

    )

@frappe.whitelist()

def get_bin_capacity_summary(warehouse, physical_location, rack, shelf, bin_name):

    frappe.only_for(("Stock Manager", "System Manager"))

    return _build_capacity_summary(

        "Bin", bin_name, warehouse, physical_location, rack,

        shelf=shelf or "", bin_name=bin_name

    )

# ---------------------------------------------------------
# 11. CAPACITY ENFORCEMENT FOR TRACKED STOCK ENTRY MOVEMENTS
# ---------------------------------------------------------
# Important: this is enforcement against Stock Entry-RECORDED allocations,
# not a guarantee that historical/unallocated warehouse stock fits.
# Only count-based Stock UOM Nos and Set are supported (1 unit = 1 slot).
# Other voucher types still require separate integration.
def _capacity_totals(warehouse, physical_location, rack, shelf=None, bin_name=None):

    """Actual recorded occupancy for this subtree; refuse unreliable counts."""

    rows = _capacity_stock_rows(warehouse, physical_location, rack, shelf, bin_name)

    unsupported = [r for r in rows if r.stock_uom not in CAPACITY_UOMS and

                   abs(flt(r.balance_qty)) > EPSILON]

    negatives = [r for r in rows if flt(r.balance_qty) < -EPSILON]

    if unsupported:

        frappe.throw(_("Cannot enforce capacity for {0}: unsupported Stock UOM(s): {1}. "

                       "Supported: Nos, Set.").format(

            rack, ", ".join(sorted({r.stock_uom for r in unsupported}))

        ), title=_("Capacity Check Incomplete"))

    if negatives:

        frappe.throw(_("Cannot enforce capacity for {0}: recorded stock has "

                       "negative item balances. Reconcile the physical allocation first.").format(rack),

                     title=_("Capacity Check Incomplete"))

    return sum(flt(r.balance_qty) for r in rows)

def check_stock_entry_capacity(doc, lock=False):

    """Check maximum projected occupancy of Rack, Shelf and Bin.

    Net signed movements are aggregated across the entire document, including

    multiple rows, so splits cannot bypass capacity. This does not change stock.

    For before_submit, lock affected Rack Master rows until the transaction ends.

    """

    if not doc.items:

        frappe.throw(_("Stock Entry requires at least one Item."))

    effects = {}

    incoming_paths = set()

    def record(path, qty):

        if not path or not qty:

            return

        key = (path["warehouse"], path["physical_location"], path["rack"],

               path["shelf"], path["bin"])

        effects[key] = effects.get(key, 0.0) + qty

        if qty > 0:

            incoming_paths.add(key)

    for row in doc.items:

        qty = flt(row.transfer_qty)

        if qty <= 0:

            frappe.throw(_("Row {0}: Stock UOM quantity must be positive.").format(row.idx))

        source_warehouse = row.s_warehouse or ""

        target_warehouse = row.t_warehouse or ""

        if not source_warehouse and not target_warehouse:

            frappe.throw(_("Row {0}: Source or Target Warehouse required.").format(row.idx))

        # Require compatible UOM for all rows being capacity-counted.
        stock_uom = frappe.db.get_value("Item", row.item_code, "stock_uom")

        if stock_uom not in CAPACITY_UOMS:

            frappe.throw(_("Row {0}: Item {1} has Stock UOM {2}; capacity "

                           "supports only Nos and Set.").format(

                row.idx, row.item_code, stock_uom or "?"),

                title=_("Unsupported Capacity UOM"))

        if source_warehouse:

            source = validate_location_path(row, source_warehouse,

                                            "Source Warehouse", target=False)

            record(source, -qty)

        if target_warehouse:

            # Inward-only uses the existing four fields; transfers use target fields.
            target = validate_location_path(

                row, target_warehouse, "Target Warehouse",

                target=bool(source_warehouse)

            )

            record(target, qty)

    if not incoming_paths:

        return {"valid": True, "capacity_checked": False,

                "message": "No incoming capacity to check."}

    # In a submit transaction, serialize checks among submissions using THIS hook.
    # Other voucher types are not covered by this lock.
    if lock:

        for rack in sorted({key[2] for key in incoming_paths}):

            frappe.db.sql("SELECT name FROM `tabRack Master` WHERE name = %s FOR UPDATE", rack)

    def net(warehouse, location, rack, shelf=None, bin_name=None):

        total = 0.0

        for (w, l, r, s, b), delta in effects.items():

            if (w, l, r) != (warehouse, location, rack):

                continue

            if shelf is not None and shelf != s:

                continue

            if bin_name is not None and bin_name != b:

                continue

            total += delta

        return total

    checked = set()

    checks = []

    for warehouse, location, rack, shelf, bin_name in sorted(incoming_paths):

        levels = [("Rack", rack, None, None)]

        if shelf:

            levels.append(("Shelf", shelf, shelf, None))

        if bin_name:

            levels.append(("Bin", bin_name, shelf, bin_name))

        for scope, name, scope_shelf, scope_bin in levels:

            scope_key = (warehouse, location, rack, scope_shelf, scope_bin)

            if scope_key in checked:

                continue

            checked.add(scope_key)

            _capacity_location(warehouse, location, rack, scope_shelf, scope_bin)

            rack_limit = flt(frappe.db.get_value("Rack Master", rack, "capacity"))

            if rack_limit <= 0:

                frappe.throw(_("Rack {0} has no valid capacity.").format(rack))

            limit = rack_limit

            independently_limited = scope == "Rack"

            if scope == "Shelf":

                configured = flt(frappe.db.get_value("Shelf Master", scope_shelf, "capacity"))

                if configured > 0:

                    limit, independently_limited = configured, True

            if scope == "Bin":

                configured = flt(frappe.db.get_value("Bin Master", scope_bin, "capacity"))

                if configured > 0:

                    limit, independently_limited = configured, True

            # For inherited Shelf/Bin limits, parent checks do the work; do not
            # allocate a full Rack allowance independently to each child.
            if not independently_limited:

                continue

            occupied = _capacity_totals(warehouse, location, rack,

                                        scope_shelf, scope_bin)

            change = net(warehouse, location, rack, scope_shelf, scope_bin)

            projected = occupied + change

            if projected > limit + EPSILON:

                frappe.throw(

                    _("{0} capacity exceeded: {1}. Warehouse: {2}. "

                      "Maximum: {3}, Occupied: {4}, "

                      "Net incoming: {5}, Available: {6}, Projected: {7}.").format(

                        scope, name, warehouse, limit, occupied,

                        change, max(0, limit - occupied), projected

                    ),

                    title=_("Storage Capacity Exceeded")

                )

            checks.append({"scope": scope, "name": name, "capacity": limit,

                           "occupied": occupied, "net_change": change,

                           "projected": projected})

    return {"valid": True, "capacity_checked": True, "checks": checks,

            "complete_for_enforcement": False,

            "note": "Enforced only against current app's recorded Stock Entry bin stock; "

                    "historical/unallocated stock and other vouchers are excluded."}

def test_stock_entry_capacity(stock_entry):

    """Read-only capacity validation for a saved Draft Stock Entry."""

    return check_stock_entry_capacity(_get_test_draft(stock_entry), lock=False)

# ---------------------------------------------------------
# 12. CANCELLATION SAFETY - ADDITIVE; NO CORE ERPNext OVERRIDES
# ---------------------------------------------------------
# The document is still submitted while before_cancel runs. The existing
# calculate_bin_balance() and _capacity_totals() therefore INCLUDE its
# movements. A cancellation projects the NEGATIVE of each movement.
def _cancellation_effects(doc):

    """Aggregate reversing movements by full physical path and item."""

    effects = {}

    for row in doc.items or []:

        qty = flt(row.transfer_qty)

        if qty <= EPSILON:

            frappe.throw(_("Row {0}: Stock UOM quantity must be positive.").format(row.idx))

        source_warehouse = row.s_warehouse or ""

        target_warehouse = row.t_warehouse or ""

        if not source_warehouse and not target_warehouse:

            frappe.throw(_("Row {0}: Source or Target Warehouse is required.").format(row.idx))

        # An original OUT (-qty) is undone by an IN (+qty).
        if source_warehouse:

            src = validate_location_path(row, source_warehouse, "Source Warehouse")

            key = _path_key(src)

            effects[key] = effects.get(key, 0.0) + qty

        # An original IN (+qty) is undone by an OUT (-qty).
        if target_warehouse:

            dst = validate_location_path(

                row, target_warehouse, "Target Warehouse",

                target=bool(source_warehouse),

            )

            key = _path_key(dst)

            effects[key] = effects.get(key, 0.0) - qty

    return effects

def validate_stock_entry_cancellation(doc, lock=False):

    """Read-only projection of bin stock after reversing a submitted entry.

    The 'lock' option serializes this app's checks on affected Rack Master rows

    when used by the before_cancel hook. It cannot guard stock transactions

    made outside this app or replace ERPNext's native cancellation checks.

    """

    # if doc.docstatus != 1:
    #     frappe.throw(_("Only Submitted Stock Entries can be checked for cancellation."))
    # During ERPNext cancellation, the in-memory docstatus may already be 2.
    # Check persisted status, which remains Submitted during before_cancel.
    stored_docstatus = frappe.db.get_value(

        "Stock Entry",

        doc.name,

        "docstatus"

    )

    if stored_docstatus != 1:

        frappe.throw(

            _("Only Submitted Stock Entries can be checked for cancellation.")

        )

    effects = _cancellation_effects(doc)

    if not effects:

        return {"valid": True, "stock_entry": doc.name, "checks": []}

    # Order locks deterministically to avoid interleaved check/write races
    # between this app's Stock Entry operations.
    if lock:

        for rack in sorted({key[2] for key in effects}):

            frappe.db.sql(

                "SELECT name FROM `tabRack Master` WHERE name = %s FOR UPDATE",

                (rack,),

            )

    # First check per-item nonnegative balances across ALL affected paths.
    balance_checks = []

    for key, change in sorted(effects.items()):

        warehouse, location, rack, shelf, bin_name, item_code = key

        current = calculate_bin_balance(

            warehouse, location, rack, shelf, bin_name, item_code

        )

        projected = current + change

        if projected < -EPSILON:

            frappe.throw(

                _("Cannot cancel Stock Entry {0}: Bin stock would become negative. "

                  "Item: {1}; Warehouse: {2}; Rack: {3}; Shelf: {4}; "

                  "Bin: {5}; Current: {6}; Cancellation change: {7}; "

                  "Projected: {8}.").format(

                    doc.name, item_code, warehouse, rack, shelf or "-",

                    bin_name or "-", current, change, projected,

                ),

                title=_("Bin Stock Cancellation Blocked"),

            )

        balance_checks.append({

            "warehouse": warehouse, "physical_location": location,

            "rack": rack, "shelf": shelf, "bin": bin_name,

            "item_code": item_code, "current": current,

            "change": change, "projected": projected,

        })

    # Capacity only needs checking for locations receiving stock on reversal.
    # Sum per-item changes before checking capacity, to avoid false positives
    # when the same cancellation also takes stock out of the same Rack/Shelf.
    path_deltas = {}

    for (w, loc, rack, shelf, bin_name, _item), qty in effects.items():

        path = (w, loc, rack, shelf, bin_name)

        path_deltas[path] = path_deltas.get(path, 0.0) + qty

    def net_at(w, loc, rack, shelf=None, bin_name=None):

        return sum(

            delta for (pw, pl, pr, ps, pb), delta in path_deltas.items()

            if (pw, pl, pr) == (w, loc, rack)

            and (shelf is None or ps == shelf)

            and (bin_name is None or pb == bin_name)

        )

    checked_levels = set()

    capacity_checks = []

    for w, loc, rack, shelf, bin_name in sorted(path_deltas):

        levels = [("Rack", rack, None, None)]

        if shelf:

            levels.append(("Shelf", shelf, shelf, None))

        if bin_name:

            levels.append(("Bin", bin_name, shelf, bin_name))

        for scope, name, level_shelf, level_bin in levels:

            scope_key = (w, loc, rack, level_shelf, level_bin)

            if scope_key in checked_levels:

                continue

            checked_levels.add(scope_key)

            change = net_at(w, loc, rack, level_shelf, level_bin)

            # A zero/negative net effect cannot make this level exceed capacity.
            if change <= EPSILON:

                continue

            _capacity_location(w, loc, rack, level_shelf, level_bin)

            rack_limit = flt(frappe.db.get_value("Rack Master", rack, "capacity"))

            if rack_limit <= 0:

                frappe.throw(_("Rack {0} has no valid capacity.").format(rack))

            if scope == "Rack":

                limit = rack_limit

            elif scope == "Shelf":

                limit = flt(frappe.db.get_value("Shelf Master", level_shelf, "capacity"))

            else:

                limit = flt(frappe.db.get_value("Bin Master", level_bin, "capacity"))

            # Zero child limit is inherited/shared. Ancestor is checked once,
            # not treated as an independent per-child full allowance.
            if scope != "Rack" and limit <= 0:

                continue

            current = _capacity_totals(w, loc, rack, level_shelf, level_bin)

            projected = current + change

            if projected > limit + EPSILON:

                frappe.throw(

                    _("Cannot cancel Stock Entry {0}: {1} capacity would be "

                      "exceeded at {2}. Warehouse: {3}; Maximum: {4}; "

                      "Occupied: {5}; Cancellation net incoming: {6}; "

                      "Projected: {7}.").format(

                        doc.name, scope, name, w, limit, current,

                        change, projected,

                    ),

                    title=_("Storage Capacity Cancellation Blocked"),

                )

            capacity_checks.append({

                "scope": scope, "name": name, "warehouse": w,

                "capacity": limit, "occupied": current,

                "net_change": change, "projected": projected,

            })

    return {

        "valid": True,

        "stock_entry": doc.name,

        "stock_entry_type": doc.stock_entry_type,

        "checked_paths": len(balance_checks),

        "balance_checks": balance_checks,

        "capacity_checks": capacity_checks,

        "message": "Cancellation bin-stock and capacity checks passed.",

        "note": "Stock Entry-derived physical allocations only; native ERPNext "

                "cancellation rules still apply.",

    }

def before_cancel_stock_entry(doc, method=None):

    """Add physical-bin safety before ERPNext performs standard cancellation."""

    validate_stock_entry_cancellation(doc, lock=True)

def test_stock_entry_cancellation(stock_entry):

    """Read-only check; DOES NOT cancel or edit a Stock Entry."""

    doc = frappe.get_doc("Stock Entry", stock_entry)

    doc.check_permission("read")

    return validate_stock_entry_cancellation(doc, lock=False)
