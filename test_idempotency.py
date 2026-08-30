import unittest
from unittest.mock import patch, MagicMock
import os
import sqlite3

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

# Now import the app modules
from main import app
from fastapi.testclient import TestClient
import whatsapp_handler
import ai_engine
import whatsapp_client
import appointment_handler

class TestWebhookIdempotency(unittest.TestCase):
    def setUp(self):
        # Clear/reinitialize database before each test
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass
        database.init_sqlite_db()
        self.client = TestClient(app)
        
        # Define a standard webhook payload helper
        self.payload_template = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "12345",
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": "15550000000",
                                    "phone_number_id": "12345"
                                },
                                "contacts": [
                                    {
                                        "profile": {
                                            "name": "TestUser"
                                        },
                                        "wa_id": "918888888888"
                                    }
                                ],
                                "messages": [
                                    {
                                        "from": "918888888888",
                                        "id": "wamid.test_unique_id",
                                        "timestamp": "1678912345",
                                        "text": {
                                            "body": "book a haircut morning"
                                        },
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

    def tearDown(self):
        # Close any sqlite connections and remove test file
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass

    def get_payload(self, message_id, body="book a haircut morning"):
        # Helper to generate payload with specific message_id and body
        import copy
        p = copy.deepcopy(self.payload_template)
        p["entry"][0]["changes"][0]["value"]["messages"][0]["id"] = message_id
        p["entry"][0]["changes"][0]["value"]["messages"][0]["text"]["body"] = body
        return p

    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_first_message_processed_normally(self, mock_send, mock_reply):
        # A. First message ID -> processed normally
        mock_reply.return_value = {
            "reply": "Confirming your booking",
            "extracted_name": "TestUser",
            "booking_details": {"service": "Haircut", "preferred_time": "morning"}
        }
        mock_send.return_value = True
        
        payload = self.get_payload("wamid.first_msg")
        response = self.client.post("/whatsapp/webhook", json=payload)
        
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "success", "detail": "message scheduled for processing"})
        
        # Verify AI and Client called once
        mock_reply.assert_called_once()
        mock_send.assert_any_call("918888888888", "Confirming your booking")

    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_duplicate_message_ignored(self, mock_send, mock_reply):
        # B. Same message ID -> ignored
        mock_reply.return_value = {
            "reply": "Confirming booking",
            "extracted_name": "TestUser",
            "booking_details": None
        }
        mock_send.return_value = True
        
        payload = self.get_payload("wamid.duplicate_id")
        
        # First send
        response1 = self.client.post("/whatsapp/webhook", json=payload)
        self.assertEqual(response1.status_code, 200)
        
        # Clear mock counts
        mock_reply.reset_mock()
        mock_send.reset_mock()
        
        # Second send (same message ID)
        response2 = self.client.post("/whatsapp/webhook", json=payload)
        self.assertEqual(response2.status_code, 200)
        
        # Verify AI and Client are NOT called on duplicate
        mock_reply.assert_not_called()
        mock_send.assert_not_called()

    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_triplicate_message_processed_once(self, mock_send, mock_reply):
        # C. Same message ID sent three times -> processed exactly once
        mock_reply.return_value = {
            "reply": "Hello",
            "extracted_name": None,
            "booking_details": None
        }
        mock_send.return_value = True
        
        payload = self.get_payload("wamid.triple_id")
        
        # Send 3 times
        self.client.post("/whatsapp/webhook", json=payload)
        self.client.post("/whatsapp/webhook", json=payload)
        self.client.post("/whatsapp/webhook", json=payload)
        
        # Total calls should be exactly 1
        mock_reply.assert_called_once()
        self.assertEqual(mock_send.call_count, 1)

    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_two_different_messages_processed(self, mock_send, mock_reply):
        # D. Two different message IDs -> both processed
        mock_reply.return_value = {
            "reply": "Response",
            "extracted_name": None,
            "booking_details": None
        }
        mock_send.return_value = True
        
        payload1 = self.get_payload("wamid.msg1")
        payload2 = self.get_payload("wamid.msg2")
        
        self.client.post("/whatsapp/webhook", json=payload1)
        self.client.post("/whatsapp/webhook", json=payload2)
        
        # Each should be called twice
        self.assertEqual(mock_reply.call_count, 2)
        self.assertEqual(mock_send.call_count, 2)

    @patch("ai_engine.classify_intent")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_duplicate_webhook_no_duplicate_booking(self, mock_send, mock_intent):
        # E. Duplicate webhook must not create duplicate booking
        mock_intent.return_value = {"intent": "booking_confirmation", "confidence": 0.95}
        mock_send.return_value = True
        
        # Setup pending booking and confirmation state
        database.create_lead("918888888888")
        database.update_conversation_state("918888888888", "READY_FOR_CONFIRMATION")
        database.set_pending_booking("918888888888", "Basic Haircut", "2026-08-27 10:00")
        
        payload = self.get_payload("wamid.booking_id", "yes confirm")
        
        # Send duplicate requests
        self.client.post("/whatsapp/webhook", json=payload)
        self.client.post("/whatsapp/webhook", json=payload)
        
        # Check database appointments for 918888888888
        appointments = database.get_lead_appointments("918888888888")
        self.assertEqual(len(appointments), 1) # Only 1 appointment created!

    @patch("ai_engine.generate_reply")
    @patch("whatsapp_client.send_whatsapp_message")
    def test_duplicate_webhook_no_duplicate_response(self, mock_send, mock_reply):
        # F. Duplicate webhook must not send duplicate AI response
        mock_reply.return_value = {
            "reply": "Confirming your facial appointment",
            "extracted_name": None,
            "booking_details": None
        }
        mock_send.return_value = True
        
        payload = self.get_payload("wamid.response_id")
        
        # Send duplicate requests
        self.client.post("/whatsapp/webhook", json=payload)
        self.client.post("/whatsapp/webhook", json=payload)
        
        # Outbound send call count should be exactly 1
        self.assertEqual(mock_send.call_count, 1)

    def test_database_uniqueness_constraint(self):
        # G. Database uniqueness constraint works correctly
        # Try to register the same message ID twice directly in the database
        res1 = database.check_and_register_message("wamid.constraint_test")
        res2 = database.check_and_register_message("wamid.constraint_test")
        
        self.assertTrue(res1)  # First registration succeeds
        self.assertFalse(res2) # Second registration fails (uniqueness constraint triggers)
        
        # Check that it actually exists in database
        conn = sqlite3.connect("test_bizbot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT message_id FROM processed_messages WHERE message_id = ?", ("wamid.constraint_test",))
        row = cursor.fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "wamid.constraint_test")

if __name__ == "__main__":
    unittest.main()
