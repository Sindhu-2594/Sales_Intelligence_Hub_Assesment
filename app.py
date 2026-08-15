import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date

from db import get_connection
from auth import login_user


# ---------------------------------------------------------
# PAGE SETTINGS
# ---------------------------------------------------------
st.set_page_config(
    page_title="Sales Intelligence Hub",
    page_icon="📊",
    layout="wide"
)


# ---------------------------------------------------------
# LOGIN SESSION
# ---------------------------------------------------------
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "user" not in st.session_state:
    st.session_state.user = None


# ---------------------------------------------------------
# LOGIN PAGE
# ---------------------------------------------------------
def show_login():

    st.title("📊 Sales Intelligence Hub")
    st.subheader("Login")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login", type="primary"):

        if username == "" or password == "":
            st.error("Please enter username and password.")
            return

        user = login_user(username, password)

        if user:
            st.session_state.logged_in = True
            st.session_state.user = user
            st.rerun()
        else:
            st.error("Invalid username or password")


# ---------------------------------------------------------
# GET CURRENT USER'S SALES
# ---------------------------------------------------------
def get_sales(user):

    connection = get_connection()

    query = """
        SELECT
            cs.sale_id,
            cs.branch_id,
            b.branch_name,
            cs.date,
            cs.name,
            cs.mobile_number,
            cs.product_name,
            cs.gross_sales,
            cs.received_amount,
            cs.pending_amount,
            cs.status
        FROM customer_sales cs
        JOIN branches b
            ON cs.branch_id = b.branch_id
    """

    if user["role"] == "Admin":
        query += " WHERE cs.branch_id = %s"

    query += " ORDER BY cs.sale_id DESC"

    try:
        if user["role"] == "Admin":
            df = pd.read_sql(query, connection, params=(user["branch_id"],))
        else:
            df = pd.read_sql(query, connection)

        return df

    finally:
        connection.close()


# ---------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------
def dashboard(user):

    st.title("📊 Dashboard")

    connection = get_connection()

    query = """
        SELECT
            COUNT(*) AS total_transactions,
            COALESCE(SUM(gross_sales), 0) AS total_sales,
            COALESCE(SUM(received_amount), 0) AS total_received,
            COALESCE(SUM(pending_amount), 0) AS total_pending
        FROM customer_sales
    """

    if user["role"] == "Admin":
        query += " WHERE branch_id = %s"

    try:
        if user["role"] == "Admin":
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, (user["branch_id"],))
        else:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query)

        result = cursor.fetchone()

    finally:
        cursor.close()
        connection.close()

    total_sales = float(result["total_sales"] or 0)
    total_received = float(result["total_received"] or 0)
    total_pending = float(result["total_pending"] or 0)

    if total_sales > 0:
        pending_percentage = total_pending / total_sales * 100
    else:
        pending_percentage = 0

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Sales", f"₹{total_sales:,.2f}")
    col2.metric("Received", f"₹{total_received:,.2f}")
    col3.metric("Pending", f"₹{total_pending:,.2f}")
    col4.metric("Pending %", f"{pending_percentage:.2f}%")

    st.divider()

    sales = get_sales(user)

    st.subheader("Recent Sales")

    if sales.empty:
        st.info("No sales found.")
    else:
        st.dataframe(
            sales.head(10),
            use_container_width=True
        )


# ---------------------------------------------------------
# ADD SALE
# ---------------------------------------------------------
def add_sale(user):

    st.title("➕ Add New Sale")

    # Super Admin can select any branch.
    # Admin is restricted to the assigned branch.
    if user["role"] == "Super Admin":

        connection = get_connection()

        branches = pd.read_sql(
            """
            SELECT branch_id, branch_name
            FROM branches
            ORDER BY branch_name
            """,
            connection
        )

        connection.close()

        branch_names = branches["branch_name"].tolist()

        selected_branch = st.selectbox(
            "Branch",
            branch_names
        )

        branch_id = int(
            branches[
                branches["branch_name"] == selected_branch
            ]["branch_id"].iloc[0]
        )

    else:

        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT branch_name
            FROM branches
            WHERE branch_id = %s
            """,
            (user["branch_id"],)
        )

        branch = cursor.fetchone()

        cursor.close()
        connection.close()

        st.text_input(
            "Branch",
            value=branch["branch_name"],
            disabled=True
        )

        branch_id = user["branch_id"]

    sale_date = st.date_input(
        "Sale Date",
        value=date.today()
    )

    customer_name = st.text_input("Customer Name")

    mobile_number = st.text_input("Mobile Number")

    product_name = st.selectbox(
        "Product",
        ["DS", "DA", "BA", "FSD"]
    )

    gross_sales = st.number_input(
        "Gross Sales",
        min_value=1.0,
        step=100.0
    )

    status = st.selectbox(
        "Status",
        ["Open", "Close"]
    )

    if st.button("Save Sale", type="primary"):

        if customer_name == "":
            st.error("Please enter customer name.")
            return

        if mobile_number == "":
            st.error("Please enter mobile number.")
            return

        connection = get_connection()
        cursor = connection.cursor()

        try:

            # received_amount starts at 0 for a new sale.
            # Later payment inserts are handled by the MySQL trigger.
            query = """
                INSERT INTO customer_sales
                (
                    branch_id,
                    date,
                    name,
                    mobile_number,
                    product_name,
                    gross_sales,
                    received_amount,
                    status
                )
                VALUES
                (%s, %s, %s, %s, %s, %s, 0, %s)
            """

            values = (
                branch_id,
                sale_date,
                customer_name,
                mobile_number,
                product_name,
                gross_sales,
                status
            )

            cursor.execute(query, values)
            connection.commit()

            sale_id = cursor.lastrowid

            st.success(
                f"Sale added successfully. Sale ID: {sale_id}"
            )

            st.info(
                "Received amount starts at ₹0. "
                "Pending amount is calculated from the database."
            )

        except Exception as e:

            connection.rollback()
            st.error(f"Sale could not be added: {e}")

        finally:

            cursor.close()
            connection.close()


# ---------------------------------------------------------
# ADD PAYMENT
# ---------------------------------------------------------
def add_payment(user):

    st.title("💳 Add Payment")

    sales = get_sales(user)

    if sales.empty:
        st.info("No sales found.")
        return

    # Only show sales that still have pending amount.
    # The database calculates pending_amount.
    sales["pending_amount"] = sales["pending_amount"].fillna(0)

    sales_with_pending = sales[
        sales["pending_amount"] > 0
    ].copy()

    if sales_with_pending.empty:
        st.info("No sales have pending payments.")
        return

    sale_options = {}

    for _, row in sales_with_pending.iterrows():

        label = (
            f"Sale #{int(row['sale_id'])} | "
            f"{row['name']} | "
            f"Pending ₹{float(row['pending_amount']):,.2f}"
        )

        sale_options[label] = int(row["sale_id"])

    selected_sale = st.selectbox(
        "Select Sale",
        list(sale_options.keys())
    )

    sale_id = sale_options[selected_sale]

    selected = sales_with_pending[
        sales_with_pending["sale_id"] == sale_id
    ].iloc[0]

    pending_amount = float(
        selected["pending_amount"]
    )

    st.info(
        f"Selected Sale ID: {sale_id}"
    )

    st.info(
        f"Current Pending Amount: ₹{pending_amount:,.2f}"
    )

    payment_date = st.date_input(
        "Payment Date",
        value=date.today()
    )

    amount_paid = st.number_input(
        "Amount Paid",
        min_value=0.01,
        max_value=pending_amount,
        step=100.0
    )

    payment_method = st.selectbox(
        "Payment Method",
        ["Cash", "UPI", "Card"]
    )

    if st.button(
        "Record Payment",
        type="primary"
    ):

        connection = get_connection()
        cursor = connection.cursor()

        try:

            query = """
                INSERT INTO payment_splits
                (
                    sale_id,
                    payment_date,
                    amount_paid,
                    payment_method
                )
                VALUES
                (%s, %s, %s, %s)
            """

            values = (
                sale_id,
                payment_date,
                amount_paid,
                payment_method
            )

            cursor.execute(query, values)
            connection.commit()

            st.success("Payment added successfully.")

            st.info(
                "MySQL trigger has updated received_amount. "
                "pending_amount is recalculated by the database."
            )

        except Exception as e:

            connection.rollback()
            st.error(f"Payment could not be added: {e}")

        finally:

            cursor.close()
            connection.close()


# ---------------------------------------------------------
# SALES REPORT
# ---------------------------------------------------------
def sales_report(user):

    st.title("📋 Customer Sales")

    # Get sales from MySQL
    sales = get_sales(user)

    if sales.empty:
        st.info("No sales found.")
        return

    # -----------------------------------------
    # FILTER SECTION
    # -----------------------------------------

    st.subheader("🔎 Filter Customer Sales")

    # Convert date column into date format
    sales["date"] = pd.to_datetime(sales["date"])

    # First row of filters
    col1, col2, col3 = st.columns(3)

    # From Date
    with col1:

        from_date = st.date_input(
            "From Date",
            value=sales["date"].min().date()
        )

    # To Date
    with col2:

        to_date = st.date_input(
            "To Date",
            value=sales["date"].max().date()
        )

    # Status
    with col3:

        status_list = ["All"] + sorted(
            sales["status"].dropna().unique().tolist()
        )

        selected_status = st.selectbox(
            "Status",
            status_list
        )

    # Second row of filters
    col4, col5, col6 = st.columns(3)

    # Product
    with col4:

        product_list = ["All"] + sorted(
            sales["product_name"].dropna().unique().tolist()
        )

        selected_product = st.selectbox(
            "Product",
            product_list
        )

    # Branch
    with col5:

        if user["role"] == "Super Admin":

            branch_list = ["All"] + sorted(
                sales["branch_name"].dropna().unique().tolist()
            )

            selected_branch = st.selectbox(
                "Branch",
                branch_list
            )

        else:

            # Admin can only see their own branch
            selected_branch = "All"

            st.text_input(
                "Branch",
                value=sales["branch_name"].iloc[0],
                disabled=True
            )

    # Customer Name
    with col6:

        customer_search = st.text_input(
            "Customer Name",
            placeholder="Type customer name"
        )

    # Pending checkbox
    pending_only = st.checkbox(
        "Show Pending Sales Only"
    )

    # -----------------------------------------
    # APPLY FILTERS
    # -----------------------------------------

    filtered_sales = sales.copy()

    # Date filter
    filtered_sales = filtered_sales[
        (filtered_sales["date"].dt.date >= from_date)
        &
        (filtered_sales["date"].dt.date <= to_date)
    ]

    # Status filter
    if selected_status != "All":

        filtered_sales = filtered_sales[
            filtered_sales["status"] == selected_status
        ]

    # Product filter
    if selected_product != "All":

        filtered_sales = filtered_sales[
            filtered_sales["product_name"] == selected_product
        ]

    # Branch filter
    if (
        user["role"] == "Super Admin"
        and selected_branch != "All"
    ):

        filtered_sales = filtered_sales[
            filtered_sales["branch_name"] == selected_branch
        ]

    # Customer search
    if customer_search != "":

        filtered_sales = filtered_sales[
            filtered_sales["name"].str.contains(
                customer_search,
                case=False,
                na=False
            )
        ]

    # Pending only
    if pending_only:

        filtered_sales = filtered_sales[
            filtered_sales["pending_amount"] > 0
        ]

    # -----------------------------------------
    # FILTERED RESULT COUNT
    # -----------------------------------------

    st.write(
        f"Showing {len(filtered_sales)} "
        f"of {len(sales)} sales"
    )

    # -----------------------------------------
    # FILTERED KPI
    # -----------------------------------------

    total_sales = filtered_sales["gross_sales"].sum()
    total_received = filtered_sales["received_amount"].sum()
    total_pending = filtered_sales["pending_amount"].sum()

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Filtered Sales",
        f"₹{total_sales:,.2f}"
    )

    col2.metric(
        "Filtered Received",
        f"₹{total_received:,.2f}"
    )

    col3.metric(
        "Filtered Pending",
        f"₹{total_pending:,.2f}"
    )

    # -----------------------------------------
    # CUSTOMER SALES TABLE
    # -----------------------------------------

    st.subheader("Customer Sales Table")

    if filtered_sales.empty:

        st.warning(
            "No sales match the selected filters."
        )

    else:

        st.dataframe(
            filtered_sales,
            use_container_width=True,
            hide_index=True
        )

    # -----------------------------------------
    # PENDING PAYMENTS
    # -----------------------------------------

    st.subheader("Pending Payments")

    pending_sales = filtered_sales[
        filtered_sales["pending_amount"] > 0
    ]

    if pending_sales.empty:

        st.success(
            "No pending payments for the selected filters."
        )

    else:

        st.dataframe(
            pending_sales,
            use_container_width=True,
            hide_index=True
        )

# ---------------------------------------------------------
# BRANCH ANALYSIS
# ---------------------------------------------------------
def branch_analysis(user):

    st.title("🏢 Branch Analysis")

    connection = get_connection()

    if user["role"] == "Super Admin":

        query = """
            SELECT
                b.branch_name,
                COUNT(cs.sale_id) AS total_transactions,
                COALESCE(SUM(cs.gross_sales), 0) AS total_sales,
                COALESCE(SUM(cs.received_amount), 0) AS total_received,
                COALESCE(SUM(cs.pending_amount), 0) AS total_pending
            FROM branches b
            LEFT JOIN customer_sales cs
                ON b.branch_id = cs.branch_id
            GROUP BY b.branch_id, b.branch_name
            ORDER BY total_sales DESC
        """

        df = pd.read_sql(query, connection)

    else:

        query = """
            SELECT
                b.branch_name,
                COUNT(cs.sale_id) AS total_transactions,
                COALESCE(SUM(cs.gross_sales), 0) AS total_sales,
                COALESCE(SUM(cs.received_amount), 0) AS total_received,
                COALESCE(SUM(cs.pending_amount), 0) AS total_pending
            FROM branches b
            LEFT JOIN customer_sales cs
                ON b.branch_id = cs.branch_id
            WHERE b.branch_id = %s
            GROUP BY b.branch_id, b.branch_name
        """

        df = pd.read_sql(
            query,
            connection,
            params=(user["branch_id"],)
        )

    connection.close()

    st.dataframe(
        df,
        use_container_width=True
    )

    if not df.empty:

        fig = px.bar(
            df,
            x="branch_name",
            y="total_sales",
            title="Branch-wise Sales"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )


# ---------------------------------------------------------
# PAYMENT ANALYSIS
# ---------------------------------------------------------
def payment_analysis(user):

    st.title("💰 Payment Analysis")

    connection = get_connection()

    if user["role"] == "Super Admin":

        query = """
            SELECT
                payment_method,
                COUNT(*) AS transaction_count,
                SUM(amount_paid) AS total_collection
            FROM payment_splits
            GROUP BY payment_method
            ORDER BY total_collection DESC
        """

        df = pd.read_sql(query, connection)

    else:

        query = """
            SELECT
                ps.payment_method,
                COUNT(*) AS transaction_count,
                SUM(ps.amount_paid) AS total_collection
            FROM payment_splits ps
            JOIN customer_sales cs
                ON ps.sale_id = cs.sale_id
            WHERE cs.branch_id = %s
            GROUP BY ps.payment_method
            ORDER BY total_collection DESC
        """

        df = pd.read_sql(
            query,
            connection,
            params=(user["branch_id"],)
        )

    connection.close()

    st.dataframe(
        df,
        use_container_width=True
    )

    if not df.empty:

        fig = px.pie(
            df,
            names="payment_method",
            values="total_collection",
            title="Payment Collection by Method"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )


# ---------------------------------------------------------
# SALES TREND
# ---------------------------------------------------------
def sales_trend(user):

    st.title("📈 Sales Trend")

    connection = get_connection()

    if user["role"] == "Super Admin":

        query = """
            SELECT
                DATE_FORMAT(date, '%Y-%m') AS sales_month,
                SUM(gross_sales) AS total_sales,
                SUM(received_amount) AS total_received,
                SUM(pending_amount) AS total_pending
            FROM customer_sales
            GROUP BY DATE_FORMAT(date, '%Y-%m')
            ORDER BY sales_month
        """

        df = pd.read_sql(query, connection)

    else:

        query = """
            SELECT
                DATE_FORMAT(date, '%Y-%m') AS sales_month,
                SUM(gross_sales) AS total_sales,
                SUM(received_amount) AS total_received,
                SUM(pending_amount) AS total_pending
            FROM customer_sales
            WHERE branch_id = %s
            GROUP BY DATE_FORMAT(date, '%Y-%m')
            ORDER BY sales_month
        """

        df = pd.read_sql(
            query,
            connection,
            params=(user["branch_id"],)
        )

    connection.close()

    st.dataframe(
        df,
        use_container_width=True
    )

    if not df.empty:

        fig = px.line(
            df,
            x="sales_month",
            y=[
                "total_sales",
                "total_received",
                "total_pending"
            ],
            markers=True,
            title="Monthly Sales and Collection Trend"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )


# ---------------------------------------------------------
# BUSINESS INSIGHTS
# ---------------------------------------------------------
def business_insights(user):

    st.title("💡 Business Insights")

    connection = get_connection()

    if user["role"] == "Super Admin":

        query = """
            SELECT
                COALESCE(SUM(gross_sales), 0) AS total_sales,
                COALESCE(SUM(received_amount), 0) AS total_received,
                COALESCE(SUM(pending_amount), 0) AS total_pending
            FROM customer_sales
        """

        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)

    else:

        query = """
            SELECT
                COALESCE(SUM(gross_sales), 0) AS total_sales,
                COALESCE(SUM(received_amount), 0) AS total_received,
                COALESCE(SUM(pending_amount), 0) AS total_pending
            FROM customer_sales
            WHERE branch_id = %s
        """

        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (user["branch_id"],))

    result = cursor.fetchone()

    cursor.close()
    connection.close()

    total_sales = float(result["total_sales"] or 0)
    total_received = float(result["total_received"] or 0)
    total_pending = float(result["total_pending"] or 0)

    if total_sales > 0:
        pending_percentage = total_pending / total_sales * 100
    else:
        pending_percentage = 0

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Revenue", f"₹{total_sales:,.2f}")
    col2.metric("Received", f"₹{total_received:,.2f}")
    col3.metric("Pending", f"₹{total_pending:,.2f}")
    col4.metric("Pending %", f"{pending_percentage:.2f}%")

    st.subheader("Business Interpretation")

    if pending_percentage > 30:
        st.warning(
            "Pending collection is high. "
            "The business should prioritize payment follow-up."
        )
    elif pending_percentage > 15:
        st.info(
            "There is a moderate amount of pending collection. "
            "Regular follow-up is recommended."
        )
    else:
        st.success(
            "Pending collection is relatively low."
        )

    if user["role"] == "Super Admin":

        connection = get_connection()

        branch_df = pd.read_sql(
            """
            SELECT
                b.branch_name,
                COALESCE(SUM(cs.gross_sales), 0) AS total_sales
            FROM branches b
            LEFT JOIN customer_sales cs
                ON b.branch_id = cs.branch_id
            GROUP BY b.branch_id, b.branch_name
            ORDER BY total_sales DESC
            """,
            connection
        )

        connection.close()

        if not branch_df.empty:

            top_branch = branch_df.iloc[0]

            st.success(
                f"Top performing branch: "
                f"{top_branch['branch_name']} "
                f"with sales of "
                f"₹{float(top_branch['total_sales']):,.2f}"
            )

            fig = px.bar(
                branch_df,
                x="branch_name",
                y="total_sales",
                title="Branch Performance"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )


# ---------------------------------------------------------
# SQL QUERIES
# ---------------------------------------------------------
def sql_queries(user):

    st.title("🔎 SQL Queries")

    query_names = [
        "1. All Sales",
        "2. All Branches",
        "3. All Payments",
        "4. Open Sales",
        "5. Total Gross Sales",
        "6. Total Received",
        "7. Total Pending",
        "8. Sales Count by Branch",
        "9. Average Gross Sales",
        "10. Sales with Branch Name",
        "11. Branch-wise Gross Sales",
        "12. Sales with Payment Method",
        "13. Pending Greater Than 5000",
        "14. Top 3 Gross Sales",
        "15. Payment Method Collection"
    ]

    selected = st.selectbox(
        "Choose a query",
        query_names
    )

    # Super Admin queries
    queries = {

        "1. All Sales": """
            SELECT *
            FROM customer_sales
        """,

        "2. All Branches": """
            SELECT *
            FROM branches
        """,

        "3. All Payments": """
            SELECT *
            FROM payment_splits
        """,

        "4. Open Sales": """
            SELECT *
            FROM customer_sales
            WHERE status = 'Open'
        """,

        "5. Total Gross Sales": """
            SELECT
                SUM(gross_sales) AS total_gross_sales
            FROM customer_sales
        """,

        "6. Total Received": """
            SELECT
                SUM(received_amount) AS total_received
            FROM customer_sales
        """,

        "7. Total Pending": """
            SELECT
                SUM(pending_amount) AS total_pending
            FROM customer_sales
        """,

        "8. Sales Count by Branch": """
            SELECT
                b.branch_name,
                COUNT(cs.sale_id) AS sales_count
            FROM customer_sales cs
            JOIN branches b
                ON cs.branch_id = b.branch_id
            GROUP BY b.branch_id, b.branch_name
        """,

        "9. Average Gross Sales": """
            SELECT
                AVG(gross_sales) AS average_gross_sales
            FROM customer_sales
        """,

        "10. Sales with Branch Name": """
            SELECT
                cs.sale_id,
                cs.name,
                cs.gross_sales,
                b.branch_name
            FROM customer_sales cs
            JOIN branches b
                ON cs.branch_id = b.branch_id
        """,

        "11. Branch-wise Gross Sales": """
            SELECT
                b.branch_name,
                SUM(cs.gross_sales) AS total_gross_sales
            FROM customer_sales cs
            JOIN branches b
                ON cs.branch_id = b.branch_id
            GROUP BY b.branch_id, b.branch_name
        """,

        "12. Sales with Payment Method": """
            SELECT
                cs.sale_id,
                cs.name,
                ps.payment_method,
                ps.amount_paid
            FROM customer_sales cs
            JOIN payment_splits ps
                ON cs.sale_id = ps.sale_id
        """,

        "13. Pending Greater Than 5000": """
            SELECT *
            FROM customer_sales
            WHERE pending_amount > 5000
        """,

        "14. Top 3 Gross Sales": """
            SELECT *
            FROM customer_sales
            ORDER BY gross_sales DESC
            LIMIT 3
        """,

        "15. Payment Method Collection": """
            SELECT
                payment_method,
                SUM(amount_paid) AS total_collection
            FROM payment_splits
            GROUP BY payment_method
        """
    }

    query = queries[selected]

    # Apply Admin restrictions for queries that access
    # branch-specific sales/payment information.
    if user["role"] == "Admin":

        if selected in [
            "1. All Sales",
            "4. Open Sales",
            "5. Total Gross Sales",
            "6. Total Received",
            "7. Total Pending",
            "9. Average Gross Sales",
            "13. Pending Greater Than 5000",
            "14. Top 3 Gross Sales"
        ]:

            query = query.rstrip().rstrip(";")

            if "WHERE" in query.upper():
                query += " AND branch_id = %s"
            else:
                query += " WHERE branch_id = %s"

        elif selected == "3. All Payments":

            query = """
                SELECT ps.*
                FROM payment_splits ps
                JOIN customer_sales cs
                    ON ps.sale_id = cs.sale_id
                WHERE cs.branch_id = %s
            """

        elif selected == "10. Sales with Branch Name":

            query = """
                SELECT
                    cs.sale_id,
                    cs.name,
                    cs.gross_sales,
                    b.branch_name
                FROM customer_sales cs
                JOIN branches b
                    ON cs.branch_id = b.branch_id
                WHERE cs.branch_id = %s
            """

        elif selected == "11. Branch-wise Gross Sales":

            query = """
                SELECT
                    b.branch_name,
                    SUM(cs.gross_sales) AS total_gross_sales
                FROM customer_sales cs
                JOIN branches b
                    ON cs.branch_id = b.branch_id
                WHERE cs.branch_id = %s
                GROUP BY b.branch_id, b.branch_name
            """

        elif selected == "12. Sales with Payment Method":

            query = """
                SELECT
                    cs.sale_id,
                    cs.name,
                    ps.payment_method,
                    ps.amount_paid
                FROM customer_sales cs
                JOIN payment_splits ps
                    ON cs.sale_id = ps.sale_id
                WHERE cs.branch_id = %s
            """

        elif selected == "15. Payment Method Collection":

            query = """
                SELECT
                    ps.payment_method,
                    SUM(ps.amount_paid) AS total_collection
                FROM payment_splits ps
                JOIN customer_sales cs
                    ON ps.sale_id = cs.sale_id
                WHERE cs.branch_id = %s
                GROUP BY ps.payment_method
            """

    st.code(query, language="sql")

    if st.button("Run Query", type="primary"):

        connection = get_connection()

        try:

            if user["role"] == "Admin" and "%s" in query:
                df = pd.read_sql(
                    query,
                    connection,
                    params=(user["branch_id"],)
                )
            else:
                df = pd.read_sql(
                    query,
                    connection
                )

            st.dataframe(
                df,
                use_container_width=True
            )

        except Exception as e:

            st.error(f"Query failed: {e}")

        finally:

            connection.close()


# ---------------------------------------------------------
# MAIN APPLICATION
# ---------------------------------------------------------
if not st.session_state.logged_in:

    show_login()

else:

    user = st.session_state.user

    with st.sidebar:

        st.title("📊 Sales Hub")

        st.write(f"User: **{user['username']}**")
        st.write(f"Role: **{user['role']}**")

        st.divider()

        st.subheader("Navigation")

        # -----------------------------------------
        # Select application section
        # -----------------------------------------

        section = st.radio(
            "Section",
            [
                "Main",
                "Analysis",
                "Insights"
            ],
            horizontal=False,
            label_visibility="collapsed"
        )


        # -----------------------------------------
        # Main navigation
        # -----------------------------------------

        if section == "Main":

            menu = st.radio(
                "Main Menu",
                [
                    "Dashboard",
                    "Add Sale",
                    "Add Payment",
                    "Customer Sales"
                ]
            )


        # -----------------------------------------
        # Analysis navigation
        # -----------------------------------------

        elif section == "Analysis":

            menu = st.radio(
                "Analysis Menu",
                [
                    "Branch Analysis",
                    "Payment Analysis",
                    "Sales Trend",
                    "SQL Queries"
                ]
            )


        # -----------------------------------------
        # Insights navigation
        # -----------------------------------------

        else:

            menu = st.radio(
                "Insights Menu",
                [
                    "Business Insights"
                ]
            )

        st.divider()

        if st.button("Logout"):

            st.session_state.logged_in = False
            st.session_state.user = None
            st.rerun()

    if menu == "Dashboard":
        dashboard(user)

    elif menu == "Add Sale":
        add_sale(user)

    elif menu == "Add Payment":
        add_payment(user)

    elif menu == "Customer Sales":
        sales_report(user)

    elif menu == "Branch Analysis":
        branch_analysis(user)

    elif menu == "Payment Analysis":
        payment_analysis(user)

    elif menu == "Sales Trend":
        sales_trend(user)

    elif menu == "Business Insights":
        business_insights(user)

    elif menu == "SQL Queries":
        sql_queries(user)
