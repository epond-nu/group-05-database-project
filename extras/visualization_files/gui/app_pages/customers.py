import streamlit as st

from db import DbError, blank_to_none, call, query, run, text
from ui import actions, flash, show_flash

ADD_CUSTOMER = """
SET NOCOUNT ON;
DECLARE @CustomerID int;
EXEC dbo.usp_AddCustomer @FirstName = ?, @MiddleName = ?, @LastName = ?, @Street = ?, @City = ?, @State = ?,
                         @ZipCode = ?, @PhoneNumber = ?, @Email = ?, @CustomerID = @CustomerID OUTPUT;
SELECT @CustomerID AS CustomerID;
"""

# Name/address/email update and (optional) encrypted phone update in one transaction
UPDATE_CUSTOMER = """
SET NOCOUNT ON; SET XACT_ABORT ON;
DECLARE @CustomerID int = ?, @Email varchar(100) = ?, @Phone varchar(20) = ?, @Rows int;
IF EXISTS (SELECT 1 FROM dbo.Customer WHERE Email = @Email AND CustomerID <> @CustomerID)
    THROW 50903, 'Another customer already uses this email address.', 1;
BEGIN TRANSACTION;
    UPDATE dbo.Customer
    SET FirstName = ?, MiddleName = ?, LastName = ?, Street = ?, City = ?, State = ?, ZipCode = ?, Email = @Email
    WHERE CustomerID = @CustomerID;
    IF @Phone IS NOT NULL
        EXEC dbo.usp_UpdateCustomerPhone @CustomerID = @CustomerID, @PhoneNumber = @Phone, @RowsUpdated = @Rows OUTPUT;
COMMIT TRANSACTION;
"""

DELETE_CUSTOMER = """
SET NOCOUNT ON; SET XACT_ABORT ON;
DECLARE @CustomerID int = ?;
IF EXISTS (SELECT 1 FROM dbo.[Order] WHERE CustomerID = @CustomerID)
   OR EXISTS (SELECT 1 FROM dbo.BookTradeIn WHERE CustomerID = @CustomerID)
    THROW 50902, 'This customer has orders or trade-ins, so the record must be kept.', 1;
BEGIN TRANSACTION;
    DELETE FROM dbo.CustomerPreference WHERE CustomerID = @CustomerID;
    DELETE FROM dbo.Enrollment WHERE CustomerID = @CustomerID;
    DELETE FROM dbo.Customer WHERE CustomerID = @CustomerID;
COMMIT TRANSACTION;
"""


def customer_fields(prefix: str, c: dict | None = None) -> dict:
    c = c or {}
    col1, col2, col3 = st.columns([2, 1, 2])
    v = {
        "first": col1.text_input("First name", text(c.get("FirstName")), key=f"{prefix}_first"),
        "middle": col2.text_input("Middle", text(c.get("MiddleName")), key=f"{prefix}_middle"),
        "last": col3.text_input("Last name", text(c.get("LastName")), key=f"{prefix}_last"),
    }
    col1, col2 = st.columns(2)
    v["email"] = col1.text_input("Email", text(c.get("Email")), key=f"{prefix}_email")
    v["phone"] = col2.text_input("Phone", text(c.get("PhoneNumber")), key=f"{prefix}_phone",
                                 help="Stored encrypted (AES-256) in the database.")
    v["street"] = st.text_input("Street", text(c.get("Street")), key=f"{prefix}_street")
    col1, col2, col3 = st.columns([3, 1, 2])
    v["city"] = col1.text_input("City", text(c.get("City")), key=f"{prefix}_city")
    v["state"] = col2.text_input("State", text(c.get("State")) or "MA", max_chars=2, key=f"{prefix}_state")
    v["zip"] = col3.text_input("ZIP code", text(c.get("ZipCode")), max_chars=10, key=f"{prefix}_zip")
    return v


@st.dialog("Add customer", width="medium")
def add_customer_dialog():
    with st.form("add_customer", border=False):
        v = customer_fields("addc")
        submitted = st.form_submit_button("Add customer", type="primary", icon=":material/person_add:")
    if submitted:
        try:
            result = call(ADD_CUSTOMER, [blank_to_none(v["first"]), blank_to_none(v["middle"]), blank_to_none(v["last"]),
                                         blank_to_none(v["street"]), blank_to_none(v["city"]),
                                         (blank_to_none(v["state"]) or "").upper() or None, blank_to_none(v["zip"]),
                                         blank_to_none(v["phone"]), blank_to_none(v["email"])])
            flash(f"Added customer #{int(result['CustomerID'])}: {v['first'].strip()} {v['last'].strip()}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Customer not added")


@st.dialog("Edit customer", width="medium")
def edit_customer_dialog(c: dict):
    cid = int(c["CustomerID"])
    with st.form(f"edit_customer_{cid}", border=False):
        v = customer_fields(f"editc_{cid}", c)
        submitted = st.form_submit_button("Save changes", type="primary", icon=":material/save:")
    if submitted:
        required = [v["first"], v["last"], v["street"], v["city"], v["state"], v["zip"], v["email"]]
        if any(not x.strip() for x in required):
            st.error("Name, address and email are required.")
            return
        new_phone = v["phone"].strip()
        phone_param = new_phone if new_phone and new_phone != text(c.get("PhoneNumber")) else None
        try:
            run(UPDATE_CUSTOMER, [cid, v["email"].strip(), phone_param, v["first"].strip(), blank_to_none(v["middle"]),
                                  v["last"].strip(), v["street"].strip(), v["city"].strip(),
                                  v["state"].strip().upper(), v["zip"].strip()])
            flash(f"Saved customer #{cid}: {v['first'].strip()} {v['last'].strip()}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Changes not saved")


@st.dialog("Delete customer")
def delete_customer_dialog(c: dict):
    cid = int(c["CustomerID"])
    st.write(f"Delete **{c['FirstName']} {c['LastName']}** (customer #{cid}) with their memberships and preferences?")
    st.caption("Customers with orders or trade-ins cannot be deleted.")
    if st.button("Delete customer", type="primary", icon=":material/delete:", key=f"confirm_delete_customer_{cid}"):
        try:
            run(DELETE_CUSTOMER, [cid])
            flash(f"Deleted customer #{cid}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Customer not deleted")


show_flash()

customers = query("""
    SELECT c.CustomerID, c.FirstName, c.MiddleName, c.LastName, c.Email, c.PhoneNumber,
           c.Street, c.City, c.State, c.ZipCode,
           s.CurrentMembership, s.OrderCount, s.LifetimeSpend, s.CustomerSegment
    FROM dbo.vw_CustomerContact c
    JOIN dbo.vw_CustomerSummary s ON s.CustomerID = c.CustomerID
    ORDER BY c.LastName, c.FirstName
""")

with st.container(horizontal=True, vertical_alignment="bottom"):
    search = st.text_input("Search customers", placeholder="Search by name, email or city", key="customer_search")
    segment = st.multiselect("Segment", ["VIP", "Regular", "Occasional", "No Purchases"],
                             key="customer_segment_filter", placeholder="All segments")
    if st.button("Add customer", type="primary", icon=":material/person_add:", key="open_add_customer"):
        add_customer_dialog()

view = customers.copy()
view.insert(1, "Name", view.FirstName + " " + view.LastName)
if search:
    hay = (view.Name + " " + view.Email + " " + view.City).str.lower()
    view = view[hay.str.contains(search.lower(), regex=False)]
if segment:
    view = view[view.CustomerSegment.isin(segment)]
view = view.reset_index(drop=True)
view["Actions"] = actions(len(view), [":material/edit: Edit", ":material/delete: Delete"])

if customers.PhoneNumber.isna().all() and len(customers):
    st.info("Phone numbers are encrypted and your database login is not allowed to decrypt them.",
            icon=":material/lock:")

st.caption(f"{len(view)} of {len(customers)} customers · phone numbers are decrypted by vw_CustomerContact")
st.dataframe(
    view,
    hide_index=True,
    alt="Customers with contact details, current membership, order count and lifetime spend",
    column_order=["CustomerID", "Name", "Email", "PhoneNumber", "City", "CurrentMembership", "OrderCount",
                  "LifetimeSpend", "CustomerSegment", "Actions"],
    column_config={
        "CustomerID": st.column_config.NumberColumn("ID", width="small"),
        "PhoneNumber": st.column_config.TextColumn("Phone"),
        "CurrentMembership": st.column_config.TextColumn("Membership"),
        "OrderCount": st.column_config.NumberColumn("Orders"),
        "LifetimeSpend": st.column_config.NumberColumn("Lifetime spend", format="$%.2f"),
        "CustomerSegment": st.column_config.TextColumn("Segment"),
        "Actions": st.column_config.ButtonColumn("Actions", key="customer_action", pinned=True),
    },
)

click = st.session_state.get("customer_action")
if click is not None:
    row = view.iloc[click["row"]].to_dict()
    if click["label"].endswith("Edit"):
        edit_customer_dialog(row)
    else:
        delete_customer_dialog(row)
