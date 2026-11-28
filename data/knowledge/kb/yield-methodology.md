# Gross Rental Yield Methodology

Demo knowledge base – not official property or investment guidance.

In PropMatch AI's synthetic demo dataset, gross rental yield expresses estimated annual rent as a percentage of property purchase price: rental_yield = round((estimated_annual_rent / price_aed) * 100, 2). This figure represents gross rental return before deducting annual service charges, maintenance, vacancy, or financing expenses.

During hybrid ranking, the Yield component (default weight 0.10) activates only when the user indicates investment or yield intent. When a preferred_yield target is supplied, properties meeting or exceeding the target score between 0.85 and 1.00; properties below target scale proportionally. For general investment queries without a numeric target, yields are normalized across a 3.5% to 8.5% reference band.
