import database
import followup_scheduler
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

def process_customer_message(phone_number: str, message_content: str) -> Dict[str, Any]:
    """
    Ensure the lead exists and save their incoming message.
    Returns the lead dictionary.
    """
    # 1. Fetch or create lead
    lead = database.get_lead(phone_number)
    if not lead:
        logger.info(f"New customer detected: {phone_number}. Creating lead...")
        lead = database.create_lead(phone_number)
        
        # Schedule a follow-up message to trigger after 30 seconds (for testing)
        # In production, we would use 86400 seconds (24 hours).
        followup_scheduler.schedule_followup_for_lead(phone_number, delay_seconds=30)
    
    # 2. Save incoming message
    database.save_message(phone_number, sender="customer", content=message_content)
    
    return lead

def save_bot_response(phone_number: str, reply_content: str):
    """
    Save the bot's reply message.
    """
    database.save_message(phone_number, sender="bot", content=reply_content)

def update_lead_name_if_new(phone_number: str, name: str) -> bool:
    """
    Update the lead name in the database if it is not already set.
    """
    lead = database.get_lead(phone_number)
    if not lead:
        return False
    
    # Only update if the name is not already set
    if not lead.get("name"):
        logger.info(f"Extracting and saving name '{name}' for lead {phone_number}...")
        return database.update_lead_name(phone_number, name)
    
    return False

def get_history_context(phone_number: str, limit: int = 6) -> List[Dict[str, Any]]:
    """
    Retrieves recent messages formatted for context.
    """
    return database.get_chat_history(phone_number, limit=limit)
