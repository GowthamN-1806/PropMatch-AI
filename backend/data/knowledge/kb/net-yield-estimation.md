# Estimated Net Yield Calculation

Demo knowledge base – not official property or investment guidance.

While the property table directly stores gross rental_yield and annual service_charge in AED, estimated net rental yield can be approximated deterministically from database fields alone using: net_annual_rent = estimated_annual_rent - service_charge, and estimated_net_yield = (net_annual_rent / price_aed) * 100.

Because PropMatch AI does not model personal mortgage rates, agency commissions, utility bills, or vacancy periods in its Phase 1–5 synthetic schema, this simplified net yield reflects only gross estimated rent minus the synthetic annual service charge. Users should treat all yield figures as illustrative synthetic demo calculations rather than actual financial or brokerage projections.
