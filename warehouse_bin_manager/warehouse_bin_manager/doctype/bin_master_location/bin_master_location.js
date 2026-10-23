// Copyright (c) 2026, Sukku and contributors
// For license information, please see license.txt

// frappe.ui.form.on("Bin Master Location", {
// 	refresh(frm) {

// 	},
// });


frappe.ui.form.on("Bin Master Location", {

    onload(frm) {
        load_crm_states(frm);
    },

    setup(frm) {
        frm.set_query("rack", "physical_locations", () => ({}));

        frm.set_query("shelf", "physical_locations", (doc, cdt, cdn) => ({
            filters: {
                rack: locals[cdt][cdn].rack || ""
            }
        }));

        frm.set_query("bin", "physical_locations", (doc, cdt, cdn) => ({
            filters: {
                rack: locals[cdt][cdn].rack || "",
                shelf: locals[cdt][cdn].shelf || ""
            }
        }));
    },

    // refresh(frm) {
    //     if (frm.is_new()) return;
    refresh(frm) {

    if (frm.is_new()) return;

        if (
            !frappe.user.has_role("Stock Manager") &&
            !frappe.user.has_role("System Manager")
        ) return;

        frm.add_custom_button(
            __("Add Rack"),
            () => create_rack(frm),
            __("Create Location")
        );

        frm.add_custom_button(
            __("Add Shelf"),
            () => create_shelf(frm),
            __("Create Location")
        );

        frm.add_custom_button(
            __("Add Bin"),
            () => create_bin(frm),
            __("Create Location")
        );
    }
});

async function get_doc(doctype, name) {
    return frappe.db.get_doc(doctype, name);
}

function add_endpoint(frm, rack, shelf = "", bin = "") {
    const found = (frm.doc.physical_locations || []).some(r =>
        r.rack === rack &&
        (r.shelf || "") === shelf &&
        (r.bin || "") === bin
    );

    if (found) {
        frappe.msgprint(
            __("This location is already present in the table.")
        );
        return false;
    }

    const row = frm.add_child("physical_locations", {
        rack,
        shelf,
        bin
    });

    frm.refresh_field("physical_locations");
    update_endpoint(frm, row.doctype, row.name);

    frappe.show_alert({
        message: __("Added to table. Save the document."),
        indicator: "green"
    });

    return true;
}

function require_saved_master(frm) {
    if (
        frm.is_new() ||
        !frm.doc.warehouse ||
        !frm.doc.location
    ) {
        frappe.msgprint(
            __("Enter Location and Warehouse, then save this form first.")
        );
        return false;
    }

    return true;
}

function new_dialog(title, fields, primary_label, callback) {
    const dialog = new frappe.ui.Dialog({
        title,
        fields,
        primary_action_label: primary_label,

        primary_action: async values => {
            dialog.get_primary_btn().prop("disabled", true);

            try {
                await callback(values);
                dialog.hide();
            } catch (error) {
                frappe.msgprint({
                    title: __("Unable to create"),
                    message: error.message || __("Please check the form."),
                    indicator: "red"
                });
            } finally {
                dialog.get_primary_btn().prop("disabled", false);
            }
        }
    });

    dialog.show();
    return dialog;
}

async function insert_master(doctype, fields) {
    // Standard Frappe permissions and document validation apply.
    return frappe.db.insert({
        doctype,
        ...fields
    });
}

function create_rack(frm) {
    if (!require_saved_master(frm)) return;

    new_dialog(__("Create Rack"), [
        {
            fieldname: "rack_name",
            label: __("Rack Name"),
            fieldtype: "Data",
            reqd: 1
        },
        {
            fieldname: "capacity",
            label: __("Capacity"),
            fieldtype: "Float",
            reqd: 1
        },
        {
            fieldname: "has_shelf",
            label: __("Has Shelf"),
            fieldtype: "Check",
            default: 1
        }
    ], __("Create"), async v => {
        if (+v.capacity <= 0) {
            throw new Error(__("Capacity must be positive."));
        }

        const rack = await insert_master("Rack Master", v);

        if (!v.has_shelf) {
            add_endpoint(frm, rack.name);
        } else {
            frappe.show_alert({
                message: __("Rack created. Now use Add Shelf."),
                indicator: "green"
            });
        }
    });
}

async function create_shelf(frm) {
    if (!require_saved_master(frm)) return;

    new_dialog(__("Create Shelf"), [
        {
            fieldname: "rack",
            label: __("Rack"),
            fieldtype: "Link",
            options: "Rack Master",
            reqd: 1,
            get_query: () => ({
                filters: {has_shelf: 1}
            })
        },
        {
            fieldname: "shelf_name",
            label: __("Shelf Name"),
            fieldtype: "Data",
            reqd: 1
        },
        {
            fieldname: "capacity",
            label: __("Capacity"),
            fieldtype: "Float",
            reqd: 0
        },
        {
            fieldname: "has_bin",
            label: __("Has Bin"),
            fieldtype: "Check",
            default: 1
        }
    ], __("Create"), async v => {
        const rack = await get_doc("Rack Master", v.rack);

        if (!rack.has_shelf) {
            throw new Error(
                __("Selected Rack does not allow shelves.")
            );
        }

       if (Number(v.capacity || 0) < 0) {
            throw new Error(
                __("Shelf capacity cannot be negative.")
            );
        }

        const shelf = await insert_master("Shelf Master", v);

        if (!v.has_bin) {
            add_endpoint(frm, v.rack, shelf.name);
        } else {
            frappe.show_alert({
                message: __("Shelf created. Now use Add Bin."),
                indicator: "green"
            });
        }
    });
}

function create_bin(frm) {
    if (!require_saved_master(frm)) return;

    new_dialog(__("Create Bin"), [
        {
            fieldname: "rack",
            label: __("Rack"),
            fieldtype: "Link",
            options: "Rack Master",
            reqd: 1,
            get_query: () => ({
                filters: {has_shelf: 1}
            })
        },
        {
            fieldname: "shelf",
            label: __("Shelf"),
            fieldtype: "Link",
            options: "Shelf Master",
            reqd: 1,
            get_query: () => ({
                filters: {has_bin: 1}
            })
        },
        {
            fieldname: "bin_code",
            label: __("Bin Name"),
            fieldtype: "Data",
            reqd: 1
        },
        {
            fieldname: "capacity",
            label: __("Capacity"),
            fieldtype: "Float",
            reqd: 0
        }
    ], __("Create"), async v => {
        const shelf = await get_doc("Shelf Master", v.shelf);

        if (
            shelf.rack !== v.rack ||
            !shelf.has_bin
        ) {
            throw new Error(
                __("Choose a Shelf belonging to this Rack with Has Bin enabled.")
            );
        }

       if (Number(v.capacity || 0) < 0) {
    throw new Error(
        __("Bin capacity cannot be negative.")
    );
}

        const bin = await insert_master("Bin Master", v);

        add_endpoint(frm, v.rack, v.shelf, bin.name);
    });
}


async function update_endpoint(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row) return;

    const rackName = row.rack || "";
    const shelfName = row.shelf || "";
    const binName = row.bin || "";

    if (!rackName) {
        await frappe.model.set_value(cdt, cdn, "capacity", 0);
        return;
    }

    try {
        // STEP 1: Always load Rack Capacity
        const rack = await get_doc("Rack Master", rackName);

        let finalCapacity = Number(rack.capacity) || 0;

        // Validate hierarchy
        if (!rack.has_shelf && (shelfName || binName)) {
            throw new Error(
                __("This Rack does not allow Shelves/Bins.")
            );
        }

        // STEP 2: Override with Shelf Capacity only if provided
        if (shelfName) {
            const shelf = await get_doc("Shelf Master", shelfName);

            if (shelf.rack !== rackName || !rack.has_shelf) {
                throw new Error(
                    __("Shelf does not belong to selected Rack.")
                );
            }

            const shelfCapacity = Number(shelf.capacity) || 0;

            if (shelfCapacity > 0) {
                finalCapacity = shelfCapacity;
            }

            // STEP 3: Override with Bin Capacity only if provided
            if (binName) {
                if (!shelf.has_bin) {
                    throw new Error(
                        __("This Shelf does not allow Bins.")
                    );
                }

                const bin = await get_doc("Bin Master", binName);

                if (
                    bin.rack !== rackName ||
                    bin.shelf !== shelfName
                ) {
                    throw new Error(
                        __("Bin does not belong to this Rack/Shelf.")
                    );
                }

                const binCapacity = Number(bin.capacity) || 0;

                if (binCapacity > 0) {
                    finalCapacity = binCapacity;
                }
            }
        } else if (binName) {
            throw new Error(
                __("Select a Shelf before selecting a Bin.")
            );
        }

        // Prevent outdated requests from changing current selections
        const current = locals[cdt]?.[cdn];
        if (
            !current ||
            current.rack !== rackName ||
            (current.shelf || "") !== shelfName ||
            (current.bin || "") !== binName
        ) {
            return;
        }

        await frappe.model.set_value(
            cdt,
            cdn,
            "capacity",
            finalCapacity
        );

        frm.refresh_field("physical_locations");

    } catch (error) {
        console.error("Capacity loading error:", error);

        frappe.msgprint(
            error.message || __("Unable to load capacity.")
        );
    }
}

// frappe.ui.form.on("Bin Physical Location", {
//     async rack(frm, cdt, cdn) {
//         await frappe.model.set_value(cdt, cdn, {
//             shelf: "",
//             bin: "",
//             capacity: 0,
//             barcode: ""
//         });

//         await update_endpoint(frm, cdt, cdn);
//     },

//     async shelf(frm, cdt, cdn) {
//         await frappe.model.set_value(cdt, cdn, {
//             bin: "",
//             capacity: 0,
//             barcode: ""
//         });

//         await update_endpoint(frm, cdt, cdn);
//     },

//     async bin(frm, cdt, cdn) {
//         await update_endpoint(frm, cdt, cdn);
//     }
// });

frappe.ui.form.on("Bin Physical Location", {
    async rack(frm, cdt, cdn) {
        await frappe.model.set_value(cdt, cdn, {
            shelf: "",
            bin: "",
            capacity: 0,
            barcode: ""
        });

        await update_endpoint(frm, cdt, cdn);
    },

    async shelf(frm, cdt, cdn) {
        await frappe.model.set_value(cdt, cdn, {
            bin: "",
            capacity: 0,
            barcode: ""
        });

        await update_endpoint(frm, cdt, cdn);
    },

    async bin(frm, cdt, cdn) {
        await update_endpoint(frm, cdt, cdn);
    },

    view_barcode(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        show_barcode_preview(row, frm);
    }
});

/*
 * CRM ADDRESS -> STATE / PROVINCE
 * Maps selected State into Bin Master Location.location
 */

async function load_crm_states(frm) {
    try {
        const states = new Set();
        let start = 0;
        const pageSize = 500;

        while (true) {
            const records = await frappe.db.get_list(
                "Address",
                {
                    fields: ["state"],
                    filters: [
                        ["state", "!=", ""]
                    ],
                    limit_start: start,
                    limit_page_length: pageSize,
                    order_by: "name asc"
                }
            );

            records.forEach(record => {
                const state = String(
                    record.state || ""
                ).trim();

                if (state) {
                    states.add(state);
                }
            });

            if (records.length < pageSize) {
                break;
            }

            start += pageSize;
        }

        const stateList = [...states].sort();

        const locationField = frm.get_field("location");

        if (locationField && locationField.set_data) {
            locationField.set_data(stateList);
        } else {
            frappe.msgprint(
                __("Location field must be Autocomplete.")
            );
        }

        if (!stateList.length) {
            frappe.show_alert({
                message: __("No CRM Address states found."),
                indicator: "orange"
            });
        }

    } catch (error) {
        console.error(
            "Error loading CRM Address states:",
            error
        );

        frappe.msgprint({
            title: __("Location Error"),
            message: __(
                "Unable to load states from CRM Address. " +
                "Check Address read permissions."
            ),
            indicator: "red"
        });
    }
}


/* ==========================================
   BARCODE IMAGE PREVIEW - CODE 128
   Click Barcode in Physical Locations
========================================== */

async function load_barcode_library() {
    if (window.JsBarcode) return;

    await new Promise((resolve, reject) => {
        $.getScript(
            "https://cdn.jsdelivr.net/npm/jsbarcode@3.11.6/dist/JsBarcode.all.min.js"
        ).done(resolve).fail(reject);
    });

    if (!window.JsBarcode) {
        throw new Error("Barcode library could not load.");
    }
}

async function show_barcode_preview(row, frm) {
    if (!row.barcode) {
        frappe.msgprint(__("Save the document to generate a barcode."));
        return;
    }

    try {
        await load_barcode_library();

        const dialog = new frappe.ui.Dialog({
            title: __("Barcode Preview"),
            size: "large",
            fields: [
                {
                    fieldtype: "HTML",
                    fieldname: "barcode_html"
                }
            ],
            primary_action_label: __("Print Barcode"),
            primary_action() {
                const content = dialog.fields_dict.barcode_html.$wrapper
                    .find(".wbm-barcode-label")[0];

                if (!content) return;

                const printWindow = window.open("", "_blank");

                if (!printWindow) {
                    frappe.msgprint(__("Please allow popups to print."));
                    return;
                }

                printWindow.document.write(`
                    <html>
                    <head>
                    <title>Barcode Label</title>
                    <style>
                        body {
                            font-family: Arial, sans-serif;
                            text-align: center;
                            padding: 20px;
                        }
                        svg {
                            max-width: 100%;
                        }
                        .wbm-barcode-label {
                            display: inline-block;
                            padding: 15px;
                            border: 1px solid #ddd;
                        }
                    </style>
                    </head>
                    <body>
                    ${content.outerHTML}
                    </body>
                    </html>
                `);

                printWindow.document.close();
                printWindow.focus();
                printWindow.print();
            }
        });

        dialog.show();

        const wrapper = dialog.fields_dict.barcode_html.$wrapper;

        const label = $(`
            <div class="wbm-barcode-label"
                 style="text-align:center;padding:20px;">
                <h3>Warehouse Location Barcode</h3>
                <div class="wbm-barcode-details"
                     style="text-align:left;margin:15px auto;max-width:400px;">
                </div>
                <svg class="wbm-barcode-svg"></svg>
            </div>
        `);

        const details = label.find(".wbm-barcode-details");

        [
            ["Warehouse", frm.doc.warehouse],
            ["Rack", row.rack],
            ["Shelf", row.shelf || "-"],
            ["Bin", row.bin || "-"]
        ].forEach(([name, value]) => {
            const line = $("<div>");
            $("<strong>").text(name + ": ").appendTo(line);
            line.append(document.createTextNode(value || "-"));
            details.append(line);
        });

        wrapper.empty().append(label);

        window.JsBarcode(
            label.find(".wbm-barcode-svg")[0],
            row.barcode,
            {
                format: "CODE128",
                displayValue: true,
                width: 2,
                height: 80,
                margin: 12,
                fontSize: 15
            }
        );

    } catch (error) {
        console.error("Barcode preview error:", error);
        frappe.msgprint(
            __("Unable to display barcode image. Check your connection.")
        );
    }
}

/* Click the Barcode cell in the child table */
$(document).on(
    "click",
    '[data-fieldname="physical_locations"] .grid-row .grid-static-col[data-fieldname="barcode"]',
    function (event) {
        const frm = cur_frm;

        if (!frm || frm.doctype !== "Bin Master Location") return;

        const gridRow = $(event.currentTarget).closest(".grid-row");
        const idx = Number(gridRow.attr("data-idx"));

        const row = (frm.doc.physical_locations || [])
            .find(r => r.idx === idx);

        if (row) {
            event.preventDefault();
            show_barcode_preview(row, frm);
        }
    }
);
