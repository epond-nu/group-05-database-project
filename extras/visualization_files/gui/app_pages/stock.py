import streamlit as st

from db import DbError, call, query
from ui import actions, flash, show_flash

RECEIVE_PO = """
SET NOCOUNT ON;
DECLARE @Lines int, @Units int;
EXEC dbo.usp_ReceivePurchaseOrder @PurchaseOrderID = ?, @LinesReceived = @Lines OUTPUT, @UnitsReceived = @Units OUTPUT;
SELECT @Lines AS LinesReceived, @Units AS UnitsReceived;
"""

TRADE_IN = """
SET NOCOUNT ON;
DECLARE @TradeInID int, @Credit decimal(10,2);
EXEC dbo.usp_ProcessTradeIn @CustomerID = ?, @EmployeeID = ?, @BookID = ?, @Qty = ?, @Condition = ?,
                            @BookTradeInID = @TradeInID OUTPUT, @CreditAmount = @Credit OUTPUT;
SELECT @TradeInID AS BookTradeInID, @Credit AS CreditAmount;
"""

CONDITIONS = ["Like New", "Good", "Fair", "Poor"]


@st.dialog("Receive purchase order", width="medium")
def receive_dialog(po_id: int, supplier: str):
    lines = query("""
        SELECT b.Title, pol.Qty, pol.UnitCost, pol.LineTotal, i.InventoryQty AS InStockNow
        FROM dbo.PurchaseOrderLine pol
        JOIN dbo.Book b ON b.BookID = pol.BookID
        LEFT JOIN dbo.Inventory i ON i.BookID = pol.BookID
        WHERE pol.PurchaseOrderID = ?""", [po_id])
    st.write(f"Book purchase order **#{po_id}** from {supplier} into stock:")
    st.dataframe(lines, hide_index=True, alt=f"Books arriving on purchase order {po_id}",
                 column_config={"UnitCost": st.column_config.NumberColumn("Unit cost", format="$%.2f"),
                                "LineTotal": st.column_config.NumberColumn("Line total", format="$%.2f"),
                                "InStockNow": st.column_config.NumberColumn("In stock now")})
    if st.button("Receive into stock", type="primary", icon=":material/move_to_inbox:", key=f"receive_po_{po_id}"):
        try:
            result = call(RECEIVE_PO, [po_id])
            flash(f"Purchase order #{po_id} received: {int(result['UnitsReceived'])} copies across "
                  f"{int(result['LinesReceived'])} title(s) added to stock.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Purchase order not received")


show_flash()

# ---------------------------------------------------------------- low stock
st.subheader("Low stock")
buffer = st.number_input("Show titles within this many copies of their minimum", min_value=0, max_value=50,
                         value=2, step=1, key="low_stock_buffer")
low = query("SELECT * FROM dbo.fn_GetLowStockBooks(?) ORDER BY InventoryQty, Title", [int(buffer)])
if low.empty:
    st.info("No titles are that close to their minimum stock.", icon=":material/check:")
else:
    st.dataframe(low, hide_index=True, alt="Titles at or near minimum stock with quantity on order and suggested reorder",
                 column_config={"BookID": st.column_config.NumberColumn("ID", width="small"),
                                "InventoryQty": st.column_config.NumberColumn("In stock"),
                                "MinimumQty": st.column_config.NumberColumn("Minimum"),
                                "QtyOnOrder": st.column_config.NumberColumn("On order"),
                                "SuggestedReorderQty": st.column_config.NumberColumn("Suggested reorder")})

# ---------------------------------------------------------------- pending purchase orders
st.subheader("Pending purchase orders")
pos = query("""
    SELECT po.PurchaseOrderID, po.OrderDate, s.SupplierName,
           (SELECT COUNT(*) FROM dbo.PurchaseOrderLine l WHERE l.PurchaseOrderID = po.PurchaseOrderID) AS Titles,
           (SELECT SUM(Qty) FROM dbo.PurchaseOrderLine l WHERE l.PurchaseOrderID = po.PurchaseOrderID) AS Copies,
           po.TotalCost
    FROM dbo.PurchaseOrder po JOIN dbo.Supplier s ON s.SupplierID = po.SupplierID
    WHERE po.Status = 'Pending'
    ORDER BY po.OrderDate""")
if pos.empty:
    st.info("No purchase orders are waiting to be received.", icon=":material/check:")
else:
    pos["Receive"] = actions(len(pos), [":material/move_to_inbox: Receive"])
    st.dataframe(pos, hide_index=True, alt="Purchase orders waiting to be received",
                 column_config={"PurchaseOrderID": st.column_config.NumberColumn("PO", width="small"),
                                "OrderDate": st.column_config.DateColumn("Ordered", format="MMM DD, YYYY"),
                                "SupplierName": st.column_config.TextColumn("Supplier"),
                                "TotalCost": st.column_config.NumberColumn("Cost", format="$%.2f"),
                                "Receive": st.column_config.ButtonColumn("Action", key="po_action")})
    click = st.session_state.get("po_action")
    if click is not None:
        row = pos.iloc[click["row"]]
        receive_dialog(int(row.PurchaseOrderID), row.SupplierName)


# ---------------------------------------------------------------- trade-in
@st.fragment
def trade_in_section():
    st.subheader("Buy a used book (trade-in)")
    customers = query("""SELECT CustomerID, CONCAT(LastName, ', ', FirstName, ' (#', CustomerID, ')') AS Label
                         FROM dbo.Customer ORDER BY LastName, FirstName""")
    employees = query("""SELECT EmployeeID, CONCAT(FirstName, ' ', LastName, ' - ', Title) AS Label
                         FROM dbo.Employee WHERE EmploymentStatus = 'Active' ORDER BY FirstName""")
    books = query("SELECT BookID, CONCAT(Title, ' (#', BookID, ')') AS Label FROM dbo.Book ORDER BY Title")

    st.session_state.setdefault("tradein_version", 0)
    v = st.session_state.tradein_version
    with st.container(border=True):
        c1, c2 = st.columns(2)
        customer = c1.selectbox("Customer", customers.Label, index=None, placeholder="Choose a customer",
                                key=f"tradein_customer_{v}")
        employee = c2.selectbox("Processed by", employees.Label, key=f"tradein_employee_{v}")
        book = c1.selectbox("Book", books.Label, index=None, placeholder="Choose a book", key=f"tradein_book_{v}")
        qty = c2.number_input("Copies", min_value=1, max_value=20, value=1, step=1, key=f"tradein_qty_{v}")
        condition = st.segmented_control("Condition", CONDITIONS, default="Good", required=True,
                                         key=f"tradein_condition_{v}")
        if book is not None:
            book_id = int(books.loc[books.Label == book, "BookID"].iloc[0])
            unit = query("SELECT dbo.fn_GetTradeInValue(?, ?) AS UnitValue", [book_id, condition]).UnitValue.iloc[0]
            st.metric("Store credit", f"${unit * qty:,.2f}", help="fn_GetTradeInValue: Like New 50%, Good 40%, "
                      "Fair 25%, Poor 10% of list price, per copy.")
        if st.button("Process trade-in", type="primary", icon=":material/sell:", key=f"tradein_submit_{v}"):
            if customer is None or book is None:
                st.error("Choose a customer and a book.", title="Trade-in not processed")
                return
            try:
                result = call(TRADE_IN, [int(customers.loc[customers.Label == customer, "CustomerID"].iloc[0]),
                                         int(employees.loc[employees.Label == employee, "EmployeeID"].iloc[0]),
                                         book_id, int(qty), condition])
                st.session_state.tradein_version += 1
                flash(f"Trade-in #{int(result['BookTradeInID'])} processed: ${result['CreditAmount']:,.2f} store credit, "
                      f"{int(qty)} copy(ies) added to stock.")
                st.rerun()
            except DbError as e:
                st.error(str(e), title="Trade-in not processed")


trade_in_section()
