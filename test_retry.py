import unittest
from unittest.mock import patch, MagicMock
import retry_utils
import config

class TestRetryPolicy(unittest.TestCase):
    def setUp(self):
        # Configure standard limits for testing
        config.MAX_RETRIES = 2
        config.RETRY_INITIAL_DELAY = 0.01
        config.RETRY_BACKOFF_FACTOR = 2.0

    @patch("time.sleep")
    def test_transient_failure_then_success(self, mock_sleep):
        # Function fails first, then succeeds
        mock_func = MagicMock()
        mock_func.side_effect = [RuntimeError("Transient Connection Timeout"), "Success Response"]
        
        result = retry_utils.execute_with_retry(mock_func)
        
        self.assertEqual(result, "Success Response")
        self.assertEqual(mock_func.call_count, 2)
        mock_sleep.assert_called_once() # Should have slept once between attempt 1 and 2

    @patch("time.sleep")
    def test_permanent_failure_fails_fast(self, mock_sleep):
        # Function fails with a permanent error (e.g. 401 Unauthorized)
        mock_func = MagicMock()
        mock_func.side_effect = ValueError("Permanent Error 401 Unauthorized")
        
        with self.assertRaises(ValueError):
            retry_utils.execute_with_retry(mock_func)
            
        # Must fail immediately on first call and bypass retries
        self.assertEqual(mock_func.call_count, 1)
        mock_sleep.assert_not_called()

    @patch("time.sleep")
    def test_retry_exhaustion_raises_final_exception(self, mock_sleep):
        # Function consistently fails with transient errors
        mock_func = MagicMock()
        mock_func.side_effect = ConnectionError("Transient Server Error")
        
        with self.assertRaises(ConnectionError):
            retry_utils.execute_with_retry(mock_func)
            
        # Should call 3 times total: initial try (1) + retries (2)
        self.assertEqual(mock_func.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

if __name__ == "__main__":
    unittest.main()
