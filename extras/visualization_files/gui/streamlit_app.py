"""Bookstore manager: a CRUD front end for BookstoreDB (Group 5).

Run from this folder:
    pip install -r requirements.txt
    streamlit run streamlit_app.py
"""
import streamlit as st

from db import DbError, query, server_label

st.set_page_config(layout="wide")

page = st.navigation(
    [
        st.Page(
            "app_pages/orders.py",
            title="Orders",
            icon=":material/receipt_long:",
            help="Place in-store or online orders, look up recent orders, and cancel an order with a refund.",
        ),
        st.Page(
            "app_pages/books.py",
            title="Books",
            icon=":material/menu_book:",
            help="Browse the catalog with stock levels; add, edit or delete titles.",
        ),
        st.Page(
            "app_pages/customers.py",
            title="Customers",
            icon=":material/group:",
            help="Browse, add, edit or delete customers. Phone numbers are stored encrypted.",
        ),
        st.Page(
            "app_pages/stock.py",
            title="Stock",
            icon=":material/inventory_2:",
            help="Low-stock titles, receiving supplier deliveries, and buying used books from customers.",
        ),
    ],
    position="top",
)

st.title(page.title, icon=page.icon)

try:
    query("SELECT 1 AS ok")
except DbError as e:
    st.error(str(e), title="Database not reachable")
    st.caption("Set BOOKSTORE_SQL_SERVER (and BOOKSTORE_SQL_USER / BOOKSTORE_SQL_PASSWORD for a SQL login), "
               "then reload. The P5 SQL scripts must have been run first.")
    st.stop()

st.caption(f"Connected to {server_label()}")
page.run()
