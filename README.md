# LaundryTrack

**A Web-Based Management System for Small Neighborhood Laundry Shops**

Stack: Django (Python) + PostgreSQL, web-based (desktop/laptop browser within the shop)

## Description

LaundryTrack is a web-based system that manages the daily operations of a small laundry shop. Many small shops still record orders on paper claim slips and notebooks and compute prices by hand with a calculator. As a result, orders get lost or mixed up, prices are miscalculated, staff cannot quickly tell the status of a customer's laundry, and owners have no reliable data on income, busy days, or popular services.

LaundryTrack replaces this with a single system that stores customer records, laundry orders (items, weight, service type, price, and due date), order status, and payment records. Counter staff can create an order, print a receipt with a unique order number, update its status (Received, Washing, Drying, Folding, Ready for Pickup, Claimed), and record payment. Prices are computed automatically from the weight and the selected service (e.g., wash only, wash and fold, dry only). Every order keeps a traceable history, so staff can quickly find an order, see its status, and know which orders are unpaid or overdue. The owner can search and filter records and view daily and monthly sales summaries.

### Users

| Role | Access |
|---|---|
| **Admin / Owner** | Full access: manages staff accounts, service types and prices, and views sales and workload reports. |
| **Counter Staff** | Registers customers, creates laundry orders, updates order status, records payments and claiming of finished laundry. |
| **Customers** | Register an account and, once staff link it, view their own orders, status, and balance, and get a notice when laundry is ready for pickup. They cannot change orders or open shop records. |

### Objectives

1. Create, view, update, and delete customer and laundry order records.
2. Compute the price of each order automatically based on weight and service type.
3. Track the status of each order from receiving to claiming.
4. Search and filter orders by customer name, order number, status, date, or payment status.
5. Record payments and identify unpaid or unclaimed orders.
6. Generate daily and monthly sales summary reports.
7. Provide secure login with separate access for the owner/admin, counter staff, and customers.
8. Let customers track their own orders and notify them when laundry is ready for pickup.

### Modules

- Customer Management
- Order Management (automatic price computation and printable receipt)
- Order Status Tracking
- Payment Recording
- Service and Price Management
- Reports (daily and monthly sales, unpaid and unclaimed orders)
- Customer Order Tracking (own orders and pickup notices)

## Project Structure

Each area of the shop is its own Django app, with its own models, forms, views, URLs, and tests. Templates are kept together in `templates/`, in one folder per app.

| App | Contents |
|---|---|
| `accounts` | `User`, `UserProfile`, sign-in, role checks, staff accounts |
| `customers` | `Customer`, and linking it to an online account |
| `services` | `ServiceType` (services and prices) |
| `orders` | `Order`, `OrderItem`, `OrderStatusHistory`, receipts, claiming, customer order pages, pickup notices |
| `payments` | `Payment` |
| `reports` | Sales, unpaid, unclaimed, and workload reports (no tables) |
| `dashboard` | Landing page for each role (no tables) |
| `admin` | Database admin at `/admin/`, open to Admin accounts only (no tables) |
| `core` | Code shared by the other apps: base layout, styles, money, dates, pagination |

`orders/services.py` and `reports/services.py` hold the business logic that views call. Do not confuse them with the `services` app.

## Running the System

1. Copy `.env.example` to `.env` and fill in `SECRET_KEY` and the PostgreSQL values.
2. Start PostgreSQL: `docker compose up -d`
3. Install the packages in a virtual environment: `pip install -r requirements.txt`
4. Create the tables: `python manage.py migrate`
5. Create the first Admin: `python manage.py createsuperuser`
6. Start the server: `python manage.py runserver`, then open <http://localhost:8000/>

Sign in as the Admin to add services and staff accounts. People who register themselves are customers. They have no access to shop records unless an Admin gives them a role under **Staff accounts**.

### Customer Order Tracking

1. The customer registers on the site and tells the counter staff their username.
2. Staff check who they are, open their page under **Customers**, and enter the username under **Online account**.
3. The customer signs in to **My orders** to see their own orders, status, payments, and balance. Other customers' orders are not found, and staff names and remarks are not shown.

When an order becomes Ready for Pickup, the customer sees a notice and a count in the menu until the order is claimed. They are also emailed if a mail server is set up (see the `EMAIL_` values in `.env.example`). In development, the email is printed to the terminal instead. Staff are told when a customer has no linked account, so they can call them.

### Database Admin

Admin accounts can open **Database admin** in the menu, or go to `/admin/`, to add, change, and delete the records in every table. Everyone else is refused.

- Order items are edited inside their order. Order numbers, prices, totals, and payment status are computed, so they are shown but not typed in.
- Changing an order's status there is logged in its status history. Unlike the Orders pages, it can also reopen a claimed order.
- An order with payments, or a customer or service with orders, cannot be deleted until those records are.
- Admins cannot remove their own access, and only a superuser can change another superuser.
- Each change is logged with who made it, when, and which fields changed.

These pages are LaundryTrack's own, not Django's prebuilt admin. `admin/tables.py` describes each table (columns, search, filters, form, and rules), and one set of views in `admin/views.py` serves them all. `django.contrib.admin` stays installed only for its change log table.

Run the tests with `python manage.py test`.

### Deploying

Set these environment variables on the hosting platform:

| Variable | Value |
|---|---|
| `SECRET_KEY` | A new random key, different from the one on your computer |
| `ALLOWED_HOSTS` | The site's host name, without `https://` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | From the hosted database |
| `POSTGRES_SSLMODE` | `require` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASSWORD`, `EMAIL_FROM` | Optional, from a mail provider. Without them, pickup notices appear only in the customer's account |

Leave `DEBUG` unset. The platform must provide HTTPS and send the `X-Forwarded-Proto` header.

- **Build command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- **Before each release:** `python manage.py migrate`
- **Start command:** `gunicorn laundrytrack.wsgi`

## Functional Requirements

### FR-1 Authentication and Access Control
- FR-1.1 Users log in with a username and password; without logging in, only the home, login, and registration pages open.
- FR-1.2 The system has two shop roles, Admin/Owner and Staff, and customer accounts without a role. It restricts pages and actions accordingly.
- FR-1.3 Admin can create, update, deactivate, and reset passwords of staff accounts.
- FR-1.4 Users can log out, and sessions expire after a period of inactivity.

### FR-2 Customer Management
- FR-2.1 Staff can add a customer with name and contact number (address and notes optional).
- FR-2.2 Staff can view, edit, and delete customer records.
- FR-2.3 Staff can search customers by name or contact number.
- FR-2.4 A customer's profile shows their order history and any unpaid orders.
- FR-2.5 The system prevents deleting a customer who has existing orders (deactivate or archive instead).

### FR-3 Service and Price Management
- FR-3.1 Admin can add, edit, and deactivate service types (e.g., Wash Only, Wash and Fold, Dry Only).
- FR-3.2 Admin can set and update the price per kilogram (and optional minimum weight) of each service.
- FR-3.3 Price changes apply only to new orders; existing orders keep the price they were created with.
- FR-3.4 Staff can view active services and prices but cannot change them.

### FR-4 Order Management
- FR-4.1 Staff can create an order for a customer by selecting one or more services and entering the weight, item description, and due date.
- FR-4.2 The system generates a unique order number for every order.
- FR-4.3 The system computes each line subtotal (weight × price per kg) and the order total automatically; staff cannot enter prices by hand.
- FR-4.4 Staff can view, edit, and delete orders. Editing weight or services recomputes the total; orders that are already Claimed cannot be edited.
- FR-4.5 The system prints a receipt showing the order number, customer, items, weight, service, total, payment status, and due date.
- FR-4.6 Staff can reprint the receipt of any existing order.

### FR-5 Order Status Tracking
- FR-5.1 Each order has one of these statuses: Received, Washing, Drying, Folding, Ready for Pickup, Claimed.
- FR-5.2 Staff can update an order's status; the new order starts as Received.
- FR-5.3 Every status change is logged with the old status, new status, user, and date and time.
- FR-5.4 The order detail page shows the full status history.
- FR-5.5 Marking an order as Claimed records the claim date and who picked it up.
- FR-5.6 The system flags orders as overdue when the due date has passed and the order is not yet Claimed.

### FR-6 Payment Recording
- FR-6.1 Staff can record a payment against an order with amount, method (e.g., Cash, GCash), and optional reference number.
- FR-6.2 The system supports partial payments and updates the order's payment status (Unpaid, Partial, Paid) automatically.
- FR-6.3 The system shows the remaining balance of an order and does not accept a payment greater than the balance.
- FR-6.4 The system can list all unpaid and partially paid orders.
- FR-6.5 The system warns staff when claiming an order that still has an unpaid balance.

### FR-7 Search and Filtering
- FR-7.1 Staff can search orders by order number or customer name.
- FR-7.2 Staff can filter orders by status, payment status, and date (received or due date range).
- FR-7.3 Filters can be combined, and results are paginated and sortable by date.

### FR-8 Reports (Admin)
- FR-8.1 Daily sales summary: total payments received per day, with number of orders and total kilos.
- FR-8.2 Monthly sales summary: total payments received per month, with a breakdown by service type to show popular services.
- FR-8.3 Unpaid orders report: orders with an outstanding balance and the amount owed.
- FR-8.4 Unclaimed orders report: orders that are Ready for Pickup and not yet claimed, including how many days they have waited.
- FR-8.5 Workload view: number of orders currently in each status, plus overdue orders.
- FR-8.6 Reports can be filtered by date range and printed or exported (e.g., CSV).

### FR-9 Customer Order Tracking
- FR-9.1 Customers can register their own account.
- FR-9.2 Staff can link a customer record to one customer account, and unlink it. Customers cannot link themselves.
- FR-9.3 A linked customer can view their own orders, including status, items, payments, and balance, but cannot change them.
- FR-9.4 Customers cannot open other customers' orders or any shop page.
- FR-9.5 When an order becomes Ready for Pickup, the customer sees a notice in their account until it is claimed, and is emailed if a mail server is set up.
- FR-9.6 The system tells staff when the customer of a ready order has no linked account.

### Non-Functional Requirements
- Web-based and usable on a desktop or laptop browser within the shop.
- Passwords are stored hashed; role checks are enforced on the server side.
- Monetary values use fixed-precision decimals to avoid rounding errors.
- Order, payment, and status history records are retained to keep the system auditable.

## Entities and Attributes

PK = primary key, FK = foreign key. Types follow Django field conventions.

### 1. User (staff, admin, and customer accounts)

Extends Django's `AbstractUser`.

| Attribute | Type | Notes |
|---|---|---|
| user_id | PK, AutoField | |
| username | CharField, unique | Login name |
| password | CharField | Hashed |
| first_name | CharField | |
| last_name | CharField | |
| email | EmailField | Optional |
| role | CharField (choices) | `ADMIN` or `STAFF`; empty for customers |
| is_active | BooleanField | Deactivate instead of deleting |
| date_joined | DateTimeField | |
| last_login | DateTimeField | |

### 2. Customer

| Attribute | Type | Notes |
|---|---|---|
| customer_id | PK, AutoField | |
| first_name | CharField | |
| last_name | CharField | |
| contact_number | CharField | Used for lookup when a claim slip is lost |
| address | TextField | Optional |
| notes | TextField | Optional (e.g., fabric or detergent preferences) |
| user | OneToOneField → User | Optional; the account the customer tracks orders with. Set to null if that account is deleted |
| created_at | DateTimeField | |
| updated_at | DateTimeField | |

### 3. ServiceType

| Attribute | Type | Notes |
|---|---|---|
| service_id | PK, AutoField | |
| name | CharField, unique | e.g., Wash Only, Wash and Fold, Dry Only |
| description | TextField | Optional |
| price_per_kg | DecimalField | Used for automatic price computation |
| minimum_weight | DecimalField | Optional minimum chargeable kilos |
| is_active | BooleanField | Hide retired services without losing history |
| created_at | DateTimeField | |
| updated_at | DateTimeField | |

### 4. Order

| Attribute | Type | Notes |
|---|---|---|
| order_id | PK, AutoField | |
| order_number | CharField, unique | Printed on the receipt (e.g., `LT-20261206-0001`) |
| customer | FK → Customer | |
| created_by | FK → User | Staff who received the order |
| total_weight | DecimalField | Kilograms, sum of items |
| total_amount | DecimalField | Computed automatically from items |
| status | CharField (choices) | Received, Washing, Drying, Folding, Ready for Pickup, Claimed |
| payment_status | CharField (choices) | Unpaid, Partial, Paid |
| date_received | DateTimeField | |
| due_date | DateTimeField | Promised ready date; used to flag overdue orders |
| date_claimed | DateTimeField | Null until claimed |
| claimed_by_name | CharField | Optional, who picked up the laundry |
| remarks | TextField | Optional |
| created_at | DateTimeField | |
| updated_at | DateTimeField | |

### 5. OrderItem

One line per service applied to an order, so a single order can mix services.

| Attribute | Type | Notes |
|---|---|---|
| order_item_id | PK, AutoField | |
| order | FK → Order | |
| service | FK → ServiceType | |
| description | CharField | Items summary (e.g., "shirts, bedsheets") |
| quantity | PositiveIntegerField | Optional piece count |
| weight | DecimalField | Kilograms |
| unit_price | DecimalField | Price per kg copied from the service at order time, so later price changes do not alter past orders |
| subtotal | DecimalField | `weight × unit_price` |

### 6. OrderStatusHistory

Provides the traceable history of each order.

| Attribute | Type | Notes |
|---|---|---|
| history_id | PK, AutoField | |
| order | FK → Order | |
| old_status | CharField | Null for the first entry |
| new_status | CharField | |
| changed_by | FK → User | |
| changed_at | DateTimeField | |
| remarks | CharField | Optional |

### 7. Payment

| Attribute | Type | Notes |
|---|---|---|
| payment_id | PK, AutoField | |
| order | FK → Order | An order can have more than one payment (partial payments) |
| amount_paid | DecimalField | |
| payment_method | CharField (choices) | e.g., Cash, GCash, Other |
| reference_number | CharField | Optional, for e-wallet payments |
| received_by | FK → User | |
| payment_date | DateTimeField | |
| remarks | CharField | Optional |

## Relationships

- A **Customer** has many **Orders**; each Order belongs to one Customer.
- A **Customer** can be linked to one **User** account, and a User to one Customer.
- A **User** creates many **Orders**, records many **Payments**, and makes many **OrderStatusHistory** entries.
- An **Order** has many **OrderItems**, many **OrderStatusHistory** entries, and many **Payments**.
- Each **OrderItem** refers to one **ServiceType**; a ServiceType is used by many OrderItems.

## Reports (derived from the data above, no extra tables)

- **Daily sales summary:** sum of `Payment.amount_paid` grouped by `payment_date` (day).
- **Monthly sales summary:** the same, grouped by month; also orders per service type to show popular services.
- **Unpaid orders:** Orders where `payment_status` is Unpaid or Partial.
- **Unclaimed orders:** Orders where `status` is Ready for Pickup and `date_claimed` is null.
- **Overdue orders:** Orders past `due_date` that are not yet Claimed.
