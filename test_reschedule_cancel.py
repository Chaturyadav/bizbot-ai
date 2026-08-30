import unittest
from unittest.mock import patch, MagicMock
import os
import datetime

# 1. Override the database file for test isolation BEFORE importing app components
import database
database.DB_FILE = "test_bizbot.db"

# Ensure clean database setup
if os.path.exists("test_bizbot.db"):
    try:
        os.remove("test_bizbot.db")
    except OSError:
        pass
database.init_sqlite_db()

from main import app
from fastapi.testclient import TestClient
import state_machine

class TestCancellationAndRescheduling(unittest.TestCase):
    def setUp(self):
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass
        database.init_sqlite_db()
        self.client = TestClient(app)
        
        self.phone = "918888888888"
        database.create_lead(self.phone)
        
        self.payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "contacts": [{"profile": {"name": "TestUser"}, "wa_id": self.phone}],
                                "messages": [
                                    {
                                        "from": self.phone,
                                        "id": "wamid.test_cancel_resched_id",
                                        "timestamp": "1678912345",
                                        "text": {"body": "hello"},
                                        "type": "text"
                                    }
                                ]
                            },
                            "field": "messages"
                        }
                    ]
                }
            ]
        }

    def set_message(self, body, msg_id="wamid.test_msg_id"):
        self.payload["entry"][0]["changes"][0]["value"]["messages"][0]["text"]["body"] = body
        self.payload["entry"][0]["changes"][0]["value"]["messages"][0]["id"] = msg_id

    @patch("ai_engine.classify_intent")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_cancellation_active_appointment(self, mock_send, mock_intent):
        # Create an active future appointment
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d %H:%M")
        database.create_appointment(self.phone, "Basic Haircut", tomorrow_str, "confirmed")
        
        # Mock Intent: cancellation
        mock_intent.return_value = {"intent": "cancellation", "confidence": 0.95}
        
        self.set_message("Cancel my appointment")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # Check database: status is cancelled
        appts = database.get_lead_appointments(self.phone)
        self.assertEqual(len(appts), 1)
        self.assertEqual(appts[0]["status"], "cancelled")
        
        # State transitions to CANCELLED
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.CANCELLED)

    @patch("ai_engine.classify_intent")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_cancellation_no_active_appointment(self, mock_send, mock_intent):
        # Mock Intent: cancellation
        mock_intent.return_value = {"intent": "cancellation", "confidence": 0.95}
        
        self.set_message("Cancel my booking")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # State stays/transitions to GREETING
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.GREETING)
        
        # Verify response mentions no appointments found
        mock_send.assert_called_with(self.phone, "You don't have any active appointments to cancel right now. If you'd like to book one, let me know!")

    @patch("ai_engine.classify_intent")
    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_reschedule_direct_success(self, mock_send, mock_reply, mock_intent):
        # Create active appointment
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d 15:30")
        database.create_appointment(self.phone, "Basic Haircut", tomorrow_str, "confirmed")
        
        # Mock Intent: rescheduling
        mock_intent.return_value = {"intent": "rescheduling", "confidence": 0.95}
        
        # Mock new time extraction: tomorrow at 5:30 PM
        new_time = (datetime.datetime.now() + datetime.timedelta(days=1)).strftime("%Y-%m-%d 17:30")
        mock_reply.return_value = {
            "reply": "Reschedule",
            "extracted_name": None,
            "booking_details": {
                "service": "Basic Haircut",
                "preferred_time": new_time
            }
        }
        
        self.set_message("Move my appointment to tomorrow at 5:30 PM")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # Active appointment updated
        appts = database.get_lead_appointments(self.phone)
        self.assertEqual(len(appts), 1)
        self.assertEqual(appts[0]["preferred_time"], new_time)
        self.assertEqual(appts[0]["status"], "confirmed")
        
        # State transitions to CONFIRMED
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.CONFIRMED)

    @patch("ai_engine.classify_intent")
    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_reschedule_missing_time_prompts_user(self, mock_send, mock_reply, mock_intent):
        # Create active appointment
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d 15:30")
        database.create_appointment(self.phone, "Basic Haircut", tomorrow_str, "confirmed")
        
        # Mock Intent: rescheduling
        mock_intent.return_value = {"intent": "rescheduling", "confidence": 0.95}
        
        # No booking details extracted (no time mentioned)
        mock_reply.return_value = {
            "reply": "What time?",
            "extracted_name": None,
            "booking_details": None
        }
        
        self.set_message("I want to reschedule my appointment")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # State transitions to RESCHEDULE_PENDING
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.RESCHEDULE_PENDING)

if __name__ == "__main__":
    unittest.main()
