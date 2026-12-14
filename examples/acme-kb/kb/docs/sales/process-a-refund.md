---
id: sales-process-a-refund
title: Process a refund above the approval limit
summary: How sales staff process a refund, and who approves refunds above 200 USD.
type: sop
domain: sales
owner: store-manager
status: active
classification: internal
sources: [raw/company/acme-handbook.md]
last_reviewed: 2026-11-20
review_by: 2027-05-20
aliases: [money back, return, reembolso, devolución, devolver dinero]
part_of: [sales-handle-a-return]
depends_on: [finance-approval-limits]
uses: [sales-pos-system, data-orders]
---

# Process a refund above the approval limit

## Purpose
Use this when a customer asks for money back on an order.

## Steps
1. Find the order in the POS by order id. See [[sales-pos-system]].
2. Check that the order is at most 30 days old. Older orders get store credit, not cash.
3. If the refund is up to 200 USD, approve it yourself.
4. If the refund is above 200 USD, ask the approver named in [[finance-approval-limits]].
5. Refund to the original payment method. Mark the order as refunded in the POS.

## Rules and limits
- Refund window: 30 days from the order date.
- Bikes that were ridden more than 50 km get store credit only.
- Service (labor) is never refunded. Offer a free redo within 30 days instead.
