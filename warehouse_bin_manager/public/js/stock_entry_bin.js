// /**
//  * Warehouse Bin Manager: Stock Entry physical-location selection.
//  * - Material Receipt: existing custom_* path is TARGET warehouse.
//  * - Material Issue / Material Transfer: existing custom_* path is SOURCE warehouse.
//  * - Material Transfer: custom_target_* path is TARGET warehouse.
//  * Standard ERPNext Warehouse values remain authoritative.
//  */

// const wbmLocationCache = {};
// const WBM_SOURCE_FIELDS = ["custom_physical_location", "custom_rack", "custom_shelf", "custom_bin"];
// const WBM_TARGET_FIELDS = ["custom_target_physical_location", "custom_target_rack", "custom_target_shelf", "custom_target_bin"];

// function wbm_empty_filter() {
//     return {filters: {name: ["=", "__WBM_NO_MATCH__"]}};
// }

// function wbm_name_filter(names) {
//     const unique = [...new Set((names || []).filter(Boolean))];
//     return unique.length ? {filters: {name: ["in", unique]}} : wbm_empty_filter();
// }

// async function wbm_clear_fields(cdt, cdn, fields) {
//     for (const field of fields) {
//         if (locals[cdt]?.[cdn]?.[field]) {
//             await frappe.model.set_value(cdt, cdn, field, "");
//         }
//     }
// }

// async function wbm_load_location(name) {
//     if (!name) return null;
//     if (!wbmLocationCache[name]) {
//         wbmLocationCache[name] = frappe.db.get_doc("Bin Master Location", name)
//             .catch(error => {
//                 delete wbmLocationCache[name];
//                 throw error;
//             });
//     }
//     return await wbmLocationCache[name];
// }

// function wbm_get_paths(doc) {
//     return doc?.physical_locations || [];
// }

// function wbm_source_warehouse(frm, row) {
//     if (frm.doc.stock_entry_type === "Material Receipt") {
//         return row.t_warehouse || frm.doc.to_warehouse || "";
//     }
//     return row.s_warehouse || frm.doc.from_warehouse || "";
// }

// function wbm_target_warehouse(frm, row) {
//     return row.t_warehouse || frm.doc.to_warehouse || "";
// }

// function wbm_cached_paths(frm, row, field) {
//     return wbm_get_paths(frm._wbm_locations?.[row[field]]);
// }

// // Each source and target hierarchy is filtered independently.
// function wbm_setup_location_queries(frm, fields, warehouse_fn) {
//     const [locationField, rackField, shelfField, binField] = fields;

//     frm.set_query(locationField, "items", (doc, cdt, cdn) => {
//         const row = locals[cdt]?.[cdn];
//         if (!row) return wbm_empty_filter();
//         if (fields === WBM_TARGET_FIELDS && frm.doc.stock_entry_type !== "Material Transfer") {
//             return wbm_empty_filter();
//         }
//         const warehouse = warehouse_fn(frm, row);
//         return warehouse ? {filters: {warehouse}} : wbm_empty_filter();
//     });

//     frm.set_query(rackField, "items", (doc, cdt, cdn) => {
//         const row = locals[cdt]?.[cdn];
//         if (!row || !row[locationField]) return wbm_empty_filter();
//         return wbm_name_filter(wbm_cached_paths(frm, row, locationField).map(p => p.rack));
//     });

//     frm.set_query(shelfField, "items", (doc, cdt, cdn) => {
//         const row = locals[cdt]?.[cdn];
//         if (!row || !row[locationField] || !row[rackField]) return wbm_empty_filter();
//         return wbm_name_filter(wbm_cached_paths(frm, row, locationField)
//             .filter(p => p.rack === row[rackField])
//             .map(p => p.shelf));
//     });

//     frm.set_query(binField, "items", (doc, cdt, cdn) => {
//         const row = locals[cdt]?.[cdn];
//         if (!row || !row[locationField] || !row[rackField]) return wbm_empty_filter();
//         return wbm_name_filter(wbm_cached_paths(frm, row, locationField)
//             .filter(p => p.rack === row[rackField]
//                 && (p.shelf || "") === (row[shelfField] || ""))
//             .map(p => p.bin));
//     });
// }

// async function wbm_handle_location_change(frm, cdt, cdn, fields, warehouse_fn, warehouse_label) {
//     const [locationField, rackField, shelfField, binField] = fields;
//     const name = locals[cdt]?.[cdn]?.[locationField];
//     await wbm_clear_fields(cdt, cdn, [rackField, shelfField, binField]);
//     if (!name) return;

//     try {
//         const location = await wbm_load_location(name);
//         const row = locals[cdt]?.[cdn];
//         if (!row || row[locationField] !== name) return;

//         const selectedWarehouse = warehouse_fn(frm, row);
//         if (location.warehouse !== selectedWarehouse) {
//             await frappe.model.set_value(cdt, cdn, locationField, "");
//             frappe.msgprint(__(
//                 "Physical Location belongs to {0}, but selected {1} is {2}.",
//                 [location.warehouse, warehouse_label, selectedWarehouse || __("Not Selected")]
//             ));
//             return;
//         }
//         frm._wbm_locations = frm._wbm_locations || {};
//         frm._wbm_locations[name] = location;
//         frm.refresh_field("items");
//     } catch (error) {
//         console.error("Unable to load physical location", error);
//         frappe.msgprint(__("Unable to load Physical Location. Check permissions."));
//     }
// }

// frappe.ui.form.on("Stock Entry", {
//     setup(frm) {
//         wbm_setup_location_queries(frm, WBM_SOURCE_FIELDS, wbm_source_warehouse);
//         wbm_setup_location_queries(frm, WBM_TARGET_FIELDS, wbm_target_warehouse);
//     },
//     async refresh(frm) {
//         frm._wbm_locations = frm._wbm_locations || {};
//         const names = [...new Set((frm.doc.items || [])
//             .flatMap(row => [row.custom_physical_location, row.custom_target_physical_location])
//             .filter(Boolean))];
//         for (const name of names) {
//             try {
//                 frm._wbm_locations[name] = await wbm_load_location(name);
//             } catch (error) {
//                 console.error("Unable to load Physical Location:", name, error);
//             }
//         }
//     }
// });

// frappe.ui.form.on("Stock Entry Detail", {
//     async s_warehouse(frm, cdt, cdn) {
//         if (frm.doc.stock_entry_type !== "Material Receipt") {
//             await wbm_clear_fields(cdt, cdn, WBM_SOURCE_FIELDS);
//         }
//     },
//     async t_warehouse(frm, cdt, cdn) {
//         if (frm.doc.stock_entry_type === "Material Receipt") {
//             await wbm_clear_fields(cdt, cdn, WBM_SOURCE_FIELDS);
//         } else if (frm.doc.stock_entry_type === "Material Transfer") {
//             await wbm_clear_fields(cdt, cdn, WBM_TARGET_FIELDS);
//         }
//     },
//     async custom_physical_location(frm, cdt, cdn) {
//         await wbm_handle_location_change(
//             frm, cdt, cdn, WBM_SOURCE_FIELDS, wbm_source_warehouse,
//             frm.doc.stock_entry_type === "Material Receipt" ? __("Target Warehouse") : __("Source Warehouse")
//         );
//     },
//     async custom_rack(frm, cdt, cdn) {
//         await wbm_clear_fields(cdt, cdn, ["custom_shelf", "custom_bin"]);
//     },
//     async custom_shelf(frm, cdt, cdn) {
//         await wbm_clear_fields(cdt, cdn, ["custom_bin"]);
//     },
//     async custom_target_physical_location(frm, cdt, cdn) {
//         if (frm.doc.stock_entry_type !== "Material Transfer") return;
//         await wbm_handle_location_change(
//             frm, cdt, cdn, WBM_TARGET_FIELDS, wbm_target_warehouse, __("Target Warehouse")
//         );
//     },
//     async custom_target_rack(frm, cdt, cdn) {
//         await wbm_clear_fields(cdt, cdn, ["custom_target_shelf", "custom_target_bin"]);
//     },
//     async custom_target_shelf(frm, cdt, cdn) {
//         await wbm_clear_fields(cdt, cdn, ["custom_target_bin"]);
//     }
// });

// /** Bulk Apply Physical Location to selected item rows.
//  *  Receipt: target path; Issue and Transfer: source path.
//  *  Transfer destination is selected separately using Target fields.
//  */
// frappe.ui.form.on("Stock Entry", {

//     refresh(frm) {

//         if (frm.doc.docstatus !== 0) return;



//         frm.add_custom_button(

//             __("Apply Location to Items"),

//             () => wbm_bulk_location_dialog(frm),

//             __("Physical Location")

//         );

//     }

// });



// function wbm_bulk_location_dialog(frm) {

//     let availablePaths = [];

//     let selectedLocation = null;

//     let requestId = 0;



//     const dialog = new frappe.ui.Dialog({

//         title: __("Apply Physical Location to Items"),

//         fields: [

//             {

//                 fieldname: "warehouse",

//                 label: __("Warehouse"),

//                 fieldtype: "Link",

//                 options: "Warehouse",

//                 reqd: 1,

//                 onchange() {

//                     dialog.set_value("physical_location", "");

//                     resetPaths();

//                 }

//             },

//             {

//                 fieldname: "physical_location",

//                 label: __("Physical Location"),

//                 fieldtype: "Link",

//                 options: "Bin Master Location",

//                 reqd: 1,

//                 get_query() {

//                     const warehouse = dialog.get_value("warehouse");



//                     return {

//                         filters: {

//                             warehouse: warehouse || "__NO_WAREHOUSE__"

//                         }

//                     };

//                 },

//                 onchange() {

//                     loadPaths();

//                 }

//             },

//             {

//                 fieldname: "storage_path",

//                 label: __("Rack / Shelf / Bin"),

//                 fieldtype: "Select",

//                 options: [""],

//                 reqd: 1

//             },

//             {

//                 fieldname: "apply_to",

//                     label: __("Apply To"),

//                     fieldtype: "Select",

//                     options: [

//                         "Selected Item Rows",

//                         "Only Empty Location Items",

//                         "All Matching Warehouse Items"

//                     ],

//                     default: "Selected Item Rows",

//                     reqd: 1         

//             }

//         ],



//         primary_action_label: __("Apply Location"),



//         async primary_action(values) {

//             try {

//                 const selected = availablePaths.find(

//                     p => p.label === values.storage_path

//                 );



//                 if (!selected || !selectedLocation) {

//                     frappe.throw(

//                         __("Select a valid Rack / Shelf / Bin.")

//                     );

//                 }



//                 if (

//                     selectedLocation.name !== values.physical_location ||

//                     selectedLocation.warehouse !== values.warehouse

//                 ) {

//                     frappe.throw(

//                         __("Selected location does not match Warehouse.")

//                     );

//                 }



//                 const onlyEmpty =

//                     values.apply_to === "Only Empty Location Items";



//                 // const matchingRows = (frm.doc.items || []).filter(row => {*

//                 //     if (row.t_warehouse !== values.warehouse) {*

//                 //         return false;*

//                 //     }*



//                 //     if (onlyEmpty && row.custom_physical_location) {*

//                 //         return false;*

//                 //     }*



//                 //     return true;*

//                 // });*



// const applyTo = values.apply_to;



// const selectedRows = frm.fields_dict.items.grid

//     .get_selected_children();



// const selectedNames = new Set(

//     selectedRows.map(row => row.name)

// );



// if (

//     applyTo === "Selected Item Rows" &&

//     selectedNames.size === 0

// ) {

//     frappe.msgprint(

//         __("Please select at least one Item row using the checkbox.")

//     );

//     return;

// }



//                         const matchingRows = (frm.doc.items || []).filter(row => {



//                             const rowWarehouse = (
//                                 frm.doc.stock_entry_type === "Material Receipt"
//                                     ? (row.t_warehouse || frm.doc.to_warehouse)
//                                     : (row.s_warehouse || frm.doc.from_warehouse)
//                             ) || "";



//                             if (

//                                 String(rowWarehouse).trim() !==

//                                 String(values.warehouse).trim()

//                             ) {

//                                 return false;

//                             }



//                             if (applyTo === "Selected Item Rows") {

//                                 return selectedNames.has(row.name);

//                             }



//                             if (applyTo === "Only Empty Location Items") {

//                                 return !row.custom_physical_location;

//                             }



//                             return true;

//                         });





//                 if (!matchingRows.length) {

//                     frappe.msgprint(

//                         __("No matching Item rows found.")

//                     );

//                     return;

//                 }



//                 // Cache location for your existing query filters.*

//                 frm._wbm_locations = frm._wbm_locations || {};

//                 frm._wbm_locations[values.physical_location] =

//                     selectedLocation;



//                 dialog.get_primary_btn().prop("disabled", true);



//                 for (const row of matchingRows) {

//                     const cdt = row.doctype;

//                     const cdn = row.name;



//                     // Apply parent first, then child levels.*

//                     // Await existing field-change handlers.*

//                     if (

//                         row.custom_physical_location !==

//                         values.physical_location

//                     ) {

//                         await frappe.model.set_value(

//                             cdt, cdn,

//                             "custom_physical_location",

//                             values.physical_location

//                         );

//                     }



//                     await frappe.model.set_value(

//                         cdt, cdn,

//                         "custom_rack",

//                         selected.rack

//                     );



//                     await frappe.model.set_value(

//                         cdt, cdn,

//                         "custom_shelf",

//                         selected.shelf || ""

//                     );



//                     await frappe.model.set_value(

//                         cdt, cdn,

//                         "custom_bin",

//                         selected.bin || ""

//                     );

//                 }



//                 frm.refresh_field("items");

//                 frm.dirty();



//                 dialog.hide();



//                 frappe.show_alert({

//                     message: __(

//                         "Physical Location applied to {0} Item row(s). Save the Stock Entry.",

//                         [matchingRows.length]

//                     ),

//                     indicator: "green"

//                 });



//             } catch (error) {

//                 console.error("Bulk location error:", error);



//                 frappe.msgprint(

//                     error.message || __("Unable to apply location.")

//                 );

//             } finally {

//                 dialog.get_primary_btn().prop("disabled", false);

//             }

//         }

//     });



//     function resetPaths() {

//         requestId++;

//         availablePaths = [];

//         selectedLocation = null;



//         const field = dialog.fields_dict.storage_path;

//         field.df.options = [""];

//         field.refresh();

//         dialog.set_value("storage_path", "");

//     }



//     async function loadPaths() {

//         resetPaths();



//         const name = dialog.get_value("physical_location");

//         const warehouse = dialog.get_value("warehouse");



//         if (!name || !warehouse) return;



//         const currentRequest = requestId;



//         try {

//             const doc = await frappe.db.get_doc(

//                 "Bin Master Location",

//                 name

//             );



//             if (currentRequest !== requestId) return;



//             if (doc.warehouse !== warehouse) {

//                 frappe.msgprint(

//                     __("This Physical Location belongs to another Warehouse.")

//                 );

//                 return;

//             }



//             selectedLocation = doc;



//             availablePaths = (doc.physical_locations || [])

//                 .filter(p => p.rack)

//                 .map((p, index) => ({

//                     rack: p.rack,

//                     shelf: p.shelf || "",

//                     bin: p.bin || "",

//                     label:

//                         `${index + 1}. ${p.rack}` +

//                         (p.shelf ? ` / ${p.shelf}` : "") +

//                         (p.bin ? ` / ${p.bin}` : "")

//                 }));



//             const field = dialog.fields_dict.storage_path;

//             field.df.options = [

//                 "",

//                 ...availablePaths.map(p => p.label)

//             ];

//             field.refresh();



//             if (availablePaths.length === 1) {

//                 dialog.set_value(

//                     "storage_path",

//                     availablePaths[0].label

//                 );

//             }



//         } catch (error) {

//             console.error("Location load failed:", error);



//             frappe.msgprint(

//                 __("Unable to load physical locations.")

//             );

//         }

//     }



//     dialog.show();

// }






const wbmLocationCache = {};

const WBM_SOURCE_FIELDS = ["custom_physical_location", "custom_rack", "custom_shelf", "custom_bin"];

const WBM_TARGET_FIELDS = ["custom_target_physical_location", "custom_target_rack", "custom_target_shelf", "custom_target_bin"];



function wbm_empty_filter() {

    return {filters: {name: ["=", "__WBM_NO_MATCH__"]}};

}



function wbm_name_filter(names) {

    const unique = [...new Set((names || []).filter(Boolean))];

    return unique.length ? {filters: {name: ["in", unique]}} : wbm_empty_filter();

}



async function wbm_clear_fields(cdt, cdn, fields) {

    for (const field of fields) {

        if (locals[cdt]?.[cdn]?.[field]) {

            await frappe.model.set_value(cdt, cdn, field, "");

        }

    }

}



async function wbm_load_location(name) {

    if (!name) return null;

    if (!wbmLocationCache[name]) {

        wbmLocationCache[name] = frappe.db.get_doc("Bin Master Location", name)

            .catch(error => {

                delete wbmLocationCache[name];

                throw error;

            });

    }

    return await wbmLocationCache[name];

}



function wbm_get_paths(doc) {

    return doc?.physical_locations || [];

}



function wbm_source_warehouse(frm, row) {

    if (frm.doc.stock_entry_type === "Material Receipt") {

        return row.t_warehouse || frm.doc.to_warehouse || "";

    }

    return row.s_warehouse || frm.doc.from_warehouse || "";

}



function wbm_target_warehouse(frm, row) {

    return row.t_warehouse || frm.doc.to_warehouse || "";

}



function wbm_cached_paths(frm, row, field) {

    return wbm_get_paths(frm._wbm_locations?.[row[field]]);

}
// Each source and target hierarchy is filtered independently.
function wbm_setup_location_queries(frm, fields, warehouse_fn) {

    const [locationField, rackField, shelfField, binField] = fields;



    frm.set_query(locationField, "items", (doc, cdt, cdn) => {

        const row = locals[cdt]?.[cdn];

        if (!row) return wbm_empty_filter();

        if (fields === WBM_TARGET_FIELDS && frm.doc.stock_entry_type !== "Material Transfer") {

            return wbm_empty_filter();

        }

        const warehouse = warehouse_fn(frm, row);

        return warehouse ? {filters: {warehouse}} : wbm_empty_filter();

    });



    frm.set_query(rackField, "items", (doc, cdt, cdn) => {

        const row = locals[cdt]?.[cdn];

        if (!row || !row[locationField]) return wbm_empty_filter();

        return wbm_name_filter(wbm_cached_paths(frm, row, locationField).map(p => p.rack));

    });



    frm.set_query(shelfField, "items", (doc, cdt, cdn) => {

        const row = locals[cdt]?.[cdn];

        if (!row || !row[locationField] || !row[rackField]) return wbm_empty_filter();

        return wbm_name_filter(wbm_cached_paths(frm, row, locationField)

            .filter(p => p.rack === row[rackField])

            .map(p => p.shelf));

    });



    frm.set_query(binField, "items", (doc, cdt, cdn) => {

        const row = locals[cdt]?.[cdn];

        if (!row || !row[locationField] || !row[rackField]) return wbm_empty_filter();

        return wbm_name_filter(wbm_cached_paths(frm, row, locationField)

            .filter(p => p.rack === row[rackField]

                && (p.shelf || "") === (row[shelfField] || ""))

            .map(p => p.bin));

    });

}



async function wbm_handle_location_change(frm, cdt, cdn, fields, warehouse_fn, warehouse_label) {

    const [locationField, rackField, shelfField, binField] = fields;

    const name = locals[cdt]?.[cdn]?.[locationField];

    await wbm_clear_fields(cdt, cdn, [rackField, shelfField, binField]);

    if (!name) return;



    try {

        const location = await wbm_load_location(name);

        const row = locals[cdt]?.[cdn];

        if (!row || row[locationField] !== name) return;



        const selectedWarehouse = warehouse_fn(frm, row);

        if (location.warehouse !== selectedWarehouse) {

            await frappe.model.set_value(cdt, cdn, locationField, "");

            frappe.msgprint(__(

                "Physical Location belongs to {0}, but selected {1} is {2}.",

                [location.warehouse, warehouse_label, selectedWarehouse || __("Not Selected")]

            ));

            return;

        }

        frm._wbm_locations = frm._wbm_locations || {};

        frm._wbm_locations[name] = location;

        frm.refresh_field("items");

    } catch (error) {

        console.error("Unable to load physical location", error);

        frappe.msgprint(__("Unable to load Physical Location. Check permissions."));

    }

}



frappe.ui.form.on("Stock Entry", {

    setup(frm) {

        wbm_setup_location_queries(frm, WBM_SOURCE_FIELDS, wbm_source_warehouse);

        wbm_setup_location_queries(frm, WBM_TARGET_FIELDS, wbm_target_warehouse);

    },

    async refresh(frm) {

        frm._wbm_locations = frm._wbm_locations || {};

        const names = [...new Set((frm.doc.items || [])

            .flatMap(row => [row.custom_physical_location, row.custom_target_physical_location])

            .filter(Boolean))];

        for (const name of names) {

            try {

                frm._wbm_locations[name] = await wbm_load_location(name);

            } catch (error) {

                console.error("Unable to load Physical Location:", name, error);

            }

        }

    }

});



frappe.ui.form.on("Stock Entry Detail", {

    async s_warehouse(frm, cdt, cdn) {

        if (frm.doc.stock_entry_type !== "Material Receipt") {

            await wbm_clear_fields(cdt, cdn, WBM_SOURCE_FIELDS);

        }

    },

    async t_warehouse(frm, cdt, cdn) {

        if (frm.doc.stock_entry_type === "Material Receipt") {

            await wbm_clear_fields(cdt, cdn, WBM_SOURCE_FIELDS);

        } else if (frm.doc.stock_entry_type === "Material Transfer") {

            await wbm_clear_fields(cdt, cdn, WBM_TARGET_FIELDS);

        }

    },

    async custom_physical_location(frm, cdt, cdn) {

        await wbm_handle_location_change(

            frm, cdt, cdn, WBM_SOURCE_FIELDS, wbm_source_warehouse,

            frm.doc.stock_entry_type === "Material Receipt" ? __("Target Warehouse") : __("Source Warehouse")

        );

    },

    async custom_rack(frm, cdt, cdn) {

        await wbm_clear_fields(cdt, cdn, ["custom_shelf", "custom_bin"]);

    },

    async custom_shelf(frm, cdt, cdn) {

        await wbm_clear_fields(cdt, cdn, ["custom_bin"]);

    },

    async custom_target_physical_location(frm, cdt, cdn) {

        if (frm.doc.stock_entry_type !== "Material Transfer") return;

        await wbm_handle_location_change(

            frm, cdt, cdn, WBM_TARGET_FIELDS, wbm_target_warehouse, __("Target Warehouse")

        );

    },

    async custom_target_rack(frm, cdt, cdn) {

        await wbm_clear_fields(cdt, cdn, ["custom_target_shelf", "custom_target_bin"]);

    },

    async custom_target_shelf(frm, cdt, cdn) {

        await wbm_clear_fields(cdt, cdn, ["custom_target_bin"]);

    }

});



/** Bulk Apply Physical Location to selected item rows.

 *  Receipt: target path; Issue and Transfer: source path.*

 *  Transfer destination is selected separately using Target fields.*

 */

frappe.ui.form.on("Stock Entry", {



    refresh(frm) {



        if (frm.doc.docstatus !== 0) return;







        frm.add_custom_button(



            __("Apply Location to Items"),



            () => wbm_bulk_location_dialog(frm),



            __("Physical Location")



        );



    }



});







function wbm_bulk_location_dialog(frm) {



    let availablePaths = [];



    let selectedLocation = null;



    let requestId = 0;







    const dialog = new frappe.ui.Dialog({



        title: __("Apply Physical Location to Items"),



        fields: [



            {



                fieldname: "warehouse",



                label: __("Warehouse"),



                fieldtype: "Link",



                options: "Warehouse",



                reqd: 1,



                onchange() {



                    dialog.set_value("physical_location", "");



                    resetPaths();



                }



            },



            {



                fieldname: "physical_location",



                label: __("Physical Location"),



                fieldtype: "Link",



                options: "Bin Master Location",



                reqd: 1,



                get_query() {



                    const warehouse = dialog.get_value("warehouse");







                    return {



                        filters: {



                            warehouse: warehouse || "__NO_WAREHOUSE__"



                        }



                    };



                },



                onchange() {



                    loadPaths();



                }



            },



            {



                fieldname: "storage_path",



                label: __("Rack / Shelf / Bin"),



                fieldtype: "Select",



                options: [""],



                reqd: 1



            },



            {



                fieldname: "apply_to",



                    label: __("Apply To"),



                    fieldtype: "Select",



                    options: [



                        "Selected Item Rows",



                        "Only Empty Location Items",



                        "All Matching Warehouse Items"



                    ],



                    default: "Selected Item Rows",



                    reqd: 1         



            }



        ],







        primary_action_label: __("Apply Location"),







        async primary_action(values) {



            try {



                const selected = availablePaths.find(



                    p => p.label === values.storage_path



                );







                if (!selected || !selectedLocation) {



                    frappe.throw(



                        __("Select a valid Rack / Shelf / Bin.")



                    );



                }







                if (



                    selectedLocation.name !== values.physical_location ||



                    selectedLocation.warehouse !== values.warehouse



                ) {



                    frappe.throw(



                        __("Selected location does not match Warehouse.")



                    );



                }







                const onlyEmpty =



                    values.apply_to === "Only Empty Location Items";







                // const matchingRows = (frm.doc.items || []).filter(row => {\



                //     if (row.t_warehouse !== values.warehouse) {\



                //         return false;\



                //     }\







                //     if (onlyEmpty && row.custom_physical_location) {\



                //         return false;\



                //     }\







                //     return true;\



                // });\







const applyTo = values.apply_to;







const selectedRows = frm.fields_dict.items.grid



    .get_selected_children();







const selectedNames = new Set(



    selectedRows.map(row => row.name)



);







if (



    applyTo === "Selected Item Rows" &&



    selectedNames.size === 0



) {



    frappe.msgprint(



        __("Please select at least one Item row using the checkbox.")



    );



    return;



}







                        const matchingRows = (frm.doc.items || []).filter(row => {







                            const rowWarehouse = (

                                frm.doc.stock_entry_type === "Material Receipt"

                                    ? (row.t_warehouse || frm.doc.to_warehouse)

                                    : (row.s_warehouse || frm.doc.from_warehouse)

                            ) || "";







                            if (



                                String(rowWarehouse).trim() !==



                                String(values.warehouse).trim()



                            ) {



                                return false;



                            }







                            if (applyTo === "Selected Item Rows") {



                                return selectedNames.has(row.name);



                            }







                            if (applyTo === "Only Empty Location Items") {



                                return !row.custom_physical_location;



                            }







                            return true;



                        });











                if (!matchingRows.length) {



                    frappe.msgprint(



                        __("No matching Item rows found.")



                    );



                    return;



                }







                // Cache location for your existing query filters.\



                frm._wbm_locations = frm._wbm_locations || {};



                frm._wbm_locations[values.physical_location] =



                    selectedLocation;







                dialog.get_primary_btn().prop("disabled", true);







                for (const row of matchingRows) {



                    const cdt = row.doctype;



                    const cdn = row.name;







                    // Apply parent first, then child levels.\



                    // Await existing field-change handlers.\



                    if (



                        row.custom_physical_location !==



                        values.physical_location



                    ) {



                        await frappe.model.set_value(



                            cdt, cdn,



                            "custom_physical_location",



                            values.physical_location



                        );



                    }







                    await frappe.model.set_value(



                        cdt, cdn,



                        "custom_rack",



                        selected.rack



                    );







                    await frappe.model.set_value(



                        cdt, cdn,



                        "custom_shelf",



                        selected.shelf || ""



                    );







                    await frappe.model.set_value(



                        cdt, cdn,



                        "custom_bin",



                        selected.bin || ""



                    );



                }







                frm.refresh_field("items");



                frm.dirty();







                dialog.hide();







                frappe.show_alert({



                    message: __(



                        "Physical Location applied to {0} Item row(s). Save the Stock Entry.",



                        [matchingRows.length]



                    ),



                    indicator: "green"



                });







            } catch (error) {



                console.error("Bulk location error:", error);







                frappe.msgprint(



                    error.message || __("Unable to apply location.")



                );



            } finally {



                dialog.get_primary_btn().prop("disabled", false);



            }



        }



    });







    function resetPaths() {



        requestId++;



        availablePaths = [];



        selectedLocation = null;







        const field = dialog.fields_dict.storage_path;



        field.df.options = [""];



        field.refresh();



        dialog.set_value("storage_path", "");



    }







    async function loadPaths() {



        resetPaths();







        const name = dialog.get_value("physical_location");



        const warehouse = dialog.get_value("warehouse");







        if (!name || !warehouse) return;







        const currentRequest = requestId;







        try {



            const doc = await frappe.db.get_doc(



                "Bin Master Location",



                name



            );







            if (currentRequest !== requestId) return;







            if (doc.warehouse !== warehouse) {



                frappe.msgprint(



                    __("This Physical Location belongs to another Warehouse.")



                );



                return;



            }







            selectedLocation = doc;







            availablePaths = (doc.physical_locations || [])



                .filter(p => p.rack)



                .map((p, index) => ({



                    rack: p.rack,



                    shelf: p.shelf || "",



                    bin: p.bin || "",



                    label:



                        `${index + 1}. ${p.rack}` +



                        (p.shelf ? ` / ${p.shelf}` : "") +



                        (p.bin ? ` / ${p.bin}` : "")



                }));







            const field = dialog.fields_dict.storage_path;



            field.df.options = [



                "",



                ...availablePaths.map(p => p.label)



            ];



            field.refresh();







            if (availablePaths.length === 1) {



                dialog.set_value(



                    "storage_path",



                    availablePaths[0].label



                );



            }







        } catch (error) {



            console.error("Location load failed:", error);







            frappe.msgprint(



                __("Unable to load physical locations.")



            );



        }



    }







    dialog.show();



}

// ---------------------------------------------------------
// Read-only capacity viewer. Does not change quantities or save.
// ---------------------------------------------------------
frappe.ui.form.on("Stock Entry", {
    refresh(frm) {
        frm.add_custom_button(
            __("View Bin Capacity"),
            () => wbm_show_capacity_dialog(frm),
            __("Physical Location")
        );
    }
});

function wbm_show_capacity_dialog(frm) {
    const rows = (frm.doc.items || []).filter(row => row.item_code);
    if (!rows.length) {
        frappe.msgprint(__("Add at least one Item row first."));
        return;
    }

    const rowOptions = rows.map(row => ({
        value: row.name,
        label: `${row.idx}. ${row.item_code} (${row.qty || 0})`
    }));
    const displayOptions = rowOptions.map(o => o.label);
    const byLabel = Object.fromEntries(rowOptions.map(o => [o.label, o.value]));

    const dialog = new frappe.ui.Dialog({
        title: __("View Rack / Shelf / Bin Capacity"),
        fields: [
            {
                fieldname: "item_row", label: __("Item Row"), fieldtype: "Select",
                options: displayOptions, default: displayOptions[0], reqd: 1
            },
            {
                fieldname: "side", label: __("Location Side"), fieldtype: "Select",
                options: ["Existing / Source", "Transfer Target"],
                default: "Existing / Source", reqd: 1
            },
            {
                fieldname: "level", label: __("Storage Level"), fieldtype: "Select",
                options: ["Rack", "Shelf", "Bin"], default: "Rack", reqd: 1
            },
            {fieldname: "capacity_result", fieldtype: "HTML"}
        ],
        primary_action_label: __("Check Capacity"),
        primary_action: async values => {
            const cdn = byLabel[values.item_row];
            const row = (frm.doc.items || []).find(item => item.name === cdn);
            if (!row) {
                frappe.msgprint(__("Select a valid Item row."));
                return;
            }

            const targetSide = values.side === "Transfer Target";
            const fields = targetSide ? WBM_TARGET_FIELDS : WBM_SOURCE_FIELDS;
            const warehouse = targetSide
                ? wbm_target_warehouse(frm, row)
                : wbm_source_warehouse(frm, row);
            const [locationField, rackField, shelfField, binField] = fields;
            const physical_location = row[locationField] || "";
            const rack = row[rackField] || "";
            const shelf = row[shelfField] || "";
            const bin_name = row[binField] || "";

            if (!warehouse || !physical_location || !rack) {
                frappe.msgprint(__("Select Warehouse, Physical Location and Rack in this Item row first."));
                return;
            }
            if (values.level !== "Rack" && !shelf) {
                frappe.msgprint(__("Select Shelf to check this level."));
                return;
            }
            if (values.level === "Bin" && !bin_name) {
                frappe.msgprint(__("Select Bin to check Bin capacity."));
                return;
            }

            const method = {
                Rack: "get_rack_capacity_summary",
                Shelf: "get_shelf_capacity_summary",
                Bin: "get_bin_capacity_summary"
            }[values.level];
            const args = {warehouse, physical_location, rack};
            if (values.level !== "Rack") args.shelf = shelf;
            if (values.level === "Bin") args.bin_name = bin_name;
            const resultField = dialog.fields_dict.capacity_result;
            resultField.$wrapper.html(`<p class="text-muted">${__("Checking recorded capacity...")}</p>`);
            dialog.get_primary_btn().prop("disabled", true);
            try {
                const response = await frappe.call({
                    method: `warehouse_bin_manager.stock_entry_integration.${method}`,
                    args
                });
                const data = response.message || {};
                const escape = value => frappe.utils.escape_html(String(value ?? ""));
                const number = value => Number(value || 0).toLocaleString(undefined, {maximumFractionDigits: 2});
                const cap = Number(data.capacity_slots || 0);
                const occupied = Number(data.occupied_slots || 0);
                const available = Number(data.available_slots || 0);
                const pct = cap > 0 ? Math.max(0, Math.min(100, occupied / cap * 100)) : 0;
                const warning = data.complete_for_enforcement === false
                    ? `<p class="text-muted small">${__("Recorded Stock Entry movements only; historical/unallocated stock and other voucher types are excluded.")}</p>`
                    : "";
                const units = __("slots");
                resultField.$wrapper.html(`
                    <div class="border rounded p-3 mt-3">
                      <h5>${escape(data.scope || values.level)}: ${escape(data.name || rack)}</h5>
                      <p class="text-muted small">${escape(warehouse)} / ${escape(physical_location)}</p>
                      <div><strong>${__("Capacity")}:</strong> ${number(cap)} ${units}</div>
                      <div><strong>${__("Occupied")}:</strong> ${number(occupied)} ${units}</div>
                      <div><strong>${__("Available")}:</strong> ${number(available)} ${units}</div>
                      <div><strong>${__("Utilization")}:</strong> ${number(data.utilization_percent)}%</div>
                      <div class="progress mt-2" style="height:10px">
                        <div class="progress-bar" role="progressbar" style="width:${pct}%"></div>
                      </div>
                      ${data.capacity_is_inherited ? `<p class="small mt-2">${__("Capacity inherited from parent (shared limit).")}</p>` : ""}
                      ${warning}
                    </div>
                `);
            } catch (error) {
                console.error("Bin capacity lookup failed", error);
                resultField.$wrapper.html(`<p class="text-danger">${__("Unable to load capacity. Check server error and permissions.")}</p>`);
            } finally {
                dialog.get_primary_btn().prop("disabled", false);
            }
        }
    });
    dialog.show();
}




/* =====================================================
   Warehouse Bin Manager - Stock Entry Toolbar Order

   Physical Location → Create → Get Items From
   ===================================================== */

function wbm_reorder_toolbar_buttons(frm) {

    const $toolbar = $(frm.page.wrapper)
        .find(".custom-actions")
        .first();

    if (!$toolbar.length) {
        return;
    }

    function findButtonGroup(label) {

        return $toolbar
            .find(".inner-group-button")
            .filter(function () {

                const text = $(this)
                    .children("button")
                    .first()
                    .text()
                    .trim();

                return text === label;

            })
            .first();
    }

    const $physical = findButtonGroup("Physical Location");
    const $create = findButtonGroup("Create");
    const $getItems = findButtonGroup("Get Items From");

    if (
        !$physical.length ||
        !$create.length ||
        !$getItems.length
    ) {
        console.warn(
            "WBM: Could not find all three toolbar buttons."
        );
        return;
    }

    // Move the existing groups, preserving click handlers.
    $physical.insertBefore($create);
    $getItems.insertAfter($create);

    console.log(
        "WBM: Toolbar reordered successfully."
    );
}


// Register a separate event without replacing your existing handlers.
frappe.ui.form.on("Stock Entry", {

    refresh(frm) {

        setTimeout(() => {
            wbm_reorder_toolbar_buttons(frm);
        }, 500);

    }

});
