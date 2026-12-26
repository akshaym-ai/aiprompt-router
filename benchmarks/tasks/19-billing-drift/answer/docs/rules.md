# Billing rules

Agreed with finance. If the code disagrees with this page, the code is wrong.

## Money
- Amounts are whole numbers in the currency's smallest unit. Most currencies have 2 decimals,
  JPY and KRW have none, KWD and BHD have 3.
- Prices in an import are exact decimals and can be finer than the smallest unit, like 0.0125 each.
- Rounding is always half up (0.5 becomes 1).

## Invoices
- A line's net is quantity x unit price, less the line's discount percentage, rounded once.
- A coupon is a fixed amount in the order's currency. It is taken off the line nets before tax, split in
  proportion to them, and never takes off more than they add up to.
- Splitting an amount: every part is first rounded down, then the units left over go one each to the
  parts that lost the largest fraction. On a tie the earlier line wins.
- Tax is worked out once per tax rate, on the sum of the nets (after coupon) at that rate. It is then
  split back over those lines in proportion to their nets, with the same splitting rule.
- The invoice day is the day the order was placed where the customer is.

## Refunds
- A refund gives back a number of units of a line. After k of n units have been refunded in total, the
  customer has got back net x k / n and tax x k / n, each rounded. A refund pays the difference between that
  and what was already paid back, so a full refund always returns exactly what was charged.
- Every refund request has an id. The same id sent twice is one refund. Different ids are different
  refunds, even when everything else about them is equal.

## Ledger
- An invoice debits `receivable` with the total and credits `revenue` with the nets and `tax` with the tax.
  A refund does the reverse. Debits are positive.
- Each entry is also kept in USD. The receivable and the tax are converted and rounded; revenue is whatever makes
  the entry balance.
- The rate is the one for the invoice day, or the latest one before it if that day has none.
- Refunds use the invoice's rate, not the rate on the day of the refund. In USD they follow the same idea as
  above: convert the total refunded so far, and post the difference from what was posted before.
  A fully refunded order leaves zero in every account, in both currencies.

## Statements
- A monthly statement has the customer's charges and refunds whose day, where the customer is, falls in
  that month.
