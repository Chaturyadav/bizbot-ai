from fastapi import APIRouter, Response, Query, BackgroundTasks, status
import ai_engine
import lead_capture
import database
import appointment_handler
import state_machine
import booking_normalization
from datetime import datetime
import whatsapp_client
import config
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

@router.get("/webhook")
async def verify_webhook(
    mode: str = Query(None, alias="hub.mode"),
    token: str = Query(None, alias="hub.verify_token"),
    challenge: str = Query(None, alias="hub.challenge")
):
    """
    Webhook verification endpoint required by Meta.
    """
    logger.info(f"Received webhook verification request. mode={mode}, token={token}")
    if mode == "subscribe" and token == config.META_VERIFY_TOKEN:
        logger.info("Webhook verification successful.")
        return Response(content=challenge, media_type="text/plain")
    logger.warning("Webhook verification failed.")
    return Response(content="Forbidden", status_code=403)


async def process_incoming_message_task(from_number: str, body: str, message_id: str = None, profile_name: str = None):
    """
    Background task to process the customer's message, query the AI,
    book appointments if needed, and send the WhatsApp reply.
    """
    logger.info(f"Starting background processing for {from_number}: {body} (message_id: {message_id})")
    try:
        # Check idempotency first (atomic check & register)
        if message_id:
            is_new = database.check_and_register_message(message_id)
            if not is_new:
                logger.info(f"Duplicate message detected: {message_id}. Skipping background processing.")
                return

        # 1. Process customer message: ensure lead exists and log incoming message
        lead = lead_capture.process_customer_message(from_number, body)
        
        # 2. If profile name is available and lead has no name in DB, set it
        if profile_name:
            lead_capture.update_lead_name_if_new(from_number, profile_name)
            
        # 3. Retrieve recent message history context
        history = lead_capture.get_history_context(from_number, limit=config.HISTORY_LIMIT)
        
        # 4. Classify user intent
        intent_res = ai_engine.classify_intent(body, history)
        intent = intent_res.get("intent", "unknown")
        confidence = intent_res.get("confidence", 0.0)
        logger.info(f"Classified intent: {intent} (confidence: {confidence})")
        
        # Get current conversation state
        current_state = database.get_conversation_state(from_number)
        logger.info(f"Current conversation state for {from_number}: {current_state}")
        
        ai_reply = ""
        extracted_name = None
        
        # Check for Human Handoff intent or complaint with high confidence
        if (intent == "human_handoff" or intent == "complaint") and confidence >= 0.6:
            state_machine.transition_to(from_number, state_machine.HUMAN_HANDOFF)
            database.clear_pending_booking(from_number)
            ai_reply = "I've requested a salon manager to take over this chat. They will get back to you shortly! You can also call us directly at +91 98765 43210."
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            lead_capture.save_bot_response(from_number, ai_reply)
            return

        # Get active appointments
        active_appts = []
        appointments = database.get_lead_appointments(from_number)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        for appt in appointments:
            if appt.get("status") == "confirmed" and appt.get("preferred_time") >= now_str:
                active_appts.append(appt)

        # Handle Cancellation intent
        if intent == "cancellation" and confidence >= 0.6:
            if not active_appts:
                state_machine.transition_to(from_number, state_machine.GREETING)
                ai_reply = "You don't have any active appointments to cancel right now. If you'd like to book one, let me know!"
            else:
                appt = active_appts[0]
                database.cancel_appointment(appt["id"])
                state_machine.transition_to(from_number, state_machine.CANCELLED)
                ai_reply = f"I have cancelled your upcoming appointment for a {appt['service']} on {appt['preferred_time']}."
                
            lead_capture.save_bot_response(from_number, ai_reply)
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            return

        # Handle Rescheduling intent
        if intent == "rescheduling" and confidence >= 0.6:
            if not active_appts:
                state_machine.transition_to(from_number, state_machine.GREETING)
                ai_reply = "I couldn't find any upcoming appointments to reschedule. Would you like to book a new appointment instead?"
            else:
                # We have active booking. Check if they provided a new time slot in their message.
                ai_response = ai_engine.generate_reply(body, history)
                booking_details = ai_response.get("booking_details")
                new_time = booking_details.get("preferred_time") if booking_details else None
                val_time = booking_normalization.parse_and_validate_datetime(new_time) if new_time else None
                
                if val_time:
                    val_time_str = val_time.strftime("%Y-%m-%d %H:%M")
                    appt = active_appts[0]
                    database.reschedule_appointment(appt["id"], val_time_str)
                    state_machine.transition_to(from_number, state_machine.CONFIRMED)
                    ai_reply = f"Your appointment for a {appt['service']} has been successfully rescheduled to {val_time.strftime('%A, %B %d at %I:%M %p')}."
                else:
                    state_machine.transition_to(from_number, state_machine.RESCHEDULE_PENDING)
                    ai_reply = "Sure, I can help you reschedule. What new date and time would you prefer?"
                    
            lead_capture.save_bot_response(from_number, ai_reply)
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            return

        # Handle state: RESCHEDULE_PENDING
        if current_state == state_machine.RESCHEDULE_PENDING:
            if active_appts:
                ai_response = ai_engine.generate_reply(body, history)
                booking_details = ai_response.get("booking_details")
                new_time = booking_details.get("preferred_time") if booking_details else None
                val_time = booking_normalization.parse_and_validate_datetime(new_time) if new_time else None
                
                if val_time:
                    val_time_str = val_time.strftime("%Y-%m-%d %H:%M")
                    appt = active_appts[0]
                    database.reschedule_appointment(appt["id"], val_time_str)
                    state_machine.transition_to(from_number, state_machine.CONFIRMED)
                    ai_reply = f"Got it! Your appointment for a {appt['service']} has been rescheduled to {val_time.strftime('%A, %B %d at %I:%M %p')}."
                else:
                    ai_reply = "I couldn't parse that rescheduling time. Please provide a future date and time (e.g. tomorrow at 3 PM)."
            else:
                state_machine.transition_to(from_number, state_machine.GREETING)
                ai_reply = "I couldn't find any upcoming appointments to reschedule. Let's start over."
                
            lead_capture.save_bot_response(from_number, ai_reply)
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            return

        # Check for active pending booking and direct confirmation
        pending_service, pending_time_str = database.get_pending_booking(from_number)
        is_direct_confirm = body.lower().strip() in [
            "yes", "confirm", "yes confirm", "yes please", "ok", "sure", 
            "correct", "please confirm", "y", "yeah", "yep", "done", "confirm please",
            "yes confirmed", "confirmed", "please book", "book it"
        ] or any(phrase in body.lower() for phrase in ["yes confirm", "please confirm", "yes please", "confirm booking", "confirm appointment"])
        
        is_direct_discard = (
            body.lower().strip() in [
                "no", "cancel", "discard", "dont", "don't", "no cancel", "no thanks", "no cancel it", "cancel it", "cancel please"
            ] or any(w in body.lower() for w in ["no", "cancel", "discard", "don't", "dont"])
        )

        if pending_service and pending_time_str and (is_direct_confirm or (intent == "booking_confirmation" and confidence >= 0.6)):
            # Save the actual booking immediately
            appointment_handler.book_appointment(from_number, pending_service, pending_time_str)
            
            # Fetch customer name
            updated_lead = database.get_lead(from_number)
            customer_name = updated_lead.get("name") if updated_lead else None
            if not customer_name:
                customer_name = profile_name or "Valued Customer"
                
            # Notify owner
            appointment_handler.notify_owner_of_booking(from_number, customer_name, pending_service, pending_time_str)
            
            state_machine.transition_to(from_number, state_machine.CONFIRMED)
            database.clear_pending_booking(from_number)
            ai_reply = f"Thank you, {customer_name}! Your appointment for a {pending_service} on {pending_time_str} is now confirmed. We look forward to seeing you!"
            lead_capture.save_bot_response(from_number, ai_reply)
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            return

        if pending_service and pending_time_str and is_direct_discard and (current_state == state_machine.READY_FOR_CONFIRMATION or intent in ["cancellation", "unknown"]):
            database.clear_pending_booking(from_number)
            state_machine.transition_to(from_number, state_machine.GREETING)
            ai_reply = "No problem. I have discarded that booking request. How else can I help you today?"
            lead_capture.save_bot_response(from_number, ai_reply)
            whatsapp_client.send_whatsapp_message(from_number, ai_reply)
            return

        # Handle two-step confirmation state: READY_FOR_CONFIRMATION
        if current_state == state_machine.READY_FOR_CONFIRMATION:
            if pending_service and pending_time_str:
                # User sent something other than yes/no while pending booking exists (e.g. asking a question or updating details)
                ai_response = ai_engine.generate_reply(body, history)
                ai_reply = ai_response.get("reply", "")
                extracted_name = ai_response.get("extracted_name")
                booking_details = ai_response.get("booking_details")
                
                if booking_details:
                    service = booking_details.get("service")
                    preferred_time = booking_details.get("preferred_time")
                    norm_service = booking_normalization.normalize_service(service)
                    val_time = booking_normalization.parse_and_validate_datetime(preferred_time)
                    
                    if norm_service and val_time:
                        val_time_str = val_time.strftime("%Y-%m-%d %H:%M")
                        database.set_pending_booking(from_number, norm_service, val_time_str)
                        ai_reply = f"I've updated your request to: {norm_service} on {val_time.strftime('%A, %B %d at %I:%M %p')}. Would you like me to confirm this?"
                    else:
                        if not norm_service:
                            state_machine.transition_to(from_number, state_machine.COLLECTING_SERVICE)
                        else:
                            state_machine.transition_to(from_number, state_machine.COLLECTING_TIME)
            else:
                state_machine.transition_to(from_number, state_machine.GREETING)
                ai_reply = "Let's start fresh. What service would you like to book at Sparkle Salon?"

        else:
            # Normal Flow (Greeting, Booking collection, FAQs, etc.)
            ai_response = ai_engine.generate_reply(body, history)
            ai_reply = ai_response.get("reply", "")
            extracted_name = ai_response.get("extracted_name")
            booking_details = ai_response.get("booking_details")
            
            # If name was extracted, save it
            if extracted_name:
                lead_capture.update_lead_name_if_new(from_number, extracted_name)
                
            if booking_details:
                service = booking_details.get("service")
                preferred_time = booking_details.get("preferred_time")
                
                norm_service = booking_normalization.normalize_service(service)
                val_time = booking_normalization.parse_and_validate_datetime(preferred_time)
                
                if norm_service and val_time:
                    # Both valid! Set pending and ask for confirmation
                    val_time_str = val_time.strftime("%Y-%m-%d %H:%M")
                    database.set_pending_booking(from_number, norm_service, val_time_str)
                    if not state_machine.transition_to(from_number, state_machine.READY_FOR_CONFIRMATION):
                        database.update_conversation_state(from_number, state_machine.READY_FOR_CONFIRMATION)
                    
                    # Construct verification booking summary reply
                    ai_reply = f"I have a request for a {norm_service} on {val_time.strftime('%A, %B %d at %I:%M %p')}. Would you like me to confirm this booking?"
                else:
                    # Transition to collecting state
                    if not norm_service:
                        state_machine.transition_to(from_number, state_machine.COLLECTING_SERVICE)
                    else:
                        state_machine.transition_to(from_number, state_machine.COLLECTING_TIME)
                    
        # Log response and send reply
        lead_capture.save_bot_response(from_number, ai_reply)
        whatsapp_client.send_whatsapp_message(from_number, ai_reply)
        logger.info(f"Successfully processed and sent reply to {from_number}")
        
    except Exception as e:
        logger.error(f"Error in process_incoming_message_task: {e}", exc_info=True)


@router.post("/webhook")
async def whatsapp_webhook(
    payload: dict,
    background_tasks: BackgroundTasks
):
    """
    Webhook endpoint to handle incoming WhatsApp messages from Meta.
    Receives JSON payload containing message details.
    """
    logger.info(f"Received webhook POST: {payload}")
    
    # 1. Parse Meta's payload structure
    entry = payload.get("entry", [])
    if not entry:
        return {"status": "success", "detail": "no entries found"}
        
    changes = entry[0].get("changes", [])
    if not changes:
        return {"status": "success", "detail": "no changes found"}
        
    value = changes[0].get("value", {})
    messages = value.get("messages", [])
    
    # If no messages, it might be a status update (sent/delivered/read receipt)
    if not messages:
        return {"status": "success", "detail": "no message details (likely status update)"}
        
    message = messages[0]
    message_type = message.get("type")
    
    # We only process text messages for now
    if message_type != "text":
        logger.info(f"Ignoring non-text message type: {message_type}")
        return {"status": "success", "detail": f"ignored message type: {message_type}"}
        
    from_number = message.get("from")
    body = message.get("text", {}).get("body", "")
    
    # Extract sender's WhatsApp Profile Name if available
    contacts = value.get("contacts", [])
    profile_name = None
    if contacts:
        profile_name = contacts[0].get("profile", {}).get("name")
        
    message_id = message.get("id")
    logger.info(f"Webhook parsed message: from={from_number}, body='{body}', profile_name={profile_name}, message_id={message_id}")
    
    # 2. Defer heavy logic (Gemini + DB + Outbound API) to a background task
    # to reply immediately with 200 OK to Meta.
    background_tasks.add_task(
        process_incoming_message_task,
        from_number=from_number,
        body=body,
        message_id=message_id,
        profile_name=profile_name
    )
    
    return {"status": "success", "detail": "message scheduled for processing"}
