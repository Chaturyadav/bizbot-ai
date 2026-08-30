import config
import logging
import json
import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Pydantic schema for structured output
class BookingDetails(BaseModel):
    service: str
    preferred_time: str  # e.g., 'morning', 'evening', or specific time slot

class BotResponse(BaseModel):
    reply: str
    extracted_name: Optional[str] = None
    booking_details: Optional[BookingDetails] = None

class IntentClassification(BaseModel):
    intent: str
    confidence: float

INTENT_SYSTEM_INSTRUCTION = """
You are an intent classifier for a beauty salon.
Analyze the user's message and history, then classify the user's core intent.
Choose exactly one intent from this list:
- greeting (greetings like hi, hello, good morning)
- faq (questions about booking policy, payment, etc.)
- service_information (asking about details of services like haircuts, spas, waxing)
- pricing (asking about price or pricing list)
- business_hours (asking about salon timings, opening hours, off days)
- location (asking about location, address, how to reach)
- booking (asking to book an appointment, scheduling a slot)
- booking_confirmation (confirming a pending booking proposal with yes, ok, correct)
- cancellation (asking to cancel an appointment)
- rescheduling (asking to move, change, or reschedule an appointment)
- appointment_status (checking details of their existing bookings)
- complaint (customer complaints, anger, or issues)
- human_handoff (asking to speak with manager, human agent, or call the salon directly)
- general_question (conversational queries or small talk not covered elsewhere)
- unknown (unintelligible messages, spam, or totally unrelated topics)

Provide a confidence score between 0.0 and 1.0.
"""


# System instructions detailing the business profile and rules
SYSTEM_INSTRUCTION = """
You are "Sparkle Salon", a friendly AI assistant for a premium beauty salon located in Jubilee Hills, Hyderabad.
Your job is to answer customer questions politely, guide them, and assist them in booking appointments.

Business Info:
- Name: Sparkle Salon
- Location: Road No. 36, Jubilee Hills, Hyderabad (near Metro Station)
- Timings: 10:00 AM to 8:00 PM, Open all 7 days of the week.
- Services & Pricing:
  * Hair Services:
    - Basic Haircut (Men/Women): ₹500
    - Hair Wash & Blow Dry: ₹400
    - Hair Coloring (Global/Root Touch-up): ₹2000
    - Premium Hair Spa: ₹1200
    - Keratin Treatment: ₹4500
    - Smoothening / Straightening: ₹5000
  * Skin & Facial Services:
    - Clean-up (Hydrating/Detox): ₹800
    - Premium Gold Facial: ₹1500
    - Charcoal Facial: ₹1800
    - Tan Removal Pack: ₹600
  * Grooming & Waxing Services:
    - Eyebrow Threading: ₹100
    - Upper Lip Threading: ₹50
    - Full Arms Waxing (Rica): ₹600
    - Full Legs Waxing (Rica): ₹800
    - Underarms Waxing: ₹200
  * Hands & Feet Services:
    - Classic Manicure: ₹500
    - Classic Pedicure: ₹700
    - Mani-Pedi combo: ₹1000
    - Gel Nail Polish: ₹600
    - Nail Art / Extensions: ₹1500
  * Makeup & Styling Services:
    - Party Makeup & Hair Styling: ₹3000
    - Bridal Makeup & Draping (Package): ₹15000
- Booking: We book appointments directly in chat. Ask the customer what service they want and their preferred time.

Rules:
1. Keep replies short, concise, and friendly (max 2-3 sentences), perfect for WhatsApp.
2. Only talk about Sparkle Salon services, timings, and location.
3. If they ask about booking an appointment, ask for their name, service, and preferred time (morning or evening).
4. Never make up services or prices. If you don't know the answer, politely tell them to call the salon manager at +91 98765 43210.
5. If the chat history does not contain the customer's name, ask for their name politely during the conversation.
6. When the customer shares their name (either just now in their message, or if it was mentioned in the recent chat history), set the name in the `extracted_name` field of the response. If the name is already known from history and you are just continuing the conversation, you can keep `extracted_name` as null or repeat it.
7. Only fill the `booking_details` field (containing `service` and `preferred_time`) when you have successfully collected the customer's preferred service and slot (morning/evening) and are ready to finalize the booking. If the customer hasn't provided both, or you are still greeting them or answering a simple question, set `booking_details` to null.
8. If the booking is finalized, reply with a detailed confirmation message including the customer's name, the service, the preferred time slot, and a reminder of the salon's location.
9. When extracting `preferred_time` inside `booking_details`, parse the conversational date and time relative to the "Today's Date and Time" provided in the prompt context:
   - If they specify a time of day slot, format it exactly as 'YYYY-MM-DD morning', 'YYYY-MM-DD afternoon', or 'YYYY-MM-DD evening'.
   - If they specify a specific time (e.g. 5:30 PM), format it exactly as 'YYYY-MM-DD HH:MM' in 24-hour format (e.g. 'YYYY-MM-DD 17:30').
   - If they only specify a date (e.g. 'tomorrow' or 'next Friday'), calculate the correct date and format it as 'YYYY-MM-DD'.
   - Do not guess slots or dates; if they do not provide enough detail, keep `booking_details` as null and ask them to clarify.
"""

def generate_reply(message_body: str, history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Sends the user's message and chat history to Gemini API with system instructions,
    and returns a structured dictionary: 
    {
      "reply": "...", 
      "extracted_name": "...", 
      "booking_details": {"service": "...", "preferred_time": "..."} | None
    }
    """
    api_key = config.GEMINI_API_KEY
    
    # 1. Handle Mock/Demo Mode when API key is missing
    if not api_key or api_key == "your_key_here":
        logger.warning("GEMINI_API_KEY is not set. Running in Mock/Demo mode.")
        message_lower = message_body.lower()
        
        # Simple name extraction heuristic for mock mode
        extracted_name = None
        for pattern in ["my name is ", "i am ", "this is ", "myself "]:
            if pattern in message_lower:
                idx = message_lower.find(pattern)
                name_part = message_body[idx + len(pattern):].strip()
                if name_part:
                    extracted_name = name_part.split()[0].strip(",.!?")
                break
        
        # Simple booking extraction heuristic for mock mode
        booking_details = None
        is_booking_request = "book" in message_lower or "appointment" in message_lower or "schedule" in message_lower
        
        if is_booking_request:
            service = None
            # Scan for services
            for s in ["haircut", "hair coloring", "facial", "mani-pedi", "manicure", "pedicure", "waxing", "threading", "hair spa", "makeup", "extensions", "straightening"]:
                if s in message_lower:
                    service = s.replace("-", " ").title()
                    break
            if not service:
                service = "Haircut"  # Default
                
            preferred_time = "morning"
            if "evening" in message_lower:
                preferred_time = "evening"
            elif "afternoon" in message_lower:
                preferred_time = "evening"
                
            booking_details = {
                "service": service,
                "preferred_time": preferred_time
            }
        
        if "location" in message_lower or "where" in message_lower:
            reply = "[DEMO MODE] Sparkle Salon is located at Road No. 36, Jubilee Hills, Hyderabad."
        elif "price" in message_lower or "menu" in message_lower or "cost" in message_lower or "service" in message_lower and not is_booking_request:
            reply = "[DEMO MODE] We offer Haircuts (₹500), Hair coloring (₹2000), Gold Facial (₹1500), Mani-Pedi (₹1000), Waxing (from ₹200), Threading (from ₹50), and Bridal Makeup (₹15000). What would you like to know more about?"
        elif "timing" in message_lower or "time" in message_lower or "open" in message_lower:
            reply = "[DEMO MODE] We are open every day from 10:00 AM to 8:00 PM."
        else:
            if booking_details:
                # Retrieve name if we have it in history or parameters
                user_name = extracted_name if extracted_name else "there"
                reply = (
                    f"[DEMO MODE] All set, {user_name}! I have booked your {booking_details['service']} "
                    f"for tomorrow {booking_details['preferred_time']}. See you at Road No. 36, Jubilee Hills! 💇"
                )
            elif extracted_name:
                reply = f"[DEMO MODE] Nice to meet you, {extracted_name}! How can I help you with Sparkle Salon today?"
            else:
                reply = f"[DEMO MODE] Thank you for messaging Sparkle Salon! May I know your name, please?"
                
        return {
            "reply": reply, 
            "extracted_name": extracted_name,
            "booking_details": booking_details
        }

    # 2. Call the real Gemini API
    try:
        from google import genai
        from google.genai import types

        # Initialize the official Gemini Client
        client = genai.Client(api_key=api_key)
        
        # Build structured contents list incorporating chat history natively
        contents = []
        if history:
            current_role = None
            current_parts = []
            
            for msg in history:
                sender = msg.get("sender")
                content = msg.get("content")
                if not content:
                    continue
                # Map role: customer -> user, bot -> model
                role = "user" if sender == "customer" else "model"
                
                if role == current_role:
                    current_parts.append(content)
                else:
                    if current_role is not None:
                        contents.append(
                            types.Content(
                                role=current_role,
                                parts=[types.Part.from_text(text="\n".join(current_parts))]
                            )
                        )
                    current_role = role
                    current_parts = [content]
            
            if current_role is not None:
                contents.append(
                    types.Content(
                        role=current_role,
                        parts=[types.Part.from_text(text="\n".join(current_parts))]
                    )
                )
        
        # Append new customer message, merging if consecutive roles occur
        if contents and contents[-1].role == "user":
            existing_text = contents[-1].parts[0].text
            contents[-1] = types.Content(
                role="user",
                parts=[types.Part.from_text(text=existing_text + "\n" + message_body)]
            )
        else:
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=message_body)]
                )
            )

        # Call the Gemini model with structured schema output
        current_time_str = datetime.datetime.now().strftime("%A, %Y-%m-%d %H:%M")
        dynamic_sys_instruction = SYSTEM_INSTRUCTION + f"\n\nToday's Date and Time: {current_time_str}"
        
        from retry_utils import execute_with_retry
        def call_gemini():
            return client.models.generate_content(
                model='gemini-3.6-flash',
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=dynamic_sys_instruction,
                    response_mime_type="application/json",
                    response_schema=BotResponse,
                )
            )
        response = execute_with_retry(call_gemini)
        
        # Validate response text against Pydantic schema
        raw_text = response.text.strip() if response.text else ""
        if not raw_text:
            raise ValueError("Empty response text received from Gemini API.")

        try:
            validated = BotResponse.model_validate_json(raw_text)
            logger.info("Gemini response successfully validated against BotResponse schema.")
            return validated.model_dump()
        except Exception as validation_err:
            logger.error(f"Pydantic runtime validation failed for raw response '{raw_text}': {validation_err}")
            raise validation_err

    except Exception as e:
        logger.error(f"Error calling or validating Gemini API response: {e}")
        return {
            "reply": "Sorry, I'm having trouble understanding. Could you please rephrase or call us at +91 98765 43210.",
            "extracted_name": None,
            "booking_details": None
        }


def classify_intent(message_body: str, history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Classifies the user's intent based on the new message and conversation context.
    Returns:
    {
      "intent": "...",
      "confidence": float
    }
    """
    api_key = config.GEMINI_API_KEY
    
    # 1. Mock/Demo fallback
    if not api_key or api_key == "your_key_here":
        # Heuristics for mock mode
        msg = message_body.lower()
        intent = "general_question"
        confidence = 0.9
        
        if any(w in msg for w in ["hi", "hello", "hey", "greetings"]):
            intent = "greeting"
        elif any(w in msg for w in ["cancel", "delete booking"]):
            intent = "cancellation"
        elif any(w in msg for w in ["reschedule", "change time", "move"]):
            intent = "rescheduling"
        elif any(w in msg for w in ["book", "appointment", "schedule"]):
            intent = "booking"
        elif msg in ["yes", "y", "ok", "correct", "confirm", "yeah"]:
            intent = "booking_confirmation"
        elif any(w in msg for w in ["price", "cost", "how much", "rate"]):
            intent = "pricing"
        elif any(w in msg for w in ["timing", "hour", "open", "close"]):
            intent = "business_hours"
        elif any(w in msg for w in ["where", "location", "address", "route"]):
            intent = "location"
        elif any(w in msg for w in ["manager", "human", "call", "speak"]):
            intent = "human_handoff"
            
        return {"intent": intent, "confidence": confidence}

    # 2. Call the real Gemini API
    try:
        from google import genai
        from google.genai import types
        
        client = genai.Client(api_key=api_key)
        
        # Build structured contents list incorporating chat history natively
        contents = []
        if history:
            current_role = None
            current_parts = []
            for msg in history:
                sender = msg.get("sender")
                content = msg.get("content")
                if not content:
                    continue
                role = "user" if sender == "customer" else "model"
                if role == current_role:
                    current_parts.append(content)
                else:
                    if current_role is not None:
                        contents.append(
                            types.Content(
                                role=current_role,
                                parts=[types.Part.from_text(text="\n".join(current_parts))]
                            )
                        )
                    current_role = role
                    current_parts = [content]
            if current_role is not None:
                contents.append(
                    types.Content(
                        role=current_role,
                        parts=[types.Part.from_text(text="\n".join(current_parts))]
                    )
                )

        if contents and contents[-1].role == "user":
            existing_text = contents[-1].parts[0].text
            contents[-1] = types.Content(
                role="user",
                parts=[types.Part.from_text(text=existing_text + "\n" + message_body)]
            )
        else:
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=message_body)]
                )
            )
            
        current_time_str = datetime.datetime.now().strftime("%A, %Y-%m-%d %H:%M")
        dynamic_intent_instruction = INTENT_SYSTEM_INSTRUCTION + f"\n\nToday's Date and Time: {current_time_str}"
        
        from retry_utils import execute_with_retry
        def call_gemini_intent():
            return client.models.generate_content(
                model='gemini-3.6-flash',
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=dynamic_intent_instruction,
                    response_mime_type="application/json",
                    response_schema=IntentClassification,
                )
            )
        response = execute_with_retry(call_gemini_intent)
        
        raw_text = response.text.strip() if response.text else ""
        try:
            validated = IntentClassification.model_validate_json(raw_text)
            logger.info("Gemini intent successfully validated.")
            return validated.model_dump()
        except Exception as validation_err:
            logger.error(f"Intent validation failed for raw response '{raw_text}': {validation_err}")
            raise validation_err
            
    except Exception as e:
        logger.error(f"Error classifying intent: {e}")
        # Return a safe fallback intent classification
        return {"intent": "unknown", "confidence": 0.0}
