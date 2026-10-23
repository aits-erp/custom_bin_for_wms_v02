
# Copyright (c) 2026, Sukku and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class BinMaster(Document):

    def validate(self):

        # ==========================================
        # 1. VALIDATE BIN NAME, RACK AND SHELF
        # ==========================================

        self.bin_code = (self.bin_code or "").strip()

        if not self.bin_code or not self.rack or not self.shelf:
            frappe.throw(
                _("Bin Name, Rack and Shelf are required.")
            )

        # ==========================================
        # 2. VALIDATE SHELF MASTER
        # ==========================================

        shelf = frappe.db.get_value(
            "Shelf Master",
            self.shelf,
            ["rack", "has_bin", "capacity"],
            as_dict=True
        )

        if not shelf:
            frappe.throw(
                _("Selected Shelf does not exist.")
            )

        if not shelf.has_bin:
            frappe.throw(
                _("Selected Shelf does not have Has Bin enabled.")
            )

        if shelf.rack != self.rack:
            frappe.throw(
                _("Selected Shelf does not belong to the selected Rack.")
            )

        # ==========================================
        # 3. VALIDATE BIN CAPACITY (OPTIONAL)
        # ==========================================

        # Blank / None / 0 capacity is allowed.
        # Zero means inherit parent capacity.
        bin_capacity = flt(self.capacity, 6)

        if bin_capacity < 0:
            frappe.throw(
                _("Bin capacity cannot be negative.")
            )

        # Keep zero for inherited capacity.
        # Do not copy Shelf or Rack capacity here.
        self.capacity = bin_capacity
