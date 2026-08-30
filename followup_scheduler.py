import database
import config
import logging
import datetime
import asyncio
import whatsapp_client
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

def schedule_followup_for_lead(phone_number: str, delay_seconds: int = 86400) -> Dict[str, Any]:
    """
    Schedules a follow-up message for a lead by calculating the trigger time
    and saving it in the database.
    """
    trigger_time = (datetime.datetime.now() + datetime.timedelta(seconds=delay_seconds)).isoformat()
    logger.info(f"Scheduling follow-up for {phone_number} at {trigger_time} (delay: {delay_seconds}s)")
    return database.create_followup(phone_number, trigger_time)

def send_followup_message(phone_number: str, text: str) -> bool:
    """
    Sends the WhatsApp follow-up message via Meta API or mock logs it.
    """
    try:
        # Use the unified whatsapp_client to send follow-up message
        success = whatsapp_client.send_whatsapp_message(phone_number, text)
        if success:
            logger.info(f"Follow-up sent successfully to {phone_number}")
            return True
        else:
            logger.error(f"Failed to send follow-up message to {phone_number}")
            return False
    except Exception as e:
        logger.error(f"Failed to send follow-up to {phone_number}: {e}")
        return False


def get_seconds_since_last_message(phone_number: str) -> Optional[float]:
    """
    Retrieve the seconds elapsed since the last message was sent/received for a phone number.
    Returns None if no messages exist.
    """
    last_msg_time = database.get_last_message_time(phone_number)
    if not last_msg_time:
        return None
        
    try:
        # Standardize 'Z' to '+00:00' to be compatible with Python's fromisoformat
        normalized_time = last_msg_time.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(normalized_time)
        
        if dt.tzinfo is not None:
            # Convert to UTC naive to compare with utcnow
            dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
            
        elapsed = (datetime.datetime.utcnow() - dt).total_seconds()
        return elapsed
    except Exception as e:
        logger.error(f"Error parsing last message time '{last_msg_time}' for {phone_number}: {e}")
        return None


def get_job_delay_seconds(job: Dict[str, Any]) -> float:
    """
    Calculate the delay scheduled for a follow-up job (scheduled_for - created_at)
    accounting for potential naive (SQLite local vs UTC) or timezone-aware (Supabase) configurations.
    """
    scheduled_for_str = job.get("scheduled_for")
    created_at_str = job.get("created_at")
    if not scheduled_for_str or not created_at_str:
        return 86400.0
        
    try:
        sch_str = scheduled_for_str.replace("Z", "+00:00")
        cre_str = created_at_str.replace("Z", "+00:00")
        
        scheduled_dt = datetime.datetime.fromisoformat(sch_str)
        created_dt = datetime.datetime.fromisoformat(cre_str)
        
        if scheduled_dt.tzinfo is not None and created_dt.tzinfo is not None:
            # Both timezone aware
            return (scheduled_dt - created_dt).total_seconds()
        elif scheduled_dt.tzinfo is None and created_dt.tzinfo is None:
            # Both naive. SQLite stores created_at in UTC, scheduled_for in local time.
            local_now = datetime.datetime.now()
            utc_now = datetime.datetime.utcnow()
            offset = local_now - utc_now
            local_created_dt = created_dt + offset
            return (scheduled_dt - local_created_dt).total_seconds()
        else:
            # Mixed (one aware, one naive). Convert both to UTC naive.
            if scheduled_dt.tzinfo is not None:
                scheduled_dt = scheduled_dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
            if created_dt.tzinfo is not None:
                created_dt = created_dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
            return (scheduled_dt - created_dt).total_seconds()
    except Exception as e:
        logger.warning(f"Error calculating job delay for job {job.get('id')}: {e}")
        return 86400.0


async def start_followup_scheduler():
    """
    An async loop running as a background task that checks for pending
    followups, verifies if the user is in a cooldown period (to avoid spamming active users),
    and executes them.
    """
    logger.info("Follow-up background scheduler started.")
    while True:
        try:
            pending_jobs = database.get_pending_followups()
            for job in pending_jobs:
                job_id = job.get("id")
                phone = job.get("phone_number")
                
                # Dynamic cooldown window calculation based on scheduled delay
                job_delay_seconds = get_job_delay_seconds(job)
                
                if job_delay_seconds < 120:  # If scheduled with less than 2 minutes (e.g. 30s test mode)
                    cooldown_seconds = 10    # 10 second cooldown
                else:
                    cooldown_seconds = 3600   # 1 hour cooldown for production
                    
                seconds_since_last_msg = get_seconds_since_last_message(phone)
                
                if seconds_since_last_msg is not None and seconds_since_last_msg < cooldown_seconds:
                    # Reschedule the followup job for later to wait for user inactivity
                    new_scheduled_for = (datetime.datetime.now() + datetime.timedelta(seconds=cooldown_seconds)).isoformat()
                    database.reschedule_followup(job_id, new_scheduled_for)
                    logger.info(
                        f"Lead {phone} was active {seconds_since_last_msg:.1f}s ago (cooldown: {cooldown_seconds}s). "
                        f"Rescheduled follow-up job {job_id} to {new_scheduled_for}."
                    )
                    continue
                
                # Fetch lead info for personalization
                lead = database.get_lead(phone)
                customer_name = lead.get("name") if lead else None
                display_name = customer_name if customer_name else "there"
                
                # Check booking status to tailor the follow-up message
                appointments = database.get_lead_appointments(phone)
                if appointments:
                    # Case 1: Client has already booked an appointment
                    latest_appt = appointments[0]
                    service = latest_appt.get("service")
                    time_slot = latest_appt.get("preferred_time")
                    followup_text = (
                        f"Hi {display_name}! Just checking in from Sparkle Salon. We are looking forward to seeing you "
                        f"for your {service} in the {time_slot}! Let us know if you need to reschedule. 😊"
                    )
                else:
                    # Case 2: Client has not booked anything yet
                    followup_text = (
                        f"Hi {display_name}! This is Sparkle Salon. Just checking in to see if you'd like "
                        f"to book an appointment with us. We have openings for Haircuts, Facials, and Mani-Pedis. "
                        f"Let us know if we can schedule something for you today! ✨"
                    )
                
                # Dispatch the message
                success = send_followup_message(phone, followup_text)
                if success:
                    # Mark follow-up as sent and append to customer chat log
                    database.update_followup_status(job_id, "sent")
                    database.save_message(phone, sender="bot", content=followup_text)
                    logger.info(f"Successfully processed pending follow-up job {job_id} for {phone}")
                else:
                    database.update_followup_status(job_id, "failed")
                    logger.error(f"Failed processing follow-up job {job_id} for {phone}")
                    
        except Exception as e:
            logger.error(f"Error in follow-up scheduler execution: {e}")
            
        # Poll the database every 10 seconds for jobs
        await asyncio.sleep(10)
