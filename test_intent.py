import unittest
from unittest.mock import patch, MagicMock
import os
import config
config.GEMINI_API_KEY = "mocked_active_key" # Ensure we bypass Mock/Demo mode

import ai_engine

class TestAIIntentDetection(unittest.TestCase):
    def setUp(self):
        config.GEMINI_API_KEY = "mocked_active_key"

    @patch("google.genai.Client")
    def test_intent_greeting(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"intent": "greeting", "confidence": 0.98}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.classify_intent("Hi there")
        
        self.assertEqual(result["intent"], "greeting")
        self.assertAlmostEqual(result["confidence"], 0.98)

    @patch("google.genai.Client")
    def test_intent_booking(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"intent": "booking", "confidence": 0.95}'
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.classify_intent("I want to book a haircut")
        
        self.assertEqual(result["intent"], "booking")
        self.assertAlmostEqual(result["confidence"], 0.95)

    @patch("google.genai.Client")
    def test_intent_validation_fallback(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"intent": "invalid_intent_value"' # Malformed
        mock_client.models.generate_content.return_value = mock_response

        # Execute
        result = ai_engine.classify_intent("Hi")
        
        # Should fallback to unknown
        self.assertEqual(result["intent"], "unknown")
        self.assertAlmostEqual(result["confidence"], 0.0)

    @patch("google.genai.Client")
    def test_intent_context_utilization(self, mock_client_class):
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"intent": "booking_confirmation", "confidence": 0.99}'
        mock_client.models.generate_content.return_value = mock_response

        # History context
        history = [
            {"sender": "customer", "content": "I want a haircut"},
            {"sender": "bot", "content": "I have haircut for morning. Confirm?"}
        ]

        # User says "yes"
        result = ai_engine.classify_intent("yes", history)
        
        # Verify call arguments to ensure history was passed to Gemini Client
        call_args = mock_client.models.generate_content.call_args
        contents = call_args[1]["contents"]
        
        # Contents should include history and new message
        self.assertEqual(len(contents), 3) # user -> model -> user (new message merged/appended)
        self.assertEqual(result["intent"], "booking_confirmation")

if __name__ == "__main__":
    unittest.main()
