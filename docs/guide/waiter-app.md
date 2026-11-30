---
title: Waiter app and guest QR
description: Waiters order at the table from their phones; guests scan a table QR code to see the menu, order or call a waiter.
order: 9
---

# Waiter app and guest QR

## The waiter app

Waiters take orders at the table on an Android phone or iPhone. Orders go to the POS and the kitchen, and guests' calls ring on the waiters' phones.

![The waiter app floor](images/waiter-floor.webp)

### 1. Add the waiter and their login

In the manager app, open **Waiters** › **Add waiter**:

| Field | What to enter |
|---|---|
| **Name** | The waiter's name |
| **Phone** | Optional |
| **POS PIN** | Optional: a PIN if they also use the desktop POS |
| **Branch** and **Outlets this waiter works at** | Their outlets, or **All outlets** |

Save. Open the waiter again and, under **Waiter app login**, click **Create login**. The manager app shows the **Server**, **Username** and **Password** to give the waiter. The password is shown only now; you can set a new one later with **New password**.

![Waiters](images/m-waiters.webp)

### 2. Install the app

Install the Serve POS waiter app from Google Play or the App Store (the links are on the Serve POS website once the apps are published). Developers can also build it from the [waiterapp repository](https://github.com/badeeltechnology/waiterapp).

### 3. Sign in

1. **Connect to your restaurant**: paste the server address the manager gave (your site, `https://your.site`) and tap **Continue**.
2. **Sign in** with the username and password.
3. Choose the outlet.

The waiter can then turn on **Fingerprint unlock**, so the next sign-in is a touch.

### 4. Take orders

On the **Floor**, tap a table, add items with their modifiers, and send. The order appears on the POS and prints in the kitchen. If **Auto-accept waiter orders** is off ([print format](print-format.md#print-document-settings)), the cashier accepts it first, in **Waiter app** at the top of the POS.

The cashier takes the payment at the POS as usual.

### Calls ring on the waiters' phones

When a guest taps **Call waiter**, every waiter at the outlet gets a notification. The first one to tap **I'm going** takes the call; the others see who took it.

For the phones to ring even when the app is closed, add a push notification key once:

1. In the [Firebase console](https://console.firebase.google.com), open your project (or create one) › **Project settings** › **Service accounts** › **Generate new private key**. A JSON file downloads.
2. In the manager app, open **Settings** › **Push notifications**, paste the contents of the file and click **Save key**.
3. Click **Send a test**.

## Guest QR menu

Each table gets a QR code. Guests scan it with their phone camera to see the menu with photos in English or Arabic, order, or call a waiter. There is no app to install.

![The guest menu](images/guest-menu.webp)

### 1. Turn it on for the outlet

In the manager app, open **Outlets**, click the outlet and turn on **Guests can order from the table QR code**. There you also choose how guest orders are checked (below), the hours, and the name guests see.

The rest of the guest page is in ERPNext, in the outlet's **POS Profile** › **POS Configurations** › **Guest Calling & Branding**:

| Field | What it does |
|---|---|
| **Enable Guest Calling** | Turns on the QR menu and **Call waiter** for this outlet |
| **Online Order Waiter** | The waiter that guest orders are put under, for example a waiter called *Online* |
| **Online Order Start Time** and **End Time** | When guests can order. Leave both empty for all day. |
| **Guest Orders** | How guest orders are checked (below) |
| **Accept Old QR Codes** | Only while you replace QR codes printed before table keys existed (below) |
| **Restaurant Display Name**, **Description** and **Logo** | What guests see at the top |
| **Venue Name** and **Venue Logo** | For outlets inside a hotel or resort |
| **Menu Images** | Photos of your printed menu, which guests can swipe through |

### 2. Print the QR codes

In the manager app, open **Tables and rooms** › **Print QR codes**. Print the sheet and put each code on its table.

Each code carries the table's own **secret key**. The guest page opens only with that key, so nobody can order for a table by typing its address or guessing table names: they need to scan the code at the table.

If a photo of a code goes around, or a code is stolen, click **New codes** on the same page. The codes on those tables stop working at once; print the new ones and replace them.

> **Codes printed before this version** have no key. When you update, outlets that already took guest orders keep accepting them (**Accept Old QR Codes** is turned on for them), so nothing stops on the day. An old code could be used from anywhere, so **every order from an old code waits for the cashier**, marked *Old QR code: reprint this table's code*. Print new codes for every table, then turn **Accept Old QR Codes** off (manager app › **Outlets**, the outlet shows *Old QR codes on* until you do).

### 3. What happens to a guest order

The order lands on the POS like a waiter order. How it reaches the kitchen depends on **Check guest orders** (manager app › **Outlets**):

| Choice | What happens |
|---|---|
| **Confirm the first order from each phone** (recommended) | The first order from a phone waits on the POS with a red *Guest order: check before accepting* banner, even when auto-accept is on. The cashier checks someone is at that table and accepts it. Later orders from the same phone go straight through. |
| **Confirm every order** | Every guest order waits for the cashier. |
| **Send every order to the POS** | Guest orders are treated like waiter orders. Only where staff watch every table. |

Only a cashier's tap accepts an order that waits: the server refuses it from auto-accept. **Update every POS** before you rely on this: a POS older than this version never receives the orders that wait (so it cannot accept them by itself), and they stay pending until an updated POS accepts them.

The guest sees its status on their phone. The cashier takes the payment at the end as usual. Outlets that take payment online (pay first) send nothing to the POS until the payment has gone through.

Other protections are always on:

- Prices come from ERPNext, never from the phone, and only items on this outlet's guest menu can be ordered.
- At most 20 of one item and 30 lines in one guest order, 10 orders and 3 waiter calls per table an hour, and limits per phone and internet address.
- Each guest order and call records the guest's internet address.

**Next:** [Recipes and food cost](recipes.md)
