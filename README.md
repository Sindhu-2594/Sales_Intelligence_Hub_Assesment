# Sales Intelligence Hub - Beginner Demo

## 1. Put these files in the same folder

- app.py
- db.py
- auth.py
- load_demo_data.py
- .env
- branches.csv
- users.csv
- customer_sales.csv
- payment_splits.csv

## 2. Create the virtual environment

Windows CMD:

```text
python -m venv venv
venv\Scripts\activate
```

## 3. Install packages

```text
pip install -r requirements.txt
```

## 4. Edit .env

Example:

```text
DB_HOST=localhost
DB_PORT=3306
DB_NAME=sales_management_system
DB_USER=root
DB_PASSWORD=your_password
```

Use your real MySQL database name and password.

## 5. Load demo data

Make sure the four tables are empty before loading the CSV files.

Run:

```text
python load_demo_data.py
```

Expected counts from the supplied CSV files:

- branches: 8
- users: 9
- customer_sales: 1000
- payment_splits: 2011

Do not run the loader a second time unless the old demo data has been removed.

## 6. Start Streamlit

```text
streamlit run app.py
```

Open:

```text
http://localhost:8501
```

## 7. Demo login

Super Admin:

```text
Username: superadmin
Password: super123
```

Admin example:

```text
Username: admin_chennai
Password: admin123
```

## 8. Demo flow

1. Login as Super Admin.
2. Open Dashboard.
3. Open Add Sale.
4. Add a new sale.
5. Note the new Sale ID.
6. Open Add Payment.
7. Select that sale.
8. Add a partial payment.
9. Verify the MySQL trigger updates received_amount.
10. Verify pending_amount changes.
11. Open Sales Report.
12. Open Branch Analysis.
13. Open Payment Analysis.
14. Open Sales Trend.
15. Open Business Insights.
16. Open SQL Queries.

## 9. Important project behavior

Python does not calculate received_amount after a payment.

Python inserts a payment into payment_splits.

The existing MySQL AFTER INSERT trigger calculates total payment received and updates customer_sales.received_amount.

pending_amount is calculated by the database according to the existing schema.
