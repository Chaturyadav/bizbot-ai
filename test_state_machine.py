import unittest
import os
import sqlite3

# 1. Override the database file for test isolation
import database
database.DB_FILE = "test_bizbot.db"

# Ensure clean database setup
if os.path.exists("test_bizbot.db"):
    try:
        os.remove("test_bizbot.db")
    except OSError:
        pass
database.init_sqlite_db()

import state_machine

class TestConversationStateMachine(unittest.TestCase):
    def setUp(self):
        # Clear/reinitialize database before each test
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass
        database.init_sqlite_db()
        
        # Create a test lead
        self.phone = "919999999999"
        database.create_lead(self.phone)

    def tearDown(self):
        if os.path.exists("test_bizbot.db"):
            try:
                os.remove("test_bizbot.db")
            except OSError:
                pass

    def test_initial_state_defaults_to_greeting(self):
        # Initial state should be GREETING
        state = database.get_conversation_state(self.phone)
        self.assertEqual(state, state_machine.GREETING)

    def test_valid_transitions(self):
        # GREETING -> COLLECTING_SERVICE
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.COLLECTING_SERVICE))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.COLLECTING_SERVICE)

        # COLLECTING_SERVICE -> COLLECTING_TIME
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.COLLECTING_TIME))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.COLLECTING_TIME)

        # COLLECTING_TIME -> READY_FOR_CONFIRMATION
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.READY_FOR_CONFIRMATION))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.READY_FOR_CONFIRMATION)

        # READY_FOR_CONFIRMATION -> CONFIRMED
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.CONFIRMED))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.CONFIRMED)

    def test_invalid_transition_rejected(self):
        # CONFIRMED state
        state_machine.transition_to(self.phone, state_machine.CONFIRMED)
        # CONFIRMED -> READY_FOR_CONFIRMATION should fail (invalid transition)
        self.assertFalse(state_machine.transition_to(self.phone, state_machine.READY_FOR_CONFIRMATION))
        # State should remain CONFIRMED
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.CONFIRMED)

    def test_universal_transitions(self):
        # GREETING -> COLLECTING_SERVICE
        state_machine.transition_to(self.phone, state_machine.COLLECTING_SERVICE)
        
        # Transition to HUMAN_HANDOFF from any state should work
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.HUMAN_HANDOFF))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.HUMAN_HANDOFF)
        
        # Transition to GREETING from any state should work
        self.assertTrue(state_machine.transition_to(self.phone, state_machine.GREETING))
        self.assertEqual(database.get_conversation_state(self.phone), state_machine.GREETING)

if __name__ == "__main__":
    unittest.main()
