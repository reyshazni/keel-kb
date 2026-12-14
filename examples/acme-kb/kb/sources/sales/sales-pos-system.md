---
id: sales-pos-system
title: Point of sale (POS) system
summary: The POS holds every order, refund, service ticket and the daily sales report. It is the system of record for orders.
type: source
domain: sales
owner: store-manager
status: active
classification: internal
sources: [https://pos.example.com]
last_reviewed: 2026-11-20
review_by: 2027-05-20
aliases: [POS, till, cash register, punto de venta, caja]
system: Cloud POS
location: https://pos.example.com
access: All store staff have a login. Ask the store manager for a new account.
system_of_record: true
refresh: live
---

# Point of sale (POS) system

## What lives here
Orders, refunds, service tickets, customer contact details, and the day report.

## How to get an answer
Search by order id or ticket number. For trends, use the monthly export loaded as [[data-orders]].

## Do not copy
Customer names and contact details stay in the POS.
