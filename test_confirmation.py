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
import booking_normalization

class TestTwoStepBookingConfirmation(unittest.TestCase):
    def setUp(self):
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass
        database.init_sqlite_db()
        self.client = TestClient(app)
        
        # Test lead details
        self.phone = "918888888888"
        database.create_lead(self.phone)
        
        # Base payload helper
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
                                        "id": "wamid.test_confirm_id",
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
    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_booking_intent_creates_pending_booking(self, mock_send, mock_reply, mock_intent):
        # Mock Intent: booking
        mock_intent.return_value = {"intent": "booking", "confidence": 0.95}
        
        # Mock AI Extraction: Basic Haircut at tomorrow afternoon
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d")
        
        mock_reply.return_value = {
            "reply": "Booking request",
            "extracted_name": "TestUser",
            "booking_details": {
                "service": "haircut",
                "preferred_time": f"{tomorrow_str} afternoon"
            }
        }
        
        self.set_message("I want to book a haircut tomorrow afternoon")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # Verify State -> READY_FOR_CONFIRMATION
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.READY_FOR_CONFIRMATION)
        
        # Verify Pending columns populated
        service, time_str = database.get_pending_booking(self.phone)
        self.assertEqual(service, "Basic Haircut")
        self.assertEqual(time_str, f"{tomorrow_str} 14:00")
        
        # Verify no actual appointment created yet
        appointments = database.get_lead_appointments(self.phone)
        self.assertEqual(len(appointments), 0)

    @patch("ai_engine.classify_intent")
    @patch("whatsapp_client.send_whatsapp_message")
    @patch("appointment_handler.notify_owner_of_booking")
    def test_confirmation_yes_creates_appointment(self, mock_notify, mock_send, mock_intent):
        # Set state to READY_FOR_CONFIRMATION and set pending booking details
        database.update_conversation_state(self.phone, state_machine.READY_FOR_CONFIRMATION)
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d %H:%M")
        database.set_pending_booking(self.phone, "Basic Haircut", tomorrow_str)
        
        # Mock Intent: booking_confirmation
        mock_intent.return_value = {"intent": "booking_confirmation", "confidence": 0.95}
        
        self.set_message("yes please")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # State transitions to CONFIRMED
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.CONFIRMED)
        
        # Pending columns cleared
        service, time_str = database.get_pending_booking(self.phone)
        self.assertIsNone(service)
        self.assertIsNone(time_str)
        
        # Appointment created
        appointments = database.get_lead_appointments(self.phone)
        self.assertEqual(len(appointments), 1)
        self.assertEqual(appointments[0]["service"], "Basic Haircut")
        self.assertEqual(appointments[0]["preferred_time"], tomorrow_str)

    @patch("ai_engine.classify_intent")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_rejection_no_clears_pending_booking(self, mock_send, mock_intent):
        database.update_conversation_state(self.phone, state_machine.READY_FOR_CONFIRMATION)
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        database.set_pending_booking(self.phone, "Basic Haircut", tomorrow.strftime("%Y-%m-%d 14:00"))
        
        # Mock Intent: negative / rejection
        mock_intent.return_value = {"intent": "unknown", "confidence": 0.1}
        
        self.set_message("no cancel it")
        response = self.client.post("/whatsapp/webhook", json=self.payload)
        self.assertEqual(response.status_code, 200)
        
        # State transitions back to GREETING
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.GREETING)
        
        # Pending cleared
        service, time_str = database.get_pending_booking(self.phone)
        self.assertIsNone(service)
        
        # No appointment
        appointments = database.get_lead_appointments(self.phone)
        self.assertEqual(len(appointments), 0)

if __name__ == "__main__":
    unittest.main()
