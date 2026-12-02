import json

import pandas as pd
import streamlit as st

from db import DbError, call, query
from ui import actions, flash, show_flash

PLACE_ORDER = """
SET NOCOUNT ON;
DECLARE @OrderID int, @FinalAmount decimal(10,2);
EXEC dbo.usp_PlaceOrder @CustomerID = ?, @PointOfSaleID = ?, @OrderLines = ?, @PaymentMethod = ?,
                        @OrderID = @OrderID OUTPUT, @FinalAmount = @FinalAmount OUTPUT;
SELECT @OrderID AS OrderID, @FinalAmount AS FinalAmount;
"""

CANCEL_ORDER = """
SET NOCOUNT ON;
DECLARE @Refund decimal(10,2), @Units int;
EXEC dbo.usp_CancelOrder @OrderID = ?, @RefundAmount = @Refund OUTPUT, @UnitsRestocked = @Units OUTPUT;
SELECT @Refund AS RefundAmount, @Units AS UnitsRestocked;
"""

PAYMENT_METHODS = {"In-store": ["Card", "Cash", "Gift Card"], "Online": ["Card", "PayPal", "Gift Card"]}


@st.dialog("Order details", width="large")
def order_dialog(order_id: int):
    header = query("""
        SELECT o.OrderID, o.OrderDate, o.OrderStatus, CONCAT(c.FirstName, ' ', c.LastName) AS Customer,
               ISNULL(p.Location, 'Online') AS Channel, o.OrderTotalAmount, o.DiscountAmount, o.TaxAmount, o.FinalAmount
        FROM dbo.[Order] o
        JOIN dbo.Customer c ON c.CustomerID = o.CustomerID
        LEFT JOIN dbo.PointOfSale p ON p.PointOfSaleID = o.PointOfSaleID
        WHERE o.OrderID = ?""", [order_id]).iloc[0]
    lines = query("""
        SELECT b.Title, ol.Qty, ol.UnitPrice, ol.LineTotal
        FROM dbo.OrderLine ol JOIN dbo.Book b ON b.BookID = ol.BookID
        WHERE ol.OrderID = ? ORDER BY ol.OrderLineID""", [order_id])
    payments = query("SELECT PaymentMethod, PaymentStatus, AmountPaid, PaymentDate FROM dbo.Payment WHERE OrderID = ?",
                     [order_id])
    audit = query("""SELECT ActionType, OldOrderStatus, NewOrderStatus, ChangedBy, ChangedAt
                     FROM dbo.OrderAudit WHERE OrderID = ? ORDER BY OrderAuditID""", [order_id])

    st.table({
        "Order": f"#{order_id} · {header.OrderStatus}",
        "Date": f"{pd.Timestamp(header.OrderDate):%b %d, %Y %H:%M}",
        "Customer": header.Customer,
        "Channel": header.Channel,
        "Subtotal": f"${header.OrderTotalAmount:,.2f}",
        "Member discount": f"-${header.DiscountAmount:,.2f}",
        "Sales tax": f"${header.TaxAmount:,.2f}",
        "Total": f"**${header.FinalAmount:,.2f}**",
    }, border="horizontal", width="content", alt=f"Summary of order {order_id}: status, customer, channel and amounts")
    st.dataframe(lines, hide_index=True, alt=f"Books in order {order_id}",
                 column_config={"UnitPrice": st.column_config.NumberColumn("Unit price", format="$%.2f"),
                                "LineTotal": st.column_config.NumberColumn("Line total", format="$%.2f")})
    st.dataframe(payments, hide_index=True, alt=f"Payment for order {order_id}",
                 column_config={"AmountPaid": st.column_config.NumberColumn("Amount", format="$%.2f")})
    if len(audit):
        st.caption("Audit trail (written by trigger trg_Order_Audit)")
        st.dataframe(audit, hide_index=True, alt=f"Audit history of order {order_id}")

    if header.OrderStatus != "Cancelled":
        st.warning("Cancelling returns every book to stock and refunds the payment.", icon=":material/info:")
        if st.button("Cancel order and refund", type="primary", icon=":material/undo:", key=f"cancel_order_{order_id}"):
            try:
                result = call(CANCEL_ORDER, [order_id])
                flash(f"Order #{order_id} cancelled: refunded ${result['RefundAmount']:,.2f}, "
                      f"{int(result['UnitsRestocked'])} copies back in stock.")
                st.rerun()
            except DbError as e:
                st.error(str(e), title="Order not cancelled")


show_flash()

# ---------------------------------------------------------------- new order
customers = query("""SELECT CustomerID, CONCAT(LastName, ', ', FirstName, ' (#', CustomerID, ')') AS Label
                     FROM dbo.Customer ORDER BY LastName, FirstName""")
books = query("""SELECT b.BookID, b.ListPrice, ISNULL(i.InventoryQty, 0) AS InStock,
                        CONCAT(b.Title, ' (#', b.BookID, ') - ', ISNULL(i.InventoryQty, 0), ' in stock') AS Label
                 FROM dbo.Book b LEFT JOIN dbo.Inventory i ON i.BookID = b.BookID ORDER BY b.Title""")
terminals = query("""SELECT PointOfSaleID, CONCAT(TerminalNumber, ' - ', Location) AS Label
                     FROM dbo.PointOfSale WHERE TerminalStatus = 'Active' ORDER BY TerminalNumber""")

st.session_state.setdefault("order_form_version", 0)
v = st.session_state.order_form_version

with st.container(border=True):
    st.subheader("New order")
    channel = st.segmented_control("Channel", ["In-store", "Online"], default="In-store", key=f"order_channel_{v}",
                                   required=True)
    with st.form(f"new_order_{v}", border=False):
        c1, c2, c3 = st.columns(3)
        customer = c1.selectbox("Customer", customers.Label, index=None, placeholder="Choose a customer",
                                key=f"order_customer_{v}")
        terminal = (c2.selectbox("Terminal", terminals.Label, key=f"order_terminal_{v}")
                    if channel == "In-store" else None)
        method = c3.selectbox("Payment method", PAYMENT_METHODS[channel], key=f"order_payment_{v}")
        lines = st.data_editor(
            pd.DataFrame({"Book": pd.Series([None], dtype="object"), "Qty": pd.Series([1], dtype="int64")}),
            num_rows="dynamic",
            hide_index=True,
            key=f"order_lines_{v}",
            alt="Order lines: choose a book and quantity for each line",
            column_config={
                "Book": st.column_config.SelectboxColumn("Book", options=books.Label.tolist(), required=True,
                                                         width="large"),
                "Qty": st.column_config.NumberColumn("Qty", min_value=1, max_value=50, step=1, required=True,
                                                     default=1),
            },
        )
        st.caption("Prices come from the catalog; the member discount and 8.5% sales tax are applied by usp_PlaceOrder.")
        submitted = st.form_submit_button("Place order", type="primary", icon=":material/shopping_cart_checkout:")

if submitted:
    chosen = lines.dropna(subset=["Book"])
    if customer is None:
        st.error("Choose a customer.", title="Order not placed")
    elif chosen.empty:
        st.error("Add at least one book.", title="Order not placed")
    else:
        book_id = dict(zip(books.Label, books.BookID))
        payload = json.dumps([{"BookID": int(book_id[b]), "Qty": int(q)} for b, q in zip(chosen.Book, chosen.Qty)])
        customer_id = int(customers.loc[customers.Label == customer, "CustomerID"].iloc[0])
        pos_id = (int(terminals.loc[terminals.Label == terminal, "PointOfSaleID"].iloc[0])
                  if terminal is not None else None)
        try:
            result = call(PLACE_ORDER, [customer_id, pos_id, payload, method])
            st.session_state.order_form_version += 1
            flash(f"Order #{int(result['OrderID'])} placed for {customer}: ${result['FinalAmount']:,.2f}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Order not placed")

# ---------------------------------------------------------------- recent orders
st.subheader("Recent orders")
status = st.segmented_control("Status", ["All", "Processing", "Completed", "Cancelled"], default="All",
                              key="order_status_filter", required=True)
orders = query("""
    SELECT TOP (200) o.OrderID, o.OrderDate, CONCAT(c.FirstName, ' ', c.LastName) AS Customer,
           CASE WHEN o.PointOfSaleID IS NULL THEN 'Online' ELSE 'In-store' END AS Channel,
           o.OrderStatus, (SELECT SUM(Qty) FROM dbo.OrderLine ol WHERE ol.OrderID = o.OrderID) AS Books,
           o.FinalAmount
    FROM dbo.[Order] o JOIN dbo.Customer c ON c.CustomerID = o.CustomerID
    WHERE (? = 'All' OR o.OrderStatus = ?)
    ORDER BY o.OrderID DESC""", [status, status])
orders["Details"] = actions(len(orders), [":material/visibility: Open"])

st.dataframe(
    orders,
    hide_index=True,
    alt="Most recent orders with customer, channel, status and total",
    column_config={
        "OrderID": st.column_config.NumberColumn("Order", width="small"),
        "OrderDate": st.column_config.DatetimeColumn("Date", format="MMM DD, YYYY HH:mm"),
        "OrderStatus": st.column_config.TextColumn("Status"),
        "FinalAmount": st.column_config.NumberColumn("Total", format="$%.2f"),
        "Details": st.column_config.ButtonColumn("Details", key="order_action", pinned=True),
    },
)

click = st.session_state.get("order_action")
if click is not None:
    order_dialog(int(orders.iloc[click["row"]].OrderID))
