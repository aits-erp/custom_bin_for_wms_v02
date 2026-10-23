
/*
 * Warehouse Bin Manager
 * Shared Physical Location UI
 *
 * Purchase Receipt
 * Delivery Note
 * Sales Invoice
 * Purchase Invoice
 *
 * Warehouse -> Physical Location -> Rack -> Shelf -> Bin
 *
 * Does not override ERPNext stock or accounting logic.
 */

(function () {
    "use strict";

    const WBM_DOCUMENTS = {
        "Purchase Receipt": "Purchase Receipt Item",
        "Delivery Note": "Delivery Note Item",
        "Sales Invoice": "Sales Invoice Item",
        "Purchase Invoice": "Purchase Invoice Item"
    };

    const EMPTY_LINK = "__WBM_NO_MATCH__";

    const LOCATION_FIELDS = [
        "custom_physical_location",
        "custom_rack",
        "custom_shelf",
        "custom_bin"
    ];

    const locationCache = {};
    const pendingRequests = {};

    function currentRow(cdt, cdn) {
        return locals[cdt] && locals[cdt][cdn];
    }

    function allowedNames(values) {
        const unique = [...new Set(values.filter(Boolean))];

        return unique.length ? unique : [EMPTY_LINK];
    }

    function linkFilter(values) {
        return {
            name: ["in", allowedNames(values)]
        };
    }

    function configuredPaths(locationName) {
        const location = locationCache[locationName];

        return location && location.physical_locations
            ? location.physical_locations
            : [];
    }

    async function loadLocation(locationName) {
        if (!locationName) {
            return null;
        }

        if (locationCache[locationName]) {
            return locationCache[locationName];
        }

        if (!pendingRequests[locationName]) {
            pendingRequests[locationName] = frappe.db
                .get_doc("Bin Master Location", locationName)
                .then(function (doc) {
                    locationCache[locationName] = doc;
                    return doc;
                })
                .finally(function () {
                    delete pendingRequests[locationName];
                });
        }

        return pendingRequests[locationName];
    }

    function matchingPaths(row, level) {
        if (!row || !row.custom_physical_location) {
            return [];
        }

        let paths = configuredPaths(
            row.custom_physical_location
        );

        if (level === "rack") {
            return paths;
        }

        paths = paths.filter(function (p) {
            return p.rack === row.custom_rack;
        });

        if (level === "shelf") {
            return paths;
        }

        paths = paths.filter(function (p) {
            return (p.shelf || "") === (
                row.custom_shelf || ""
            );
        });

        return paths;
    }

    function configureQueries(frm) {
        // Physical Location must belong to Item Warehouse.
        frm.set_query(
            "custom_physical_location",
            "items",
            function (doc, cdt, cdn) {
                const row = currentRow(cdt, cdn);

                if (!row || !row.warehouse) {
                    return {
                        filters: linkFilter([])
                    };
                }

                return {
                    filters: {
                        warehouse: row.warehouse
                    }
                };
            }
        );

        frm.set_query(
            "custom_rack",
            "items",
            function (doc, cdt, cdn) {
                const row = currentRow(cdt, cdn);

                if (!row) {
                    return {
                        filters: linkFilter([])
                    };
                }

                const racks = matchingPaths(
                    row,
                    "rack"
                ).map(p => p.rack);

                return {
                    filters: linkFilter(racks)
                };
            }
        );

        frm.set_query(
            "custom_shelf",
            "items",
            function (doc, cdt, cdn) {
                const row = currentRow(cdt, cdn);

                if (!row || !row.custom_rack) {
                    return {
                        filters: linkFilter([])
                    };
                }

                const shelves = matchingPaths(
                    row,
                    "shelf"
                ).map(p => p.shelf);

                return {
                    filters: linkFilter(shelves)
                };
            }
        );

        frm.set_query(
            "custom_bin",
            "items",
            function (doc, cdt, cdn) {
                const row = currentRow(cdt, cdn);

                if (!row || !row.custom_rack) {
                    return {
                        filters: linkFilter([])
                    };
                }

                const bins = matchingPaths(
                    row,
                    "bin"
                ).map(p => p.bin);

                return {
                    filters: linkFilter(bins)
                };
            }
        );
    }

    async function clearFields(cdt, cdn, names) {
        for (const fieldname of names) {
            await frappe.model.set_value(
                cdt,
                cdn,
                fieldname,
                ""
            );
        }
    }

    async function refreshLocationCache(frm) {
        const rows = frm.doc.items || [];

        const locationNames = [
            ...new Set(
                rows
                    .map(row => row.custom_physical_location)
                    .filter(Boolean)
            )
        ];

        await Promise.all(
            locationNames.map(function (name) {
                return loadLocation(name)
                    .catch(function (error) {
                        console.warn(
                            "WBM: Unable to load location",
                            name,
                            error
                        );
                    });
            })
        );

        frm.refresh_field("items");
    }

    async function validateSelectedLocation(
        frm,
        cdt,
        cdn
    ) {
        const row = currentRow(cdt, cdn);

        if (!row || !row.custom_physical_location) {
            return;
        }

        const locationName = row.custom_physical_location;

        try {
            const location = await loadLocation(
                locationName
            );

            // User may have selected another location
            // while the request was loading.
            const latest = currentRow(cdt, cdn);

            if (
                !latest ||
                latest.custom_physical_location !== locationName
            ) {
                return;
            }

            if (location.warehouse !== latest.warehouse) {
                await clearFields(
                    cdt,
                    cdn,
                    LOCATION_FIELDS
                );

                frappe.msgprint({
                    title: __("Invalid Physical Location"),
                    indicator: "red",
                    message: __(
                        "Selected Physical Location does not belong to the Item Warehouse."
                    )
                });
            }

            frm.refresh_field("items");

        } catch (error) {
            console.error(
                "WBM: Physical Location loading failed",
                error
            );

            frappe.msgprint({
                title: __("Physical Location Error"),
                indicator: "red",
                message: __(
                    "Unable to load Physical Location configuration. Please check permissions and try again."
                )
            });
        }
    }

    function registerChildHandlers(childDoctype) {
        const handlers = {};

        handlers.warehouse = async function (
            frm,
            cdt,
            cdn
        ) {
            await clearFields(
                cdt,
                cdn,
                LOCATION_FIELDS
            );

            frm.refresh_field("items");
        };

        handlers.custom_physical_location =
            async function (frm, cdt, cdn) {

                await clearFields(
                    cdt,
                    cdn,
                    [
                        "custom_rack",
                        "custom_shelf",
                        "custom_bin"
                    ]
                );

                await validateSelectedLocation(
                    frm,
                    cdt,
                    cdn
                );
            };

        handlers.custom_rack = async function (
            frm,
            cdt,
            cdn
        ) {
            await clearFields(
                cdt,
                cdn,
                [
                    "custom_shelf",
                    "custom_bin"
                ]
            );

            frm.refresh_field("items");
        };

        handlers.custom_shelf = async function (
            frm,
            cdt,
            cdn
        ) {
            await clearFields(
                cdt,
                cdn,
                ["custom_bin"]
            );

            frm.refresh_field("items");
        };

        frappe.ui.form.on(
            childDoctype,
            handlers
        );
    }

    function registerParentHandlers(parentDoctype) {
        frappe.ui.form.on(parentDoctype, {
            setup(frm) {
                configureQueries(frm);
            },

            refresh(frm) {
                configureQueries(frm);
                refreshLocationCache(frm);
            }
        });
    }

    Object.entries(WBM_DOCUMENTS).forEach(
        function ([parentDoctype, childDoctype]) {
            registerParentHandlers(parentDoctype);
            registerChildHandlers(childDoctype);
        }
    );

    console.log(
        "WBM: Shared Stock Document Bin UI loaded"
    );

})();
