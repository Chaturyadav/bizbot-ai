import unittest
import os
import sqlite3
import datetime
from typing import Dict, Any

# 1. Override the database file for test isolation BEFORE importing app components
import database
database.DB_FILE = "test_bizbot.db"
if os.path.exists("test_bizbot.db"):
    try:
        os.remove("test_bizbot.db")
    except OSError:
        pass
database.init_sqlite_db()

import state_machine
import dashboard

class TestDashboardDatabaseHelpers(unittest.TestCase):
    def setUp(self):
        database.DB_FILE = "test_bizbot.db"
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass
        database.init_sqlite_db()
        conn = sqlite3.connect(database.DB_FILE)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages")
        cursor.execute("DELETE FROM appointments")
        cursor.execute("DELETE FROM followups")
        cursor.execute("DELETE FROM processed_messages")
        cursor.execute("DELETE FROM leads")
        conn.commit()
        conn.close()
        self.phone1 = "919999990001"
        self.phone2 = "919999990002"

    def test_empty_database_kpis_and_queries(self):
        """Test that with 0 records, helper functions return zeroed KPIs and empty lists without crashing."""
        kpis = database.get_dashboard_kpis()
        self.assertEqual(kpis["today_leads"], 0)
        self.assertEqual(kpis["today_appointments"], 0)
        self.assertEqual(kpis["pending_confirmations"], 0)
        self.assertEqual(kpis["cancelled_appointments"], 0)
        self.assertEqual(kpis["active_conversations"], 0)
        self.assertEqual(kpis["human_handoffs"], 0)
        self.assertEqual(kpis["pending_followups"], 0)

        customers = database.get_customers_summary()
        self.assertEqual(len(customers), 0)

        appts = database.get_appointments_filtered()
        self.assertEqual(len(appts), 0)

        handoffs = database.get_human_handoff_queue()
        self.assertEqual(len(handoffs), 0)

        analytics = database.get_analytics_data()
        self.assertEqual(analytics["total_leads"], 0)
        self.assertEqual(analytics["total_appointments"], 0)
        self.assertEqual(analytics["messages_summary"]["total"], 0)

    def test_dashboard_kpis_with_data(self):
        """Test KPI aggregations with realistic data."""
        today_str = datetime.date.today().strftime("%Y-%m-%d")
        
        # Lead 1: in GREETING state
        database.create_lead(self.phone1)
        database.update_lead_name(self.phone1, "Ananya Sharma")
        
        # Lead 2: in READY_FOR_CONFIRMATION state
        database.create_lead(self.phone2)
        database.update_lead_name(self.phone2, "Rohan Verma")
        database.update_conversation_state(self.phone2, state_machine.READY_FOR_CONFIRMATION)
        database.set_pending_booking(self.phone2, "Basic Haircut", f"{today_str} 14:00")
        
        # Appointments
        database.create_appointment(self.phone1, "Premium Gold Facial", f"{today_str} 11:00", "confirmed")
        database.create_appointment(self.phone1, "Basic Haircut", f"{today_str} 16:00", "cancelled")
        
        # Follow-up
        database.create_followup(self.phone1, f"{today_str}T18:00:00")
        
        kpis = database.get_dashboard_kpis()
        self.assertEqual(kpis["today_leads"], 2)
        self.assertEqual(kpis["today_appointments"], 2)
        self.assertEqual(kpis["pending_confirmations"], 1)
        self.assertEqual(kpis["cancelled_appointments"], 1)
        self.assertEqual(kpis["active_conversations"], 2)
        self.assertEqual(kpis["human_handoffs"], 0)
        self.assertEqual(kpis["pending_followups"], 1)

    def test_customer_isolation(self):
        """Test customer summary data isolation and chat history separation."""
        database.create_lead(self.phone1)
        database.update_lead_name(self.phone1, "Alice")
        database.save_message(self.phone1, "customer", "Hello from Alice")
        database.save_message(self.phone1, "bot", "Hi Alice!")

        database.create_lead(self.phone2)
        database.update_lead_name(self.phone2, "Bob")
        database.save_message(self.phone2, "customer", "Hello from Bob")

        # Check summaries
        customers = database.get_customers_summary()
        self.assertEqual(len(customers), 2)
        
        cust1 = next(c for c in customers if c["phone_number"] == self.phone1)
        cust2 = next(c for c in customers if c["phone_number"] == self.phone2)
        
        self.assertEqual(cust1["name"], "Alice")
        self.assertEqual(cust2["name"], "Bob")

        # Chat history strictly isolated
        hist1 = database.get_chat_history(self.phone1)
        hist2 = database.get_chat_history(self.phone2)
        
        self.assertEqual(len(hist1), 2)
        self.assertEqual(len(hist2), 1)
        self.assertTrue(all("Alice" in m["content"] or "Alice" in m.get("content", "") for m in hist1))
        self.assertFalse(any("Bob" in m["content"] for m in hist1))

    def test_appointment_filtering(self):
        """Test multi-dimensional filtering by date, status, service, and search query."""
        today = datetime.date.today()
        tomorrow = today + datetime.timedelta(days=1)
        next_month = today + datetime.timedelta(days=40)
        
        today_str = today.strftime("%Y-%m-%d")
        tomorrow_str = tomorrow.strftime("%Y-%m-%d")
        next_month_str = next_month.strftime("%Y-%m-%d")

        database.create_lead(self.phone1)
        database.update_lead_name(self.phone1, "Pooja Reddy")
        database.create_lead(self.phone2)
        database.update_lead_name(self.phone2, "Vikram Rao")

        database.create_appointment(self.phone1, "Basic Haircut", f"{today_str} 10:00", "confirmed")
        database.create_appointment(self.phone1, "Premium Gold Facial", f"{tomorrow_str} 14:00", "cancelled")
        database.create_appointment(self.phone2, "Keratin Treatment", f"{next_month_str} 16:00", "confirmed")

        # Filter by today
        today_appts = database.get_appointments_filtered(date_filter="today")
        self.assertEqual(len(today_appts), 1)
        self.assertEqual(today_appts[0]["service"], "Basic Haircut")

        # Filter by tomorrow
        tomorrow_appts = database.get_appointments_filtered(date_filter="tomorrow")
        self.assertEqual(len(tomorrow_appts), 1)
        self.assertEqual(tomorrow_appts[0]["service"], "Premium Gold Facial")

        # Filter by status
        cancelled_appts = database.get_appointments_filtered(status="cancelled")
        self.assertEqual(len(cancelled_appts), 1)
        self.assertEqual(cancelled_appts[0]["service"], "Premium Gold Facial")

        # Filter by service
        keratin_appts = database.get_appointments_filtered(service="Keratin Treatment")
        self.assertEqual(len(keratin_appts), 1)
        self.assertEqual(keratin_appts[0]["customer_name"], "Vikram Rao")

        # Search query by phone
        search_appts = database.get_appointments_filtered(search_query="Vikram")
        self.assertEqual(len(search_appts), 1)
        self.assertEqual(search_appts[0]["phone_number"], self.phone2)

    def test_appointment_status_update_and_reschedule(self):
        """Test marking appointment as completed and updating preferred_time."""
        database.create_lead(self.phone1)
        appt = database.create_appointment(self.phone1, "Basic Haircut", "2026-09-10 11:00", "confirmed")
        
        all_appts = database.get_all_appointments()
        appt_id = all_appts[0]["id"]

        # Mark completed
        success = database.update_appointment_status(appt_id, "completed")
        self.assertTrue(success)
        
        updated_appts = database.get_all_appointments()
        self.assertEqual(updated_appts[0]["status"], "completed")

        # Reschedule
        resched_success = database.reschedule_appointment(appt_id, "2026-09-12 15:00")
        self.assertTrue(resched_success)
        
        resched_appts = database.get_all_appointments()
        self.assertEqual(resched_appts[0]["status"], "confirmed")
        self.assertEqual(resched_appts[0]["preferred_time"], "2026-09-12 15:00")

    def test_human_handoff_queue_and_resolution(self):
        """Test retrieving human handoffs and resolving back to GREETING state."""
        database.create_lead(self.phone1)
        database.update_lead_name(self.phone1, "Customer in Need")
        database.update_conversation_state(self.phone1, state_machine.HUMAN_HANDOFF)
        database.save_message(self.phone1, "customer", "I want to speak with a manager urgently.")

        handoffs = database.get_human_handoff_queue()
        self.assertEqual(len(handoffs), 1)
        self.assertEqual(handoffs[0]["phone_number"], self.phone1)
        self.assertEqual(handoffs[0]["latest_message"], "I want to speak with a manager urgently.")

        # Resolve handoff
        resolved = state_machine.transition_to(self.phone1, state_machine.GREETING)
        self.assertTrue(resolved)
        self.assertEqual(database.get_conversation_state(self.phone1), state_machine.GREETING)

        handoffs_after = database.get_human_handoff_queue()
        self.assertEqual(len(handoffs_after), 0)

    def test_followup_cancellation(self):
        """Test creating and cancelling scheduled follow-ups."""
        database.create_lead(self.phone1)
        database.create_followup(self.phone1, "2026-09-02T10:00:00")
        
        followups = database.get_all_followups()
        self.assertEqual(len(followups), 1)
        self.assertEqual(followups[0]["status"], "pending")
        
        f_id = followups[0]["id"]
        cancel_res = database.cancel_followup(f_id)
        self.assertTrue(cancel_res)
        
        followups_after = database.get_all_followups()
        self.assertEqual(followups_after[0]["status"], "cancelled")

    def test_analytics_data_integrity(self):
        """Test that analytics counts reflect exact stored database records."""
        database.create_lead(self.phone1)
        database.update_lead_name(self.phone1, "User One")
        database.create_lead(self.phone2)
        database.update_lead_name(self.phone2, "User Two")

        database.create_appointment(self.phone1, "Basic Haircut", "2026-09-05 10:00", "confirmed")
        database.create_appointment(self.phone2, "Basic Haircut", "2026-09-05 11:00", "confirmed")
        database.create_appointment(self.phone2, "Clean-up (Hydrating/Detox)", "2026-09-06 14:00", "cancelled")

        database.save_message(self.phone1, "customer", "Hi")
        database.save_message(self.phone1, "bot", "Hello! Welcome to Sparkle Salon.")
        database.save_message(self.phone2, "customer", "Book haircut")
        database.save_message(self.phone2, "bot", "Sure!")

        database.create_followup(self.phone1, "2026-09-02T12:00:00")

        analytics = database.get_analytics_data()
        self.assertEqual(analytics["total_leads"], 2)
        self.assertEqual(analytics["total_appointments"], 3)
        self.assertEqual(analytics["cancelled_count"], 1)
        self.assertEqual(analytics["messages_summary"]["customer"], 2)
        self.assertEqual(analytics["messages_summary"]["bot"], 2)
        self.assertEqual(analytics["messages_summary"]["total"], 4)
        
        srv_counts = {item["service"]: item["count"] for item in analytics["appointments_by_service"]}
        self.assertEqual(srv_counts.get("Basic Haircut"), 2)
        self.assertEqual(srv_counts.get("Clean-up (Hydrating/Detox)"), 1)

    def test_dashboard_ui_helper_functions(self):
        """Test dashboard greeting and status badge generator."""
        greeting = dashboard.get_greeting()
        self.assertIn("👋", greeting)

        badge_conf = dashboard.render_status_badge("confirmed")
        self.assertIn("badge-confirmed", badge_conf)

        badge_canc = dashboard.render_status_badge("cancelled")
        self.assertIn("badge-cancelled", badge_canc)

        badge_handoff = dashboard.render_status_badge("human_handoff")
        self.assertIn("badge-handoff", badge_handoff)

        # Verify salon catalog structure
        self.assertGreater(len(dashboard.SALON_CATALOG), 10)
        for srv in dashboard.SALON_CATALOG:
            self.assertIn("name", srv)
            self.assertIn("price", srv)
            self.assertIn("category", srv)
            self.assertIn("duration", srv)
            self.assertIn("aliases", srv)

if __name__ == "__main__":
    unittest.main()
