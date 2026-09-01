import streamlit as st
import pandas as pd
import database
import state_machine
import config
import os
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional

# Set page configurations
st.set_page_config(
    page_title="BizBot AI — Sparkle Salon Owner Dashboard",
    page_icon="💇",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for modern SaaS look and WhatsApp styling
st.markdown("""
<style>
    /* Global layout & typography */
    .main {
        background-color: #F8FAFC;
    }
    
    /* Header Card */
    .biz-header-card {
        background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
        color: white;
        padding: 24px 28px;
        border-radius: 16px;
        margin-bottom: 24px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
    }
    .biz-header-title {
        font-size: 1.75rem;
        font-weight: 700;
        margin-bottom: 4px;
        color: #FFFFFF;
    }
    .biz-header-subtitle {
        font-size: 0.95rem;
        color: #94A3B8;
    }
    
    /* Metric Cards */
    .metric-card {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
        margin-bottom: 12px;
    }
    .metric-title {
        font-size: 0.85rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 6px;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: 700;
        color: #0F172A;
    }
    
    /* Status Badges */
    .badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
        text-align: center;
    }
    .badge-confirmed { background-color: #DCFCE7; color: #166534; }
    .badge-pending { background-color: #FEF9C3; color: #854D0E; }
    .badge-cancelled { background-color: #FEE2E2; color: #991B1B; }
    .badge-completed { background-color: #E0E7FF; color: #3730A3; }
    .badge-handoff { background-color: #FFE4E6; color: #9F1239; border: 1px solid #FDA4AF; }
    .badge-greeting { background-color: #F1F5F9; color: #475569; }
    .badge-reschedule { background-color: #FFEDD5; color: #9A3412; }

    /* WhatsApp Chat Styling */
    .chat-container {
        background-color: #F1F5F9;
        border: 1px solid #CBD5E1;
        border-radius: 12px;
        padding: 20px;
        height: 520px;
        overflow-y: auto;
        display: flex;
        flex-direction: column;
    }
    .chat-bubble-customer {
        background-color: #FFFFFF;
        color: #1E293B;
        border-radius: 14px 14px 14px 2px;
        padding: 10px 16px;
        margin: 6px 0px;
        max-width: 72%;
        align-self: flex-start;
        box-shadow: 0 1px 2px rgba(0,0,0,0.06);
        font-size: 0.92rem;
        line-height: 1.4;
    }
    .chat-bubble-bot {
        background-color: #DCF8C6;
        color: #1E293B;
        border-radius: 14px 14px 2px 14px;
        padding: 10px 16px;
        margin: 6px 0px;
        max-width: 72%;
        align-self: flex-end;
        box-shadow: 0 1px 2px rgba(0,0,0,0.06);
        font-size: 0.92rem;
        line-height: 1.4;
    }
    .chat-meta {
        font-size: 0.7rem;
        color: #64748B;
        margin-top: 4px;
        text-align: right;
    }
    .chat-sender-label {
        font-size: 0.72rem;
        font-weight: 700;
        margin-bottom: 2px;
    }
    .customer-label { color: #2563EB; }
    .bot-label { color: #059669; }

    /* Service Card */
    .service-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .service-title {
        font-size: 1rem;
        font-weight: 600;
        color: #0F172A;
    }
    .service-price {
        font-size: 1.1rem;
        font-weight: 700;
        color: #059669;
    }
    .service-meta {
        font-size: 0.8rem;
        color: #64748B;
    }
</style>
""", unsafe_allow_html=True)

# Helper: Time-based Greeting
def get_greeting() -> str:
    current_hour = datetime.now().hour
    if 5 <= current_hour < 12:
        return "Good morning 👋"
    elif 12 <= current_hour < 17:
        return "Good afternoon 👋"
    else:
        return "Good evening 👋"

# Helper: Format status badge HTML
def render_status_badge(status: str) -> str:
    st_clean = (status or "").lower()
    if st_clean == "confirmed":
        return f'<span class="badge badge-confirmed">Confirmed</span>'
    elif st_clean in ["pending", "ready_for_confirmation"]:
        return f'<span class="badge badge-pending">Pending</span>'
    elif st_clean == "cancelled":
        return f'<span class="badge badge-cancelled">Cancelled</span>'
    elif st_clean == "completed":
        return f'<span class="badge badge-completed">Completed</span>'
    elif st_clean == "human_handoff":
        return f'<span class="badge badge-handoff">Human Handoff</span>'
    elif st_clean == "reschedule_pending":
        return f'<span class="badge badge-reschedule">Reschedule Pending</span>'
    else:
        return f'<span class="badge badge-greeting">{status}</span>'

# Service Catalog Data matching booking_normalization and ai_engine pricing
SALON_CATALOG = [
    {"category": "Hair Services", "name": "Basic Haircut", "price": 500, "duration": 30, "aliases": ["haircut", "hair cut", "haircut men", "haircut women"], "active": True},
    {"category": "Hair Services", "name": "Hair Wash & Blow Dry", "price": 400, "duration": 30, "aliases": ["blow dry", "blowdry", "hair wash", "blow-dry"], "active": True},
    {"category": "Hair Services", "name": "Hair Coloring (Global/Root Touch-up)", "price": 2000, "duration": 90, "aliases": ["coloring", "colouring", "hair color", "global color", "root touch-up"], "active": True},
    {"category": "Hair Services", "name": "Premium Hair Spa", "price": 1200, "duration": 60, "aliases": ["hair spa", "hairspa"], "active": True},
    {"category": "Hair Services", "name": "Keratin Treatment", "price": 4500, "duration": 120, "aliases": ["keratin"], "active": True},
    {"category": "Hair Services", "name": "Smoothening / Straightening", "price": 5000, "duration": 150, "aliases": ["straightening", "straighten", "smoothening"], "active": True},
    
    {"category": "Skin & Facial", "name": "Clean-up (Hydrating/Detox)", "price": 800, "duration": 45, "aliases": ["cleanup", "clean up", "detox clean"], "active": True},
    {"category": "Skin & Facial", "name": "Premium Gold Facial", "price": 1500, "duration": 60, "aliases": ["gold facial", "facial"], "active": True},
    {"category": "Skin & Facial", "name": "Charcoal Facial", "price": 1800, "duration": 60, "aliases": ["charcoal facial", "charcoal"], "active": True},
    {"category": "Skin & Facial", "name": "Tan Removal Pack", "price": 600, "duration": 30, "aliases": ["tan removal", "tan pack", "detan"], "active": True},
    
    {"category": "Grooming & Waxing", "name": "Eyebrow Threading", "price": 100, "duration": 15, "aliases": ["eyebrow threading", "eyebrow", "eyebrows"], "active": True},
    {"category": "Grooming & Waxing", "name": "Upper Lip Threading", "price": 50, "duration": 10, "aliases": ["upper lip"], "active": True},
    {"category": "Grooming & Waxing", "name": "Full Arms Waxing (Rica)", "price": 600, "duration": 30, "aliases": ["full arms waxing", "arms waxing", "waxing arms"], "active": True},
    {"category": "Grooming & Waxing", "name": "Full Legs Waxing (Rica)", "price": 800, "duration": 45, "aliases": ["full legs waxing", "legs waxing", "waxing legs"], "active": True},
    {"category": "Grooming & Waxing", "name": "Underarms Waxing", "price": 200, "duration": 15, "aliases": ["underarms", "underarm waxing"], "active": True},
    
    {"category": "Hands & Feet", "name": "Classic Manicure", "price": 500, "duration": 40, "aliases": ["manicure", "classic manicure"], "active": True},
    {"category": "Hands & Feet", "name": "Classic Pedicure", "price": 700, "duration": 45, "aliases": ["pedicure", "classic pedicure"], "active": True},
    {"category": "Hands & Feet", "name": "Mani-Pedi combo", "price": 1000, "duration": 75, "aliases": ["mani-pedi", "manipedi", "combo"], "active": True},
    {"category": "Hands & Feet", "name": "Gel Nail Polish", "price": 600, "duration": 30, "aliases": ["gel polish", "nail polish", "gel nail polish"], "active": True},
    {"category": "Hands & Feet", "name": "Nail Art / Extensions", "price": 1500, "duration": 60, "aliases": ["nail art", "extensions", "nail extensions"], "active": True},
    
    {"category": "Makeup & Styling", "name": "Party Makeup & Hair Styling", "price": 3000, "duration": 90, "aliases": ["makeup", "party makeup", "hair styling"], "active": True},
    {"category": "Makeup & Styling", "name": "Bridal Makeup & Draping (Package)", "price": 15000, "duration": 180, "aliases": ["bridal", "bridal makeup", "bridal package"], "active": True},
]

# --- SIDEBAR NAVIGATION ---
st.sidebar.markdown("## 💇 Sparkle Salon")
st.sidebar.caption("BizBot AI Owner Control Center")
st.sidebar.divider()

# Navigation selector
nav_pages = [
    "🏠 Dashboard",
    "📅 Appointments",
    "👥 Customers",
    "💬 Conversations",
    "🔴 Human Handoff",
    "🔔 Follow-ups",
    "💇 Services",
    "📊 Analytics",
    "⚙️ Settings",
    "📢 Campaigns (Coming Soon)"
]

# Quick count of active handoffs for badge indication
kpis = database.get_dashboard_kpis()
handoff_count = kpis.get("human_handoffs", 0)

selected_page = st.sidebar.radio(
    "Navigation",
    nav_pages,
    index=0
)

st.sidebar.divider()

# Database & System Status in Sidebar
db_mode = "Supabase (Cloud DB)" if database.is_supabase_configured() else "SQLite (Local DB)"
st.sidebar.markdown(f"**Database**: `{db_mode}`")
st.sidebar.markdown(f"**AI Brain**: `Gemini 3.6 Flash Active`")
st.sidebar.markdown(f"**WhatsApp**: `Meta Cloud API Ready`")

if st.sidebar.button("🔄 Refresh Data", use_container_width=True):
    st.rerun()

st.sidebar.caption(f"Last updated: {datetime.now().strftime('%H:%M:%S')}")


# ==========================================
# PAGE 1: 🏠 DASHBOARD HOME
# ==========================================
if selected_page == "🏠 Dashboard":
    st.markdown(f"""
    <div class="biz-header-card">
        <div class="biz-header-title">Sparkle Salon — BizBot AI Control Center</div>
        <div class="biz-header-subtitle">{get_greeting()} Here's your real-time salon operations overview for today ({date.today().strftime('%A, %B %d, %Y')}).</div>
    </div>
    """, unsafe_allow_html=True)
    
    # KPI Cards Row
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Today's Leads</div>
            <div class="metric-value">{kpis['today_leads']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k2:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Today's Bookings</div>
            <div class="metric-value">{kpis['today_appointments']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k3:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Confirmations</div>
            <div class="metric-value">{kpis['pending_confirmations']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k4:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Cancelled</div>
            <div class="metric-value">{kpis['cancelled_appointments']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k5:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Active Leads</div>
            <div class="metric-value">{kpis['active_conversations']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k6:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Human Handoffs</div>
            <div class="metric-value" style="color: {'#E11D48' if kpis['human_handoffs'] > 0 else '#0F172A'};">{kpis['human_handoffs']}</div>
        </div>
        """, unsafe_allow_html=True)

    st.write("")
    
    # Two Columns: Today's Appointments & Recent Activity
    col_left, col_right = st.columns([3, 2])
    
    with col_left:
        st.subheader("📅 Today's Scheduled Appointments")
        today_appts = database.get_appointments_filtered(date_filter="today")
        
        if today_appts:
            appts_df = pd.DataFrame(today_appts)
            display_df = pd.DataFrame({
                "Time Slot": appts_df["preferred_time"],
                "Customer": appts_df["customer_name"].fillna("Unknown"),
                "Phone": appts_df["phone_number"],
                "Service": appts_df["service"],
                "Status": appts_df["status"].str.capitalize()
            })
            st.dataframe(display_df, use_container_width=True, hide_index=True)
        else:
            st.info("No appointments scheduled for today yet. New bookings from WhatsApp will appear here automatically.")

        st.subheader("💬 Recent Customer Conversations")
        customers = database.get_customers_summary()
        if customers:
            recent_custs = customers[:5]
            rec_df = pd.DataFrame([{
                "Customer": c.get("name") or "New Customer",
                "Phone": c.get("phone_number"),
                "State": c.get("conversation_state"),
                "Latest Message": (c.get("last_message_preview") or "")[:40] + ("..." if len(c.get("last_message_preview") or "") > 40 else ""),
                "Last Active": str(c.get("last_message_time") or c.get("created_at") or "")[:16].replace("T", " ")
            } for c in recent_custs])
            st.dataframe(rec_df, use_container_width=True, hide_index=True)
        else:
            st.info("No customer conversations recorded yet.")

    with col_right:
        st.subheader("🔔 Upcoming Follow-ups")
        pending_followups = [f for f in database.get_all_followups() if f.get("status") == "pending"]
        if pending_followups:
            f_df = pd.DataFrame([{
                "Customer Phone": f.get("phone_number"),
                "Scheduled For": str(f.get("scheduled_for", ""))[:16].replace("T", " "),
                "Status": f.get("status", "").capitalize()
            } for f in pending_followups[:6]])
            st.dataframe(f_df, use_container_width=True, hide_index=True)
        else:
            st.success("All automated follow-ups are up to date.")
            
        st.subheader("💡 Salon Operating Tip")
        st.markdown("""
        * **WhatsApp AI** is actively listening for customer queries 24/7.
        * If a customer asks to speak with a human, they will immediately appear in **🔴 Human Handoff**.
        * You can safely cancel or reschedule appointments on the **📅 Appointments** page.
        """)


# ==========================================
# PAGE 2: 📅 APPOINTMENTS
# ==========================================
elif selected_page == "📅 Appointments":
    st.title("📅 Appointment Management")
    st.caption("View, filter, reschedule, and manage customer bookings.")
    st.divider()

    # Filter Bar
    f_col1, f_col2, f_col3, f_col4 = st.columns([2, 2, 2, 3])
    with f_col1:
        date_filter = st.selectbox("Date Range", ["All", "Today", "Tomorrow", "This Week"], index=0)
    with f_col2:
        status_filter = st.selectbox("Status", ["All", "Confirmed", "Cancelled", "Completed", "Rescheduled"], index=0)
    with f_col3:
        all_services = ["All"] + sorted(list(set(s["name"] for s in SALON_CATALOG)))
        service_filter = st.selectbox("Service", all_services, index=0)
    with f_col4:
        search_query = st.text_input("🔍 Search Customer Name / Phone", placeholder="Type name or phone...")

    # Fetch filtered data
    filtered_appts = database.get_appointments_filtered(
        date_filter=date_filter,
        status=status_filter,
        service=service_filter,
        search_query=search_query
    )

    st.write(f"**Showing {len(filtered_appts)} appointment(s)**")

    if filtered_appts:
        table_rows = []
        for a in filtered_appts:
            table_rows.append({
                "ID": a.get("id"),
                "Customer Name": a.get("customer_name") or "Valued Customer",
                "Phone": a.get("phone_number"),
                "Service": a.get("service"),
                "Time Slot": a.get("preferred_time"),
                "Status": (a.get("status") or "confirmed").capitalize(),
                "Booked On": str(a.get("created_at") or "")[:16].replace("T", " ")
            })
        st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("⚙️ Appointment Action Controls")
        
        appt_options = {f"#{a['id']} — {a.get('customer_name') or 'Customer'} ({a.get('phone_number')}) — {a.get('service')} at {a.get('preferred_time')}": a['id'] for a in filtered_appts}
        selected_label = st.selectbox("Select an appointment to manage:", list(appt_options.keys()))
        selected_id = appt_options[selected_label]
        selected_appt = next(a for a in filtered_appts if a["id"] == selected_id)

        act_col1, act_col2, act_col3 = st.columns(3)
        
        # 1. Reschedule action
        with act_col1:
            st.markdown("#### 🔄 Reschedule")
            reschedule_date = st.date_input("New Date", min_value=date.today(), key=f"resched_d_{selected_id}")
            reschedule_slot = st.selectbox("New Time Slot", ["10:00 (Morning)", "11:30 (Morning)", "14:00 (Afternoon)", "16:00 (Afternoon)", "18:00 (Evening)", "19:30 (Evening)"], key=f"resched_t_{selected_id}")
            if st.button("Confirm Reschedule", key=f"btn_resched_{selected_id}", use_container_width=True):
                time_part = reschedule_slot.split()[0]
                new_dt_str = f"{reschedule_date.strftime('%Y-%m-%d')} {time_part}"
                success = database.reschedule_appointment(selected_id, new_dt_str)
                if success:
                    st.success(f"Appointment #{selected_id} rescheduled to {new_dt_str}!")
                    st.rerun()
                else:
                    st.error("Failed to reschedule appointment.")

        # 2. Complete action
        with act_col2:
            st.markdown("#### ✅ Mark Completed")
            st.write("Mark this appointment as attended and completed.")
            if st.button("Mark Completed", key=f"btn_comp_{selected_id}", use_container_width=True):
                success = database.update_appointment_status(selected_id, "completed")
                if success:
                    st.success(f"Appointment #{selected_id} marked as completed!")
                    st.rerun()
                else:
                    st.error("Failed to update appointment status.")

        # 3. Cancel action
        with act_col3:
            st.markdown("#### ❌ Cancel Booking")
            st.write("Safely cancel this booking.")
            confirm_cancel = st.checkbox("I confirm cancellation", key=f"chk_canc_{selected_id}")
            if st.button("Cancel Appointment", key=f"btn_canc_{selected_id}", disabled=not confirm_cancel, use_container_width=True):
                success = database.cancel_appointment(selected_id)
                if success:
                    st.warning(f"Appointment #{selected_id} has been cancelled.")
                    st.rerun()
                else:
                    st.error("Failed to cancel appointment.")

    else:
        st.info("No appointments found matching your selected filters.")


# ==========================================
# PAGE 3: 👥 CUSTOMERS
# ==========================================
elif selected_page == "👥 Customers":
    st.title("👥 Customer Relationship Management")
    st.caption("Manage customer profiles, booking histories, and communication status.")
    st.divider()

    customers = database.get_customers_summary()
    
    if not customers:
        st.info("No customer records found yet. Customers who message the salon via WhatsApp will appear here automatically.")
    else:
        search_cust = st.text_input("🔍 Search Customer by Name or Phone Number", placeholder="Search...")
        
        filtered_customers = customers
        if search_cust:
            sq = search_cust.lower().strip()
            filtered_customers = [c for c in customers if sq in str(c.get("name") or "").lower() or sq in str(c.get("phone_number") or "")]

        # Display CRM Table
        cust_table_rows = []
        for c in filtered_customers:
            appt_count = c.get("appointment_count", 0)
            if appt_count >= 3:
                status_label = "🌟 VIP Client"
            elif appt_count >= 1:
                status_label = "✅ Active Client"
            elif c.get("conversation_state") == "HUMAN_HANDOFF":
                status_label = "🔴 Needs Attention"
            else:
                status_label = "👤 New Lead"

            cust_table_rows.append({
                "Customer Name": c.get("name") or "Valued Customer",
                "Phone Number": c.get("phone_number"),
                "Total Bookings": appt_count,
                "Last Appointment": str(c.get("last_appointment") or "None"),
                "Client Status": status_label,
                "State": c.get("conversation_state", "GREETING"),
                "First Contacted": str(c.get("created_at") or "")[:10]
            })

        st.dataframe(pd.DataFrame(cust_table_rows), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("👤 Customer Detailed Profile")
        
        cust_map = {f"{c.get('name') or 'Customer'} ({c.get('phone_number')})": c.get("phone_number") for c in filtered_customers}
        selected_cust_label = st.selectbox("Select Customer to View Profile:", list(cust_map.keys()))
        selected_phone = cust_map[selected_cust_label]
        
        selected_customer = next(c for c in customers if c.get("phone_number") == selected_phone)

        cp1, cp2, cp3 = st.columns(3)
        with cp1:
            st.markdown(f"**Name**: {selected_customer.get('name') or 'Not provided yet'}")
            st.markdown(f"**Phone**: `{selected_phone}`")
        with cp2:
            st.markdown(f"**Conversation State**: `{selected_customer.get('conversation_state')}`")
            st.markdown(f"**First Contact**: {str(selected_customer.get('created_at'))[:16].replace('T', ' ')}")
        with cp3:
            pending_srv = selected_customer.get("pending_service")
            pending_tm = selected_customer.get("pending_time")
            if pending_srv and pending_tm:
                st.warning(f"Pending Booking: **{pending_srv}** at **{pending_tm}**")
            else:
                st.info("No pending booking unconfirmed.")

        # Sub-tabs for customer profile: Appointments and Conversation
        sub_tab1, sub_tab2 = st.tabs(["📅 Appointment History", "💬 WhatsApp Chat History"])
        
        with sub_tab1:
            cust_appts = database.get_lead_appointments(selected_phone)
            if cust_appts:
                st.dataframe(pd.DataFrame([{
                    "ID": a.get("id"),
                    "Service": a.get("service"),
                    "Time Slot": a.get("preferred_time"),
                    "Status": (a.get("status") or "confirmed").capitalize(),
                    "Booked Date": str(a.get("created_at") or "")[:16].replace("T", " ")
                } for a in cust_appts]), use_container_width=True, hide_index=True)
            else:
                st.info("No appointments on record for this customer.")

        with sub_tab2:
            chat_history = database.get_chat_history(selected_phone, limit=50)
            if chat_history:
                st.markdown('<div class="chat-container">', unsafe_allow_html=True)
                for msg in chat_history:
                    sender = msg.get("sender")
                    content = msg.get("content")
                    created_at = msg.get("created_at")
                    try:
                        dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                        display_time = dt.strftime("%b %d, %I:%M %p")
                    except Exception:
                        display_time = str(created_at)[:16]

                    if sender == "customer":
                        st.markdown(f"""
                        <div class="chat-bubble-customer">
                            <div class="chat-sender-label customer-label">Customer</div>
                            {content}
                            <div class="chat-meta">{display_time}</div>
                        </div>
                        """, unsafe_allow_html=True)
                    else:
                        st.markdown(f"""
                        <div class="chat-bubble-bot">
                            <div class="chat-sender-label bot-label">BizBot AI</div>
                            {content}
                            <div class="chat-meta">{display_time}</div>
                        </div>
                        """, unsafe_allow_html=True)
                st.markdown('</div>', unsafe_allow_html=True)
            else:
                st.info("No messages recorded for this customer.")


# ==========================================
# PAGE 4: 💬 CONVERSATIONS
# ==========================================
elif selected_page == "💬 Conversations":
    st.title("💬 WhatsApp Conversation Center")
    st.caption("Inspect live WhatsApp conversation turns between customers and BizBot AI.")
    st.divider()

    customers = database.get_customers_summary()
    
    if not customers:
        st.info("No conversations recorded yet.")
    else:
        c_left, c_right = st.columns([1, 2])
        
        with c_left:
            st.subheader("Conversations")
            search_chat = st.text_input("🔍 Search chat...", placeholder="Name or number...")
            
            chat_list = customers
            if search_chat:
                sq = search_chat.lower().strip()
                chat_list = [c for c in customers if sq in str(c.get("name") or "").lower() or sq in str(c.get("phone_number") or "")]

            lead_map = {f"{c.get('name') or 'Customer'} ({c.get('phone_number')})": c.get("phone_number") for c in chat_list}
            if lead_map:
                selected_chat_label = st.radio("Select Thread:", list(lead_map.keys()), index=0)
                selected_phone = lead_map[selected_chat_label]
            else:
                st.write("No matching threads.")
                selected_phone = customers[0].get("phone_number")

        with c_right:
            active_lead = next((c for c in customers if c.get("phone_number") == selected_phone), None)
            
            if active_lead:
                # Top header bar for active chat
                h1, h2, h3 = st.columns([2, 1, 1])
                with h1:
                    st.markdown(f"### 👤 {active_lead.get('name') or 'Customer'}")
                    st.caption(f"Phone: `{selected_phone}`")
                with h2:
                    st.markdown(f"**State**:")
                    state_val = active_lead.get('conversation_state') or 'GREETING'
                    st.markdown(render_status_badge(state_val), unsafe_allow_html=True)
                with h3:
                    if state_val == "HUMAN_HANDOFF":
                        st.error("🔴 Action Required")
                
                # Check for pending booking details
                p_srv, p_tm = active_lead.get("pending_service"), active_lead.get("pending_time")
                if p_srv and p_tm:
                    st.warning(f"⏳ Pending Confirmation: **{p_srv}** on **{p_tm}**")

                chat_history = database.get_chat_history(selected_phone, limit=100)
                
                if chat_history:
                    st.markdown('<div class="chat-container">', unsafe_allow_html=True)
                    for msg in chat_history:
                        sender = msg.get("sender")
                        content = msg.get("content")
                        created_at = msg.get("created_at")
                        try:
                            dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                            display_time = dt.strftime("%b %d, %I:%M %p")
                        except Exception:
                            display_time = str(created_at)[:16]

                        if sender == "customer":
                            st.markdown(f"""
                            <div class="chat-bubble-customer">
                                <div class="chat-sender-label customer-label">Customer</div>
                                {content}
                                <div class="chat-meta">{display_time}</div>
                            </div>
                            """, unsafe_allow_html=True)
                        else:
                            st.markdown(f"""
                            <div class="chat-bubble-bot">
                                <div class="chat-sender-label bot-label">Sparkle Salon (BizBot)</div>
                                {content}
                                <div class="chat-meta">{display_time}</div>
                            </div>
                            """, unsafe_allow_html=True)
                    st.markdown('</div>', unsafe_allow_html=True)
                else:
                    st.info("No messages in this chat thread.")


# ==========================================
# PAGE 5: 🔴 HUMAN HANDOFF
# ==========================================
elif selected_page == "🔴 Human Handoff":
    st.title("🔴 Human Handoff Queue")
    st.caption("Conversations that require salon manager attention, complaints, or custom requests.")
    st.divider()

    handoffs = database.get_human_handoff_queue()
    
    if handoffs:
        st.warning(f"⚠️ There are currently **{len(handoffs)}** conversation(s) awaiting human intervention.")
        
        for h in handoffs:
            phone = h.get("phone_number")
            name = h.get("customer_name") or "Valued Customer"
            last_msg = h.get("latest_message") or "No message available."
            last_time = str(h.get("latest_message_time") or "")[:16].replace("T", " ")
            
            with st.container():
                st.markdown(f"""
                <div style="background: white; border-left: 4px solid #E11D48; border-radius: 8px; padding: 16px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
                    <div style="display: flex; justify-content: space-between;">
                        <h4 style="margin: 0; color: #0F172A;">👤 {name} ({phone})</h4>
                        <span class="badge badge-handoff">Awaiting Manager</span>
                    </div>
                    <p style="margin: 8px 0 4px 0; color: #334155;"><strong>Latest Customer Message:</strong> "{last_msg}"</p>
                    <small style="color: #64748B;">Time Requested: {last_time}</small>
                </div>
                """, unsafe_allow_html=True)
                
                h_col1, h_col2, h_col3 = st.columns([2, 2, 2])
                with h_col1:
                    if st.button(f"✅ Mark Handled & Return to AI", key=f"resolve_{phone}"):
                        state_machine.transition_to(phone, state_machine.GREETING)
                        st.success(f"Conversation with {phone} has been resolved and returned to BizBot AI.")
                        st.rerun()
                with h_col2:
                    st.markdown(f"[📞 Call Customer](tel:{phone})")
                with h_col3:
                    st.caption("Phase 2: Direct WhatsApp replies from dashboard.")
                    
        st.info("💡 **Note**: When you resolve a handoff, BizBot AI resumes automated responses for future messages.")
    else:
        st.success("🎉 All conversations are normal! No customers currently require human handoff.")


# ==========================================
# PAGE 6: 🔔 FOLLOW-UPS
# ==========================================
elif selected_page == "🔔 Follow-ups":
    st.title("🔔 Automated Follow-up Management")
    st.caption("Inspect scheduled customer re-engagement follow-up messages and cooldown behavior.")
    st.divider()

    all_followups = database.get_all_followups()
    
    # Summary Metrics
    f_total = len(all_followups)
    f_pending = sum(1 for f in all_followups if f.get("status") == "pending")
    f_sent = sum(1 for f in all_followups if f.get("status") == "sent")
    f_failed = sum(1 for f in all_followups if f.get("status") == "failed")
    f_cancelled = sum(1 for f in all_followups if f.get("status") == "cancelled")

    fm1, fm2, fm3, fm4, fm5 = st.columns(5)
    fm1.metric("Total Jobs", f_total)
    fm2.metric("Pending / Scheduled", f_pending)
    fm3.metric("Sent Successfully", f_sent)
    fm4.metric("Failed", f_failed)
    fm5.metric("Cancelled", f_cancelled)
    
    st.divider()

    # Status Filter
    f_filter = st.radio("Filter Follow-ups by Status:", ["All", "Pending", "Sent", "Failed", "Cancelled"], horizontal=True)
    
    filtered_list = all_followups
    if f_filter != "All":
        filtered_list = [f for f in all_followups if f.get("status", "").lower() == f_filter.lower()]

    if filtered_list:
        table_rows = []
        for f in filtered_list:
            table_rows.append({
                "Job ID": f.get("id"),
                "Phone Number": f.get("phone_number"),
                "Scheduled Trigger Time": str(f.get("scheduled_for", ""))[:16].replace("T", " "),
                "Status": (f.get("status") or "pending").capitalize(),
                "Created Date": str(f.get("created_at", ""))[:16].replace("T", " ")
            })
        st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
        
        # Safe cancel for pending follow-ups
        pending_options = {f"Job #{f['id']} for {f['phone_number']} (Scheduled: {str(f.get('scheduled_for', ''))[:16]})": f['id'] for f in all_followups if f.get("status") == "pending"}
        if pending_options:
            st.subheader("Manage Scheduled Follow-up")
            sel_f_label = st.selectbox("Select Pending Follow-up:", list(pending_options.keys()))
            sel_f_id = pending_options[sel_f_label]
            if st.button("Cancel Follow-up Job", key="btn_cancel_followup"):
                database.cancel_followup(sel_f_id)
                st.warning(f"Follow-up Job #{sel_f_id} has been cancelled.")
                st.rerun()
    else:
        st.info("No follow-ups found for the selected status.")

    st.write("")
    st.info("""
    🛡️ **Automated Cooldown Mechanism**:
    BizBot AI's follow-up scheduler automatically verifies user activity before sending messages.
    If a customer has sent or received a message recently, the system reschedules the follow-up by 1 hour (10s in test mode) to avoid spamming actively chatting customers.
    """)


# ==========================================
# PAGE 7: 💇 SERVICES
# ==========================================
elif selected_page == "💇 Services":
    st.title("💇 Salon Service Catalog")
    st.caption("View the official Sparkle Salon menu synchronized with BizBot AI's intent recognition and booking normalization engine.")
    st.divider()

    # Search & Category Filter
    s_col1, s_col2 = st.columns([1, 2])
    with s_col1:
        categories = ["All Categories"] + sorted(list(set(s["category"] for s in SALON_CATALOG)))
        selected_cat = st.selectbox("Filter Category:", categories)
    with s_col2:
        search_srv = st.text_input("🔍 Search Service or Keyword:", placeholder="e.g. haircut, facial, keratin, bridal...")

    filtered_services = SALON_CATALOG
    if selected_cat != "All Categories":
        filtered_services = [s for s in filtered_services if s["category"] == selected_cat]
    if search_srv:
        sq = search_srv.lower().strip()
        filtered_services = [s for s in filtered_services if sq in s["name"].lower() or any(sq in a for a in s["aliases"])]

    st.write(f"**Showing {len(filtered_services)} service(s)**")

    # Render Service Cards in 2 columns
    col1, col2 = st.columns(2)
    for idx, srv in enumerate(filtered_services):
        target_col = col1 if idx % 2 == 0 else col2
        with target_col:
            aliases_str = ", ".join(srv["aliases"][:4])
            st.markdown(f"""
            <div class="service-card">
                <div style="display: flex; justify-content: space-between; align-items: baseline;">
                    <div class="service-title">{srv['name']}</div>
                    <div class="service-price">₹{srv['price']}</div>
                </div>
                <div class="service-meta" style="margin-top: 4px;">
                    <strong>Category:</strong> {srv['category']} &nbsp;|&nbsp; <strong>Est. Duration:</strong> ~{srv['duration']} mins
                </div>
                <div class="service-meta" style="margin-top: 4px; color: #475569;">
                    <strong>AI Recognizers:</strong> {aliases_str}
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.divider()
    st.caption("ℹ️ Service menu additions and edits are synchronized with the AI booking normalization engine in `booking_normalization.py`.")


# ==========================================
# PAGE 8: 📊 ANALYTICS
# ==========================================
elif selected_page == "📊 Analytics":
    st.title("📊 Salon Business Analytics")
    st.caption("Real-time performance analytics calculated directly from stored salon database records.")
    st.divider()

    analytics = database.get_analytics_data()

    # Top Metrics
    am1, am2, am3, am4 = st.columns(4)
    am1.metric("Total Leads Captured", analytics["total_leads"])
    am2.metric("Total Appointments", analytics["total_appointments"])
    am3.metric("Customer Messages", analytics["messages_summary"]["customer"])
    am4.metric("AI Bot Replies", analytics["messages_summary"]["bot"])

    st.write("")

    # Chart Section 1: Appointments by Service & Status Breakdown
    c1, c2 = st.columns(2)
    
    with c1:
        st.subheader("💇 Popular Services")
        srv_data = analytics["appointments_by_service"]
        if srv_data:
            df_srv = pd.DataFrame(srv_data).set_index("service")
            st.bar_chart(df_srv, color="#059669")
        else:
            st.info("No appointment booking data recorded yet.")

    with c2:
        st.subheader("📈 Appointment Status Breakdown")
        status_data = analytics["appointments_by_status"]
        if status_data:
            df_st = pd.DataFrame(status_data).set_index("status")
            st.bar_chart(df_st, color="#2563EB")
        else:
            st.info("No appointment status data recorded yet.")

    st.divider()

    # Chart Section 2: Trends over time
    c3, c4 = st.columns(2)
    with c3:
        st.subheader("👥 Lead Acquisition Over Time")
        lead_trend = analytics["leads_over_time"]
        if lead_trend:
            df_lt = pd.DataFrame(lead_trend).set_index("date")
            st.line_chart(df_lt, color="#7C3AED")
        else:
            st.info("No timeline data for leads yet.")

    with c4:
        st.subheader("📅 Appointments Over Time")
        appt_trend = analytics["appointments_over_time"]
        if appt_trend:
            df_at = pd.DataFrame(appt_trend).set_index("date")
            st.line_chart(df_at, color="#0D9488")
        else:
            st.info("No timeline data for appointments yet.")


# ==========================================
# PAGE 9: ⚙️ SETTINGS
# ==========================================
elif selected_page == "⚙️ Settings":
    st.title("⚙️ Business Profile & System Settings")
    st.caption("View salon configuration and verify active integration connections.")
    st.divider()

    s1, s2 = st.columns(2)
    
    with s1:
        st.subheader("🏢 Salon Profile")
        st.markdown("""
        * **Business Name**: Sparkle Salon
        * **Type**: Premium Beauty Salon & Spa
        * **Address**: Road No. 36, Jubilee Hills, Hyderabad (near Metro Station)
        * **Operating Hours**: 10:00 AM – 8:00 PM (Open all 7 Days)
        * **Salon Support Phone**: `+91 98765 43210`
        """)

    with s2:
        st.subheader("🔒 Integration Status (Masked)")
        
        # WhatsApp Cloud API status
        wa_configured = bool(config.META_ACCESS_TOKEN and config.META_ACCESS_TOKEN != "your_access_token_here")
        wa_status = "✅ Configured & Active" if wa_configured else "🟡 Sandbox / Demo Mode"
        st.markdown(f"**WhatsApp Cloud API**: {wa_status}")
        st.markdown(f"**WhatsApp Phone ID**: `{'*' * 8 + str(config.META_PHONE_NUMBER_ID)[-4:] if config.META_PHONE_NUMBER_ID else 'Not set'}`")
        
        # Gemini AI status
        gemini_configured = bool(config.GEMINI_API_KEY and config.GEMINI_API_KEY != "your_key_here")
        gemini_status = "✅ Configured (Gemini 3.6 Flash)" if gemini_configured else "🟡 Demo / Heuristic Fallback"
        st.markdown(f"**AI Engine**: {gemini_status}")
        
        # Database
        st.markdown(f"**Primary Database**: `{'Supabase Cloud DB' if database.is_supabase_configured() else 'SQLite Local Storage (bizbot.db)'}`")
        
        # Webhook
        st.markdown(f"**Webhook Verification Token**: `●●●●●●●● (Active)`")


# ==========================================
# PAGE 10: 📢 CAMPAIGNS (COMING SOON)
# ==========================================
elif selected_page == "📢 Campaigns (Coming Soon)":
    st.title("📢 WhatsApp Marketing Campaigns")
    st.info("🚀 **Coming Soon in Phase 2**\n\nBroadcast festive offers, seasonal discounts, and automated retention campaigns to past salon customers directly via WhatsApp.")

