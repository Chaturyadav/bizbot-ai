import unittest
from unittest.mock import patch, MagicMock
import os
from google.genai import types

# 1. Override database for test isolation
import database
database.DB_FILE = "test_bizbot.db"

import config
config.GEMINI_API_KEY = "mocked_active_key" # Ensure we bypass Mock/Demo mode

import ai_engine

class TestStructuredConversationMemory(unittest.TestCase):
    def setUp(self):
        config.GEMINI_API_KEY = "mocked_active_key"

    @patch("google.genai.Client")
    def test_new_conversation_empty_history(self, mock_client_class):
        # Empty history
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Welcome", "extracted_name": null, "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute with empty history
        ai_engine.generate_reply("Hello Sparkle", history=[])
        
        # Verify contents argument
        call_args = mock_client.models.generate_content.call_args
        contents = call_args[1]["contents"]
        
        # Should contain exactly one user turn with the new message
        self.assertEqual(len(contents), 1)
        self.assertEqual(contents[0].role, "user")
        self.assertEqual(contents[0].parts[0].text, "Hello Sparkle")

    @patch("google.genai.Client")
    def test_multi_turn_conversation_alternating(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Sure, haircut", "extracted_name": null, "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        history = [
            {"sender": "customer", "content": "Hi"},
            {"sender": "bot", "content": "Hello! How can I help?"},
            {"sender": "customer", "content": "I want to book"}
        ]

        # Execute
        ai_engine.generate_reply("a haircut", history)
        
        call_args = mock_client.models.generate_content.call_args
        contents = call_args[1]["contents"]
        
        # Alternating checks:
        # History has: customer (user) -> bot (model) -> customer (user)
        # New message is: "a haircut" from customer (user).
        # Since last turn of history is "user", new message should be merged into it!
        # Total turns should be: user ("Hi") -> model ("Hello! How can I help?") -> user ("I want to book\na haircut")
        self.assertEqual(len(contents), 3)
        self.assertEqual(contents[0].role, "user")
        self.assertEqual(contents[0].parts[0].text, "Hi")
        self.assertEqual(contents[1].role, "model")
        self.assertEqual(contents[1].parts[0].text, "Hello! How can I help?")
        self.assertEqual(contents[2].role, "user")
        self.assertEqual(contents[2].parts[0].text, "I want to book\na haircut")

    @patch("google.genai.Client")
    def test_consecutive_same_roles_merging(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Hi", "extracted_name": null, "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        history = [
            {"sender": "customer", "content": "Hi"},
            {"sender": "customer", "content": "I am looking for a haircut"},
            {"sender": "bot", "content": "Sure"},
            {"sender": "bot", "content": "What time?"}
        ]

        # Execute
        ai_engine.generate_reply("morning please", history)
        
        call_args = mock_client.models.generate_content.call_args
        contents = call_args[1]["contents"]
        
        # Check that consecutive user/model turns are merged:
        # turn 0: user ("Hi\nI am looking for a haircut")
        # turn 1: model ("Sure\nWhat time?")
        # turn 2: user ("morning please")
        self.assertEqual(len(contents), 3)
        self.assertEqual(contents[0].role, "user")
        self.assertEqual(contents[0].parts[0].text, "Hi\nI am looking for a haircut")
        self.assertEqual(contents[1].role, "model")
        self.assertEqual(contents[1].parts[0].text, "Sure\nWhat time?")
        self.assertEqual(contents[2].role, "user")
        self.assertEqual(contents[2].parts[0].text, "morning please")

    @patch("google.genai.Client")
    def test_customer_isolation_and_simultaneous_history(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Ok", "extracted_name": null, "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        # Customer A history
        history_a = [{"sender": "customer", "content": "Message A"}]
        # Customer B history
        history_b = [{"sender": "customer", "content": "Message B"}]

        # Call for Customer A
        ai_engine.generate_reply("New A", history_a)
        call_args_a = mock_client.models.generate_content.call_args
        contents_a = call_args_a[1]["contents"]

        # Call for Customer B
        ai_engine.generate_reply("New B", history_b)
        call_args_b = mock_client.models.generate_content.call_args
        contents_b = call_args_b[1]["contents"]

        # Assert no leak: Customer A should only have A messages, Customer B should only have B messages
        self.assertEqual(contents_a[0].parts[0].text, "Message A\nNew A")
        self.assertEqual(contents_b[0].parts[0].text, "Message B\nNew B")

if __name__ == "__main__":
    unittest.main()
