import os
import requests
import logging
import config

logger = logging.getLogger(__name__)

def send_whatsapp_message(to_phone: str, message_text: str) -> bool:
    """
    Sends a WhatsApp message using Meta's Cloud API.
    
    Args:
        to_phone (str): The recipient's phone number (e.g. '+919999988888' or '919999988888')
        message_text (str): The message text body
        
    Returns:
        bool: True if sent successfully (or successfully mocked), False otherwise.
    """
    access_token = config.META_ACCESS_TOKEN
    phone_number_id = config.META_PHONE_NUMBER_ID
    
    # Standardize recipient phone number (remove "+", "whatsapp:", and any whitespace)
    clean_phone = to_phone.replace("whatsapp:", "").replace("+", "").strip()
    
    # Check if keys are set or placeholders
    is_mock = (
        not access_token 
        or access_token == "your_key_here" 
        or not phone_number_id 
        or phone_number_id == "your_key_here"
    )
    
    if is_mock:
        logger.info(f"[META MESSAGE MOCKED]\nTo: {clean_phone}\nMessage: {message_text}")
        return True
        
    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_phone,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": message_text
        }
    }
    
    def make_post_request():
        res = requests.post(url, headers=headers, json=payload, timeout=10)
        if res.status_code == 200:
            return res
        elif res.status_code >= 500:
            raise RuntimeError(f"Transient HTTP {res.status_code} server error: {res.text}")
        else:
            raise ValueError(f"Permanent HTTP {res.status_code} client error: {res.text}")

    try:
        from retry_utils import execute_with_retry
        execute_with_retry(make_post_request)
        return True
    except Exception as e:
        logger.error(f"Failed to communicate with Meta API for {clean_phone} after retries: {e}")
        return False
