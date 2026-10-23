
# Copyright (c) 2026, Sukku and contributors

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class ShelfMaster(Document):

    def validate(self):
        self.shelf_name = (self.shelf_name or "").strip()

        if not self.shelf_name or not self.rack:
            frappe.throw(
                _("Shelf Name and Rack are required.")
            )

        rack = frappe.db.get_value(
            "Rack Master",
            self.rack,
            ["has_shelf", "capacity"],
            as_dict=True
        )

        if not rack or not rack.has_shelf:
            frappe.throw(
                _("Select a Rack with Has Shelf enabled.")
            )

        # Capacity is optional.
        # Blank or zero means inherit Rack capacity.
        capacity = flt(self.capacity)

        if capacity < 0:
            frappe.throw(
                _("Shelf capacity cannot be negative.")
            )

        if not self.is_new():
            old = self.get_doc_before_save()

            if (
                old
                and old.has_bin
                and not self.has_bin
                and frappe.db.exists(
                    "Bin Master",
                    {"shelf": self.name}
                )
            ):
                frappe.throw(
                    _("Cannot disable Has Bin while bins exist.")
                )
