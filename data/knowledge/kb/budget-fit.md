# Budget Fit Scoring

Demo knowledge base – not official property or investment guidance.

The Budget Fit component evaluates how closely a property's AED price aligns with the user's stated budget_min and budget_max preferences, using a configurable default weight of 0.25 when active. Properties inside the requested [budget_min, budget_max] interval receive a full score of 1.0.

If a property falls below an explicitly requested budget_min, its score decreases gradually in proportion to the shortfall. If a soft budget_max were ever exceeded, the score decays smoothly over a 30% overshoot band. However, SQL hard filtering enforces explicit maximum budgets before ranking so candidates above an explicit budget_max do not enter the ranked list.
