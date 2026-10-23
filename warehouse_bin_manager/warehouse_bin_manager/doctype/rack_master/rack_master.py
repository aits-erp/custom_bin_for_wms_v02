# Copyright (c) 2026, Sukku and contributors
# For license information, please see license.txt

# import frappe

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class RackMaster(Document):

    def validate(self):
        if not (self.rack_name or "").strip():
            frappe.throw(_("Rack Name is required."))

        if flt(self.capacity) <= 0:
            frappe.throw(
                _("Rack capacity must be greater than zero.")
            )

        self.rack_name = self.rack_name.strip()

        if not self.is_new():
            original = self.get_doc_before_save()

            if (
                original
                and original.has_shelf
                and not self.has_shelf
                and frappe.db.exists(
                    "Shelf Master",
                    {"rack": self.name}
                )
            ):
                frappe.throw(
                    _("Cannot disable Has Shelf while shelves exist.")
                )
