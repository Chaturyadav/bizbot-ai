import unittest
from unittest.mock import patch, MagicMock
import os

# 1. Override the database file for test isolation BEFORE importing app components
import database
database.DB_FILE = "test_bizbot.db"

import config
config.GEMINI_API_KEY = "mocked_active_key" # Ensure we don't trigger Mock/Demo mode

import ai_engine

class TestAIResponseValidation(unittest.TestCase):
    def setUp(self):
        # Reset Mock/Demo check key
        config.GEMINI_API_KEY = "mocked_active_key"

    @patch("google.genai.Client")
    def test_valid_response_passes(self, mock_client_class):
        # Mock the client generate_content call
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Hello there", "extracted_name": "Rahul", "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        self.assertEqual(result["reply"], "Hello there")
        self.assertEqual(result["extracted_name"], "Rahul")
        self.assertIsNone(result["booking_details"])

    @patch("google.genai.Client")
    def test_malformed_json_triggers_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        mock_response.text = '{"reply": "Hello there", "extracted_name":' # Malformed JSON
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        # Check fallback response is returned
        self.assertIn("trouble understanding", result["reply"])
        self.assertIsNone(result["extracted_name"])
        self.assertIsNone(result["booking_details"])

    @patch("google.genai.Client")
    def test_missing_required_fields_triggers_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        # 'reply' is a required field in BotResponse
        mock_response.text = '{"extracted_name": "Rahul", "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        # Check fallback
        self.assertIn("trouble understanding", result["reply"])
        self.assertIsNone(result["extracted_name"])

    @patch("google.genai.Client")
    def test_incorrect_types_triggers_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        # 'reply' must be a string, but here it is a number
        mock_response.text = '{"reply": 12345, "extracted_name": "Rahul", "booking_details": null}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        # Check fallback
        self.assertIn("trouble understanding", result["reply"])

    @patch("google.genai.Client")
    def test_unexpected_structure_triggers_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        # 'booking_details' must be an object (or null), but here it is a string
        mock_response.text = '{"reply": "Hi", "extracted_name": "Rahul", "booking_details": "morning"}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        # Check fallback
        self.assertIn("trouble understanding", result["reply"])

    @patch("google.genai.Client")
    def test_empty_response_triggers_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        mock_response = MagicMock()
        mock_response.text = "   " # Empty / whitespace
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.generate_reply("Hello")
        
        # Check fallback
        self.assertIn("trouble understanding", result["reply"])

if __name__ == "__main__":
    unittest.main()
