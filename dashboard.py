import streamlit as st
import pandas as pd
import database
import os
from datetime import datetime

# Set page configurations
st.set_page_config(
    page_title="Sparkle Salon — BizBot Admin Dashboard",
    page_icon="💇",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for styling the conversation log (WhatsApp lookalike)
st.markdown("""
<style>
    .chat-bubble-customer {
        background-color: #E2E8F0;
        color: #1A202C;
        border-radius: 12px 12px 12px 0px;
        padding: 10px 14px;
        margin: 6px 0px;
        max-width: 75%;
        float: left;
        clear: both;
        font-family: sans-serif;
    }
    .chat-bubble-bot {
        background-color: #DCF8C6;
        color: #1A202C;
        border-radius: 12px 12px 0px 12px;
        padding: 10px 14px;
        margin: 6px 0px;
        max-width: 75%;
        float: right;
        clear: both;
        font-family: sans-serif;
    }
    .chat-meta {
        font-size: 0.75rem;
        color: #718096;
        margin-top: 4px;
        text-align: right;
    }
    .chat-container {
        background-color: #F7FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 15px;
        height: 500px;
        overflow-y: auto;
        margin-bottom: 20px;
    }
</style>
""", unsafe_allow_html=True)

st.title("💇 Sparkle Salon Admin Dashboard")
st.subheader("Manage your AI WhatsApp Employee, bookings, and customer leads.")
st.divider()

# Load data from database
leads_data = database.get_all_leads()
appointments_data = database.get_all_appointments()

# 1. SIDEBAR CONFIGURATIONS
st.sidebar.header("⚙️ Configuration Info")
db_mode = "Supabase (Cloud DB)" if database.is_supabase_configured() else "SQLite (Local DB)"
st.sidebar.info(f"📁 **Database Mode**: {db_mode}")

st.sidebar.markdown("""
### Quick Tips:
* Check **Leads** tab to see new customer signups.
* Check **Appointments** tab to review schedules.
* Select a user in **Conversation Logs** to view their full chat history.
""")

# 2. KEY METRICS HEADER
# Fetch followups to compute metrics via database module
all_followups = database.get_all_followups()

total_leads = len(leads_data)
total_bookings = len(appointments_data)
pending_followups = len([f for f in all_followups if f.get("status") == 'pending'])

col1, col2, col3 = st.columns(3)
with col1:
    st.metric(label="👤 Total Leads Captured", value=total_leads)
with col2:
    st.metric(label="📅 Total Bookings Made", value=total_bookings)
with col3:
    st.metric(label="⏰ Pending Follow-ups", value=pending_followups)

st.divider()

# 3. TABS LAYOUT
tab1, tab2, tab3 = st.tabs(["📋 Customer Leads", "📅 Salon Bookings", "💬 Conversation Logs"])

# TAB 1: CUSTOMER LEADS
with tab1:
    st.header("Captured Leads")
    if leads_data:
        df_leads = pd.DataFrame(leads_data)
        # Rename columns for presentation
        df_leads = df_leads.rename(columns={
            "id": "Lead ID",
            "phone_number": "Phone Number",
            "name": "Customer Name",
            "created_at": "Sign-up Date"
        })
        # Rearrange columns
        df_leads = df_leads[["Lead ID", "Customer Name", "Phone Number", "Sign-up Date"]]
        st.dataframe(df_leads, use_container_width=True)
    else:
        st.info("No leads captured yet. Send a WhatsApp message to get started!")

# TAB 2: SALON BOOKINGS
with tab2:
    st.header("Salon Appointments")
    if appointments_data:
        df_appts = pd.DataFrame(appointments_data)
        # Rename columns
        df_appts = df_appts.rename(columns={
            "id": "Booking ID",
            "phone_number": "Customer Phone",
            "customer_name": "Customer Name",
            "service": "Service",
            "preferred_time": "Time Slot",
            "status": "Status",
            "created_at": "Booked On"
        })
        # Reorder columns
        df_appts = df_appts[["Booking ID", "Customer Name", "Customer Phone", "Service", "Time Slot", "Status", "Booked On"]]
        
        # Color coding statuses
        st.dataframe(df_appts, use_container_width=True)
    else:
        st.info("No bookings recorded yet. Say 'book an appointment' in the chat to create one!")

# TAB 3: CONVERSATION LOGS
with tab3:
    st.header("Customer Chat Logs")
    if leads_data:
        # Create selectbox values. Use "Name (Phone)" if name is known, otherwise just "Phone"
        lead_options = []
        lead_map = {}
        for lead in leads_data:
            phone = lead["phone_number"]
            name = lead.get("name")
            display = f"{name} ({phone})" if name else f"Unknown Customer ({phone})"
            lead_options.append(display)
            lead_map[display] = phone
            
        selected_display = st.selectbox("Select a customer conversation turn:", lead_options)
        selected_phone = lead_map[selected_display]
        
        # Display selected lead profile card
        selected_lead = next(l for l in leads_data if l["phone_number"] == selected_phone)
        
        st.markdown(f"### 👤 Customer Profile: **{selected_lead.get('name') or 'Unknown'}**")
        p_col1, p_col2 = st.columns(2)
        p_col1.markdown(f"📱 **Phone**: `{selected_phone}`")
        p_col2.markdown(f"🕒 **First Contacted**: {selected_lead.get('created_at')}")
        
        # Retrieve message log
        chat_history = database.get_chat_history(selected_phone, limit=50)
        
        st.write("---")
        st.write("#### Conversation:")
        
        if chat_history:
            # Render chat container
            st.markdown('<div class="chat-container">', unsafe_allow_html=True)
            for msg in chat_history:
                sender = msg.get("sender")
                content = msg.get("content")
                timestamp = msg.get("created_at")
                
                # Format timestamp
                try:
                    dt = datetime.fromisoformat(timestamp)
                    display_time = dt.strftime("%b %d, %H:%M")
                except:
                    display_time = timestamp
                
                if sender == "customer":
                    st.markdown(f"""
                    <div class="chat-bubble-customer">
                        <b>Customer</b><br>
                        {content}
                        <div class="chat-meta">{display_time}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class="chat-bubble-bot">
                        <b>Sparkle Salon AI</b><br>
                        {content}
                        <div class="chat-meta">{display_time}</div>
                    </div>
                    """, unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.info("No messages found for this lead.")
    else:
        st.info("No conversations recorded yet.")
