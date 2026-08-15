import pandas as pd
import mysql.connector
from dotenv import load_dotenv
import os

load_dotenv()

connection = mysql.connector.connect(
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT", 3306)),
    database=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD")
)

cursor = connection.cursor()

print("Connected to MySQL successfully")


# 1. Branches
branches = pd.read_csv("branches.csv")

for index, row in branches.iterrows():

    query = """
        INSERT INTO branches
        (
            branch_id,
            branch_name,
            branch_admin_name
        )
        VALUES (%s, %s, %s)
    """

    cursor.execute(
        query,
        (
            row["branch_id"],
            row["branch_name"],
            row["branch_admin_name"]
        )
    )

print("Branches data inserted")


# 2. Users
users = pd.read_csv("users.csv")

for index, row in users.iterrows():

    if pd.isna(row["branch_id"]):
        branch_id = None
    else:
        branch_id = int(row["branch_id"])

    query = """
        INSERT INTO users
        (
            user_id,
            username,
            password,
            branch_id,
            role,
            email
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """

    cursor.execute(
        query,
        (
            row["user_id"],
            row["username"],
            row["password"],
            branch_id,
            row["role"],
            row["email"]
        )
    )

print("Users data inserted")


# 3. Customer Sales
sales = pd.read_csv("customer_sales.csv")

for index, row in sales.iterrows():

    query = """
        INSERT INTO customer_sales
        (
            sale_id,
            branch_id,
            date,
            name,
            mobile_number,
            product_name,
            gross_sales,
            received_amount,
            status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s)
    """

    cursor.execute(
        query,
        (
            row["sale_id"],
            row["branch_id"],
            row["date"],
            row["name"],
            str(row["mobile_number"]),
            row["product_name"],
            row["gross_sales"],
            row["status"]
        )
    )

print("Customer sales data inserted")


# 4. Payment Splits
payments = pd.read_csv("payment_splits.csv")

for index, row in payments.iterrows():

    query = """
        INSERT INTO payment_splits
        (
            payment_id,
            sale_id,
            payment_date,
            amount_paid,
            payment_method
        )
        VALUES (%s, %s, %s, %s, %s)
    """

    cursor.execute(
        query,
        (
            row["payment_id"],
            row["sale_id"],
            row["payment_date"],
            row["amount_paid"],
            row["payment_method"]
        )
    )

print("Payment split data inserted")


connection.commit()

print("All demo data inserted successfully")

cursor.close()
connection.close()

print("MySQL connection closed")
