import hashlib, io, os, re, sqlite3
from datetime import date, datetime
import streamlit as st
from PIL import Image

DB = os.path.join(os.path.dirname(__file__), "cashback.db")
st.set_page_config(page_title="BillCash Nepal", page_icon="🧾", layout="wide")

OFFERS = [
    ("Wai Wai", "Wai Wai Chicken Noodles", "wai wai", 10, "Noodles"),
    ("Current", "Current Spicy Noodles", "current", 8, "Noodles"),
    ("Coca-Cola", "Coca-Cola 1L", "coca cola|coke", 15, "Drinks"),
    ("Dabur", "Dabur Chyawanprash", "dabur|chyawanprash", 25, "Health"),
    ("Lifebuoy", "Lifebuoy Soap", "lifebuoy", 6, "Personal Care"),
    ("Sunsilk", "Sunsilk Shampoo", "sunsilk", 20, "Personal Care"),
    ("Tokla", "Tokla Tea 500g", "tokla", 18, "Grocery"),
    ("Nebico", "Nebico Biscuits", "nebico", 5, "Snacks"),
]

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(phone TEXT PRIMARY KEY, name TEXT, city TEXT, balance REAL DEFAULT 0, referral TEXT);
    CREATE TABLE IF NOT EXISTS offers(id INTEGER PRIMARY KEY, brand TEXT, product TEXT, keywords TEXT, cashback REAL, category TEXT, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY, phone TEXT, store TEXT, city TEXT, bill_date TEXT, total REAL, img_hash TEXT UNIQUE, text TEXT, status TEXT, cashback REAL, created TEXT);
    CREATE TABLE IF NOT EXISTS payouts(id INTEGER PRIMARY KEY, phone TEXT, amount REAL, method TEXT, account TEXT, status TEXT, created TEXT);
    """)
    if c.execute("SELECT COUNT(*) FROM offers").fetchone()[0] == 0:
        c.executemany("INSERT INTO offers(brand,product,keywords,cashback,category) VALUES(?,?,?,?,?)", OFFERS)
    c.commit(); c.close()

def ocr(img_bytes):
    try:
        import pytesseract
        return pytesseract.image_to_string(Image.open(io.BytesIO(img_bytes))).strip()
    except Exception:
        return ""

def match_offers(text):
    c = db(); rows = c.execute("SELECT * FROM offers WHERE active=1").fetchall(); c.close()
    low = text.lower(); found = []
    for r in rows:
        if re.search(r["keywords"], low):
            found.append(dict(r))
    return found

init()
st.title("🧾 BillCash Nepal")
st.caption("Scan your shopping bill. Get cashback. Brands pay only for verified sales. Demo app — no real money moves.")

with st.sidebar:
    st.header("👤 My account")
    phone = st.text_input("Mobile number", value="9800000000")
    name = st.text_input("Name", value="Abhi")
    city = st.selectbox("City", ["Kathmandu","Lalitpur","Bhaktapur","Pokhara","Chitwan","Butwal","Biratnagar","Other"])
    if st.button("Login / Register", type="primary"):
        c = db()
        c.execute("INSERT OR IGNORE INTO users(phone,name,city,referral) VALUES(?,?,?,?)",
                  (phone, name, city, "BILL" + phone[-4:]))
        c.commit(); c.close(); st.success("Welcome, " + name)
    c = db(); u = c.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone(); c.close()
    balance = u["balance"] if u else 0
    st.metric("💰 Cashback balance", f"Rs {balance:,.0f}")
    st.write("Referral code:", u["referral"] if u else "Login first")
    page = st.radio("Menu", ["🏠 Offers","📸 Scan bill","🧾 My bills","💸 Withdraw","🏢 Brand dashboard","🛡️ Admin / Fraud check"])

if page == "🏠 Offers":
    st.subheader("Today's cashback offers")
    cat = st.selectbox("Category", ["All"] + sorted({o[4] for o in OFFERS}))
    c = db(); rows = c.execute("SELECT * FROM offers WHERE active=1").fetchall(); c.close()
    cols = st.columns(4)
    for i, r in enumerate(rows):
        if cat != "All" and r["category"] != cat: continue
        with cols[i % 4]:
            st.markdown(f"### {r['brand']}\n{r['product']}\n\n**Get Rs {r['cashback']:.0f} back**\n\n{r['category']}")

elif page == "📸 Scan bill":
    st.subheader("Upload your shopping bill")
    store = st.text_input("Shop name", value="Bhat-Bhateni")
    bill_date = st.date_input("Bill date", value=date.today())
    total = st.number_input("Bill total (Rs)", min_value=0.0, value=850.0)
    up = st.file_uploader("Bill photo", type=["jpg","jpeg","png"])
    demo = st.checkbox("Use demo bill (no photo needed)", value=True)
    pasted = st.text_area("Or paste bill text", value="BHAT-BHATENI\nWai Wai Chicken Noodles 5 x 25 = 125\nCoca-Cola 1L 2 x 110 = 220\nLifebuoy Soap 3 x 55 = 165\nTokla Tea 500g 340\nTOTAL 850" if demo else "")
    if up:
        st.image(up, width=350)
    if st.button("Check bill & claim cashback", type="primary"):
        text = pasted
        img_hash = hashlib.sha256((phone + store + str(bill_date) + text).encode()).hexdigest()
        if up:
            data = up.getvalue(); img_hash = hashlib.sha256(data).hexdigest()
            found_text = ocr(data)
            if found_text: text = found_text
            st.write("OCR text found:", found_text or "OCR engine not available on this server — using pasted/demo text.")
        found = match_offers(text)
        cashback = sum(f["cashback"] for f in found)
        c = db()
        dup = c.execute("SELECT id FROM receipts WHERE img_hash=?", (img_hash,)).fetchone()
        if dup:
            st.error("❌ This bill was already submitted. Duplicate bills get no cashback.")
            status = "duplicate"
        elif not found:
            st.warning("No offer product found on this bill. Try a bill with Wai Wai, Coca-Cola, Lifebuoy, Tokla...")
            status = "no_match"
            c.execute("INSERT INTO receipts(phone,store,city,bill_date,total,img_hash,text,status,cashback,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (phone, store, city, str(bill_date), total, img_hash, text, status, 0, datetime.now().isoformat()))
            c.commit()
        else:
            status = "approved"
            c.execute("INSERT INTO receipts(phone,store,city,bill_date,total,img_hash,text,status,cashback,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (phone, store, city, str(bill_date), total, img_hash, text, status, cashback, datetime.now().isoformat()))
            c.execute("INSERT OR IGNORE INTO users(phone,name,city,referral) VALUES(?,?,?,?)", (phone, name, city, "BILL"+phone[-4:]))
            c.execute("UPDATE users SET balance=balance+? WHERE phone=?", (cashback, phone))
            c.commit()
            st.success(f"✅ Bill approved! You earned Rs {cashback:.0f} cashback.")
            for f in found:
                st.write(f"- {f['brand']} — {f['product']}: **Rs {f['cashback']:.0f}**")
            st.balloons()
        c.close()

elif page == "🧾 My bills":
    st.subheader("My submitted bills")
    c = db(); rows = c.execute("SELECT store,city,bill_date,total,status,cashback,created FROM receipts WHERE phone=? ORDER BY id DESC", (phone,)).fetchall(); c.close()
    if rows: st.dataframe([dict(r) for r in rows], use_container_width=True)
    else: st.info("No bills yet. Go to Scan bill.")

elif page == "💸 Withdraw":
    st.subheader("Withdraw cashback (demo)")
    st.write(f"Balance: **Rs {balance:,.0f}** · Minimum withdraw Rs 100")
    method = st.selectbox("Method", ["eSewa","Khalti","Bank transfer"])
    account = st.text_input("eSewa/Khalti number or bank account")
    amount = st.number_input("Amount (Rs)", min_value=0.0, value=float(min(balance, 100)))
    if st.button("Request withdraw", type="primary"):
        if amount < 100: st.error("Minimum Rs 100.")
        elif amount > balance: st.error("Not enough balance.")
        elif not account: st.error("Enter account number.")
        else:
            c = db()
            c.execute("UPDATE users SET balance=balance-? WHERE phone=?", (amount, phone))
            c.execute("INSERT INTO payouts(phone,amount,method,account,status,created) VALUES(?,?,?,?,?,?)",
                      (phone, amount, method, account, "pending_demo", datetime.now().isoformat()))
            c.commit(); c.close()
            st.success(f"✅ Demo withdraw request saved: Rs {amount:.0f} to {method} {account}. Real payment needs eSewa/Khalti merchant account + brand money first.")

elif page == "🏢 Brand dashboard":
    st.subheader("For brands: pay only for verified buyers")
    c = db()
    total_bills = c.execute("SELECT COUNT(*) FROM receipts WHERE status='approved'").fetchone()[0]
    total_cb = c.execute("SELECT COALESCE(SUM(cashback),0) FROM receipts WHERE status='approved'").fetchone()[0]
    users_n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    c.close()
    a,b,d = st.columns(3)
    a.metric("Verified bills", total_bills); b.metric("Cashback paid (demo)", f"Rs {total_cb:,.0f}"); d.metric("Users", users_n)
    st.markdown("**Create a new offer**")
    brand = st.text_input("Brand"); product = st.text_input("Product")
    keywords = st.text_input("Bill keywords (lowercase, | for or)", placeholder="wai wai|waiwai")
    cb = st.number_input("Cashback per bill (Rs)", min_value=1.0, value=10.0)
    category = st.text_input("Category", value="Grocery")
    if st.button("Publish offer"):
        if brand and product and keywords:
            c = db(); c.execute("INSERT INTO offers(brand,product,keywords,cashback,category) VALUES(?,?,?,?,?)",
                                 (brand, product, keywords.lower(), cb, category)); c.commit(); c.close()
            st.success("Offer published. Users will see it on Offers page.")
        else: st.error("Fill brand, product, keywords.")

elif page == "🛡️ Admin / Fraud check":
    st.subheader("All bills — fraud review")
    c = db(); rows = c.execute("SELECT id,phone,store,city,bill_date,total,status,cashback FROM receipts ORDER BY id DESC").fetchall(); c.close()
    if rows: st.dataframe([dict(r) for r in rows], use_container_width=True)
    else: st.info("No bills submitted yet.")
    st.markdown("""
    **Fraud rules in this demo**
    - Same bill photo/hash submitted twice → rejected as duplicate
    - No offer product on bill → no cashback
    - Real version adds: bill date check, shop check, OCR confidence, one claim per bill per user, manual review above Rs 100
    """)

st.divider()
st.caption("BillCash Nepal demo · Validation first: real bills, real users, brand pilot. No real money, no bank details collected.")
