# Copyright (c) 2026, Sukku and contributors
# For license information, please see license.txt

import hashlib

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt
from frappe.utils.data import escape_html


def get_record(doctype, name, fields):
    """Fetch a Rack, Shelf or Bin Master record."""

    if not name:
        frappe.throw(
            _("Missing {0} selection.").format(doctype)
        )

    data = frappe.db.get_value(
        doctype,
        name,
        fields,
        as_dict=True
    )

    if not data:
        frappe.throw(
            _("{0} {1} does not exist.").format(
                doctype,
                escape_html(name)
            )
        )

    return data


class BinMasterLocation(Document):

    def validate(self):
        self.validate_header()
        self.validate_locations()

    # ==========================================
    # VALIDATE LOCATION AND WAREHOUSE
    # ==========================================

    def validate_header(self):

        self.location = (self.location or "").strip()

        # Location and Warehouse required
        if not self.location or not self.warehouse:
            frappe.throw(
                _("Location and Warehouse are required.")
            )

        # Location must match CRM Address State/Province
        if not frappe.db.exists(
            "Address",
            {"state": self.location}
        ):
            frappe.throw(
                _(
                    "Location '{0}' is not available "
                    "in CRM Address State/Province."
                ).format(
                    escape_html(self.location)
                )
            )

        # Validate Warehouse existence
        warehouse = frappe.db.get_value(
            "Warehouse",
            self.warehouse,
            "is_group"
        )

        if warehouse is None:
            frappe.throw(
                _("Selected Warehouse does not exist.")
            )

        # Group Warehouse cannot store stock
        if warehouse:
            frappe.throw(
                _("Please select a non-group Warehouse.")
            )

        # Prevent duplicate Location + Warehouse
        duplicate = frappe.db.get_value(
            "Bin Master Location",
            {
                "location": self.location,
                "warehouse": self.warehouse
            },
            "name"
        )

        if duplicate and duplicate != self.name:
            frappe.throw(
                _(
                    "A Bin Master Location already exists "
                    "for this Location and Warehouse."
                )
            )

    # ==========================================
    # VALIDATE RACK / SHELF / BIN
    # ==========================================

    def validate_locations(self):

        seen = set()
        racks = set()

        for row in self.physical_locations or []:

            # ----------------------------------
            # RACK VALIDATION
            # ----------------------------------

            if not row.rack:
                frappe.throw(
                    _("Row {0}: Rack is required.").format(
                        row.idx
                    )
                )

            racks.add(row.rack)

            path = (
                row.rack,
                row.shelf or "",
                row.bin or ""
            )

            # Prevent duplicate physical locations
            if path in seen:
                frappe.throw(
                    _(
                        "Row {0}: Duplicate Rack/Shelf/Bin "
                        "combination is not allowed."
                    ).format(row.idx)
                )

            seen.add(path)

            # Fetch Rack Master
            rack = get_record(
                "Rack Master",
                row.rack,
                ["has_shelf", "capacity"]
            )

            rack_capacity = flt(rack.capacity, 6)

            if rack_capacity <= 0:
                frappe.throw(
                    _(
                        "Row {0}: Rack {1} must have "
                        "positive capacity."
                    ).format(
                        row.idx,
                        escape_html(row.rack)
                    )
                )

            # ----------------------------------
            # RACK HAS SHELF = YES
            # ----------------------------------

            if rack.has_shelf:

                if not row.shelf:
                    frappe.throw(
                        _(
                            "Row {0}: Select a Shelf for "
                            "Rack {1} because Has Shelf "
                            "is enabled."
                        ).format(
                            row.idx,
                            escape_html(row.rack)
                        )
                    )

                # Fetch Shelf Master
                shelf = get_record(
                    "Shelf Master",
                    row.shelf,
                    ["rack", "has_bin", "capacity"]
                )

                # Shelf must belong to selected Rack
                if shelf.rack != row.rack:
                    frappe.throw(
                        _(
                            "Row {0}: Selected Shelf does "
                            "not belong to Rack {1}."
                        ).format(
                            row.idx,
                            escape_html(row.rack)
                        )
                    )

                shelf_capacity = flt(
                    shelf.capacity, 6
                )

                # if shelf_capacity <= 0:
                #     frappe.throw(
                #         _(
                #             "Row {0}: Shelf capacity "
                #             "must be greater than zero."
                #         ).format(row.idx)
                #     )
                # Shelf capacity optional: blank/zero inherits Rack capacity
                if shelf_capacity < 0:
                    frappe.throw(
                        _("Row {0}: Shelf capacity cannot be negative.").format(row.idx)
                    )

                effective_shelf_capacity = (
                    shelf_capacity if shelf_capacity > 0 else rack_capacity
                )

                if shelf_capacity > rack_capacity:
                    frappe.throw(
                        _(
                            "Row {0}: Shelf capacity "
                            "cannot exceed Rack capacity."
                        ).format(row.idx)
                    )

                # ------------------------------
                # SHELF HAS BIN = YES
                # ------------------------------

                if shelf.has_bin:

                    if not row.bin:
                        frappe.throw(
                            _(
                                "Row {0}: Select a Bin "
                                "because Shelf has "
                                "Has Bin enabled."
                            ).format(row.idx)
                        )

                    # Fetch Bin Master
                    bin_doc = get_record(
                        "Bin Master",
                        row.bin,
                        ["rack", "shelf", "capacity"]
                    )

                    # Validate Bin hierarchy
                    if (
                        bin_doc.rack != row.rack
                        or bin_doc.shelf != row.shelf
                    ):
                        frappe.throw(
                            _(
                                "Row {0}: Selected Bin "
                                "does not belong to the "
                                "selected Rack and Shelf."
                            ).format(row.idx)
                        )

                    bin_capacity = flt(
                        bin_doc.capacity, 6
                    )

                    # if bin_capacity <= 0:
                    #     frappe.throw(
                    #         _(
                    #             "Row {0}: Bin capacity "
                    #             "must be greater than zero."
                    #         ).format(row.idx)
                    #     )
                    # Bin capacity optional: blank/zero inherits Shelf or Rack
                    if bin_capacity < 0:
                        frappe.throw(
                            _("Row {0}: Bin capacity cannot be negative.").format(row.idx)
                        )

                    effective_bin_capacity = (
                        bin_capacity
                        if bin_capacity > 0
                        else effective_shelf_capacity
                    )

                    # if bin_capacity > shelf_capacity:
                    if bin_capacity > effective_shelf_capacity:
                        frappe.throw(
                            _(
                                "Row {0}: Bin capacity "
                                "cannot exceed Shelf capacity."
                            ).format(row.idx)
                        )

                    # Final capacity from Bin Master
                        # capacity = bin_capacity
                    capacity = effective_bin_capacity
                # ------------------------------
                # SHELF HAS BIN = NO
                # ------------------------------

                else:

                    if row.bin:
                        frappe.throw(
                            _(
                                "Row {0}: Bin is not "
                                "allowed because Has Bin "
                                "is unchecked in Shelf Master."
                            ).format(row.idx)
                        )

                    # Final capacity from Shelf Master
                    # capacity = shelf_capacity
                    capacity = effective_shelf_capacity


            # ----------------------------------
            # RACK HAS SHELF = NO
            # ----------------------------------

            else:

                if row.shelf or row.bin:
                    frappe.throw(
                        _(
                            "Row {0}: Shelf and Bin "
                            "are not allowed because "
                            "Has Shelf is unchecked "
                            "in Rack Master."
                        ).format(row.idx)
                    )

                # Final capacity from Rack Master
                capacity = rack_capacity

            # ----------------------------------
            # AUTOMATIC CAPACITY MAPPING
            # ----------------------------------

            row.capacity = flt(capacity, 6)

            # ----------------------------------
            # AUTOMATIC BARCODE GENERATION
            # ----------------------------------

            # Includes Warehouse, Location,
            # Rack, Shelf and Bin.
            raw = "\x1f".join([
                self.warehouse,
                self.location,
                row.rack,
                row.shelf or "",
                row.bin or ""
            ])

            digest = hashlib.sha256(
                raw.encode("utf-8")
            ).hexdigest()[:24].upper()

            row.barcode = "WBM-" + digest

        # ======================================
        # PREVENT RACK REUSE IN ANOTHER LOCATION
        # ======================================

        if racks:

            others = frappe.get_all(
                "Bin Physical Location",
                filters={
                    "parenttype": "Bin Master Location",
                    "rack": ["in", list(racks)]
                },
                fields=[
                    "parent",
                    "rack"
                ]
            )

            for other in others:

                if other.parent != self.name:
                    frappe.throw(
                        _(
                            "Rack {0} is already used "
                            "in Bin Master Location {1}."
                        ).format(
                            escape_html(other.rack),
                            escape_html(other.parent)
                        )
                    )
