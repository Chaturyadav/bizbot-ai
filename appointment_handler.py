import database
import config
import logging
import os
import whatsapp_client
from typing import Dict, Any

logger = logging.getLogger(__name__)

def book_appointment(phone_number: str, service: str, preferred_time: str) -> Dict[str, Any]:
    """
    Save the appointment to the database.
    In Phase 2, this function can perform dynamic slot availability checking.
    """
    logger.info(f"Booking appointment for {phone_number}: {service} at {preferred_time}")
    
    # Save to DB
    appointment = database.create_appointment(
        phone_number=phone_number,
        service=service,
        preferred_time=preferred_time,
        status="confirmed"
    )
    return appointment

def notify_owner_of_booking(customer_phone: str, customer_name: str, service: str, preferred_time: str):
    """
    Sends a real-time WhatsApp notification to the business owner about a new booking.
    """
    owner_phone = config.OWNER_PHONE_NUMBER
    
    # Normalize customer name
    display_name = customer_name if customer_name else "A new customer"
    
    notification_text = (
        f"🚨 *New Booking Alert!* 🚨\n\n"
        f"👤 *Customer*: {display_name} ({customer_phone})\n"
        f"💇 *Service*: {service}\n"
        f"⏰ *Time Slot*: {preferred_time}\n\n"
        f"Check your dashboard for details."
    )
    
    if not owner_phone or owner_phone == "your_owner_number_here":
        logger.info(f"[OWNER NOTIFICATION MOCKED]\n{notification_text}")
        return
        
    try:
        # Send WhatsApp message to owner using the unified whatsapp_client
        success = whatsapp_client.send_whatsapp_message(owner_phone, notification_text)
        if success:
            logger.info(f"Owner notified successfully on WhatsApp: {owner_phone}")
        else:
            logger.error(f"Failed to send owner WhatsApp notification to {owner_phone}")
    except Exception as e:
        logger.error(f"Failed to send owner WhatsApp notification: {e}")
