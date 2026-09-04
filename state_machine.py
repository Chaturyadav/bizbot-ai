import logging
import database

logger = logging.getLogger(__name__)

# Define States
GREETING = "GREETING"
COLLECTING_SERVICE = "COLLECTING_SERVICE"
COLLECTING_TIME = "COLLECTING_TIME"
READY_FOR_CONFIRMATION = "READY_FOR_CONFIRMATION"
CONFIRMED = "CONFIRMED"
CANCELLED = "CANCELLED"
RESCHEDULE_PENDING = "RESCHEDULE_PENDING"
HUMAN_HANDOFF = "HUMAN_HANDOFF"

VALID_STATES = {
    GREETING, COLLECTING_SERVICE, COLLECTING_TIME, READY_FOR_CONFIRMATION,
    CONFIRMED, CANCELLED, RESCHEDULE_PENDING, HUMAN_HANDOFF
}

# Transition validation rules: maps current_state -> set of valid next_states
VALID_TRANSITIONS = {
    GREETING: {GREETING, COLLECTING_SERVICE, COLLECTING_TIME, READY_FOR_CONFIRMATION, HUMAN_HANDOFF, CANCELLED, RESCHEDULE_PENDING, CONFIRMED},
    COLLECTING_SERVICE: {GREETING, COLLECTING_SERVICE, COLLECTING_TIME, READY_FOR_CONFIRMATION, HUMAN_HANDOFF, CANCELLED, RESCHEDULE_PENDING, CONFIRMED},
    COLLECTING_TIME: {GREETING, COLLECTING_SERVICE, COLLECTING_TIME, READY_FOR_CONFIRMATION, HUMAN_HANDOFF, CANCELLED, RESCHEDULE_PENDING, CONFIRMED},
    READY_FOR_CONFIRMATION: {GREETING, CONFIRMED, COLLECTING_SERVICE, COLLECTING_TIME, HUMAN_HANDOFF, CANCELLED, RESCHEDULE_PENDING},
    CONFIRMED: {GREETING, CANCELLED, RESCHEDULE_PENDING, HUMAN_HANDOFF},
    CANCELLED: {GREETING, COLLECTING_SERVICE, COLLECTING_TIME, READY_FOR_CONFIRMATION, HUMAN_HANDOFF},
    RESCHEDULE_PENDING: {GREETING, READY_FOR_CONFIRMATION, COLLECTING_TIME, HUMAN_HANDOFF, CONFIRMED},
    HUMAN_HANDOFF: {GREETING, HUMAN_HANDOFF}
}

def can_transition(from_state: str, to_state: str) -> bool:
    """
    Check if a state transition is allowed.
    """
    if from_state not in VALID_STATES or to_state not in VALID_STATES:
        return False
    # Allow any state to transition to GREETING or HUMAN_HANDOFF for robustness
    if to_state in {GREETING, HUMAN_HANDOFF}:
        return True
    return to_state in VALID_TRANSITIONS.get(from_state, set())

def transition_to(phone_number: str, next_state: str) -> bool:
    """
    Transition a user's state to next_state if valid, and persist in the database.
    """
    current_state = database.get_conversation_state(phone_number)
    
    if can_transition(current_state, next_state):
        logger.info(f"Transitioning {phone_number} from {current_state} -> {next_state}")
        return database.update_conversation_state(phone_number, next_state)
    else:
        logger.warning(f"Invalid state transition rejected for {phone_number}: {current_state} -> {next_state}")
        return False
