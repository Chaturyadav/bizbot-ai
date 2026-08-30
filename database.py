import os
import sqlite3
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# Try to import supabase, but don't crash if it fails
try:
    from supabase import create_client, Client
except ImportError:
    Client = None

DB_FILE = "bizbot.db"

# Check if Supabase env variables are configured with actual keys
def is_supabase_configured() -> bool:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    return (
        url is not None 
        and url != "" 
        and url != "your_url_here" 
        and key is not None 
        and key != "" 
        and key != "your_key_here"
        and Client is not None
    )

# SQLite initialization
def init_sqlite_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Create leads table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT UNIQUE NOT NULL,
        name TEXT,
        conversation_state TEXT DEFAULT 'GREETING' NOT NULL,
        pending_service TEXT,
        pending_time TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Run migrations dynamically for existing databases
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN conversation_state TEXT DEFAULT 'GREETING' NOT NULL")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN pending_service TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN pending_time TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Create messages table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT NOT NULL,
        sender TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (phone_number) REFERENCES leads(phone_number)
    )
    """)
    
    # Create appointments table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS appointments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT NOT NULL,
        service TEXT NOT NULL,
        preferred_time TEXT NOT NULL,
        status TEXT DEFAULT 'confirmed' NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (phone_number) REFERENCES leads(phone_number)
    )
    """)

    # Create followups table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS followups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT NOT NULL,
        scheduled_for TIMESTAMP NOT NULL,
        status TEXT DEFAULT 'pending' NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (phone_number) REFERENCES leads(phone_number)
    )
    """)
    
    # Create processed_messages table for webhook idempotency
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS processed_messages (
        message_id TEXT PRIMARY KEY,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    conn.commit()
    conn.close()
    logger.info("SQLite database initialized (with followups and processed_messages support).")

# Initialize the Supabase Client if configured
supabase_client: Optional[Client] = None
if is_supabase_configured():
    try:
        supabase_client = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
        logger.info("Supabase client initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize Supabase client: {e}. Falling back to SQLite.")
        init_sqlite_db()
else:
    logger.info("Supabase not configured or client missing. Using SQLite.")
    init_sqlite_db()


def get_lead(phone_number: str) -> Optional[Dict[str, Any]]:
    """
    Fetch a lead by phone number.
    Returns a dictionary with lead info, or None.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").select("*").eq("phone_number", phone_number).execute()
            if response.data:
                return response.data[0]
            return None
        except Exception as e:
            logger.error(f"Supabase error in get_lead: {e}")
            return None
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE phone_number = ?", (phone_number,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return dict(row)
        return None


def create_lead(phone_number: str) -> Dict[str, Any]:
    """
    Create a new lead with a phone number.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").insert({"phone_number": phone_number}).execute()
            if response.data:
                return response.data[0]
            return {"phone_number": phone_number, "name": None}
        except Exception as e:
            logger.error(f"Supabase error in create_lead: {e}")
            return {"phone_number": phone_number, "name": None}
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO leads (phone_number) VALUES (?)", (phone_number,))
            conn.commit()
        except sqlite3.IntegrityError:
            # Already exists
            pass
        conn.close()
        return get_lead(phone_number)


def update_lead_name(phone_number: str, name: str) -> bool:
    """
    Update the lead's name.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").update({"name": name}).eq("phone_number", phone_number).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in update_lead_name: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE leads SET name = ? WHERE phone_number = ?", (name, phone_number))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def save_message(phone_number: str, sender: str, content: str):
    """
    Save a message (either sent by 'customer' or 'bot').
    """
    if supabase_client:
        try:
            supabase_client.table("messages").insert({
                "phone_number": phone_number,
                "sender": sender,
                "content": content
            }).execute()
        except Exception as e:
            logger.error(f"Supabase error in save_message: {e}")
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO messages (phone_number, sender, content) VALUES (?, ?, ?)",
            (phone_number, sender, content)
        )
        conn.commit()
        conn.close()


def get_chat_history(phone_number: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Retrieve message history for a lead, sorted oldest to newest.
    """
    if supabase_client:
        try:
            response = supabase_client.table("messages")\
                .select("*")\
                .eq("phone_number", phone_number)\
                .order("created_at", desc=True)\
                .limit(limit)\
                .execute()
            # Reverse so it's oldest to newest
            history = response.data or []
            history.reverse()
            return history
        except Exception as e:
            logger.error(f"Supabase error in get_chat_history: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # Fetch the most recent limit messages
        cursor.execute(
            "SELECT sender, content, created_at FROM messages WHERE phone_number = ? ORDER BY created_at DESC LIMIT ?",
            (phone_number, limit)
        )
        rows = cursor.fetchall()
        conn.close()
        # Convert to list of dicts and reverse
        history = [dict(row) for row in rows]
        history.reverse()
        return history


def create_appointment(phone_number: str, service: str, preferred_time: str, status: str = "confirmed") -> Dict[str, Any]:
    """
    Create a new appointment in SQLite or Supabase.
    """
    if supabase_client:
        try:
            response = supabase_client.table("appointments").insert({
                "phone_number": phone_number,
                "service": service,
                "preferred_time": preferred_time,
                "status": status
            }).execute()
            if response.data:
                return response.data[0]
            return {"phone_number": phone_number, "service": service, "preferred_time": preferred_time, "status": status}
        except Exception as e:
            logger.error(f"Supabase error in create_appointment: {e}")
            return {"phone_number": phone_number, "service": service, "preferred_time": preferred_time, "status": status}
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO appointments (phone_number, service, preferred_time, status) VALUES (?, ?, ?, ?)",
            (phone_number, service, preferred_time, status)
        )
        conn.commit()
        conn.close()
        return {
            "phone_number": phone_number,
            "service": service,
            "preferred_time": preferred_time,
            "status": status
        }


def get_lead_appointments(phone_number: str) -> List[Dict[str, Any]]:
    """
    Retrieve appointments for a lead.
    """
    if supabase_client:
        try:
            response = supabase_client.table("appointments")\
                .select("*")\
                .eq("phone_number", phone_number)\
                .order("created_at", desc=True)\
                .execute()
            return response.data or []
        except Exception as e:
            logger.error(f"Supabase error in get_lead_appointments: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM appointments WHERE phone_number = ? ORDER BY created_at DESC",
            (phone_number,)
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


def create_followup(phone_number: str, scheduled_for: str) -> Dict[str, Any]:
    """
    Create a scheduled follow-up.
    """
    if supabase_client:
        try:
            response = supabase_client.table("followups").insert({
                "phone_number": phone_number,
                "scheduled_for": scheduled_for,
                "status": "pending"
            }).execute()
            if response.data:
                return response.data[0]
            return {"phone_number": phone_number, "scheduled_for": scheduled_for, "status": "pending"}
        except Exception as e:
            logger.error(f"Supabase error in create_followup: {e}")
            return {"phone_number": phone_number, "scheduled_for": scheduled_for, "status": "pending"}
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO followups (phone_number, scheduled_for, status) VALUES (?, ?, ?)",
            (phone_number, scheduled_for, "pending")
        )
        conn.commit()
        conn.close()
        return {"phone_number": phone_number, "scheduled_for": scheduled_for, "status": "pending"}


def get_pending_followups() -> List[Dict[str, Any]]:
    """
    Retrieve follow-ups scheduled in the past that are still pending.
    """
    import datetime
    current_time = datetime.datetime.now().isoformat()
    if supabase_client:
        try:
            response = supabase_client.table("followups")\
                .select("*")\
                .eq("status", "pending")\
                .lte("scheduled_for", current_time)\
                .execute()
            return response.data or []
        except Exception as e:
            logger.error(f"Supabase error in get_pending_followups: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # Select pending followups where scheduled_for is before or equal to current_time.
        # Direct string comparison works perfectly for naive ISO8601 timestamps.
        cursor.execute(
            "SELECT * FROM followups WHERE status = 'pending' AND scheduled_for <= ?",
            (current_time,)
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


def get_all_followups() -> List[Dict[str, Any]]:
    """
    Retrieve all follow-ups sorted by creation date.
    """
    if supabase_client:
        try:
            response = supabase_client.table("followups").select("*").order("created_at", desc=True).execute()
            return response.data or []
        except Exception as e:
            logger.error(f"Supabase error in get_all_followups: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM followups ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


def get_last_message_time(phone_number: str) -> Optional[str]:
    """
    Retrieve the created_at timestamp of the last message sent or received by a lead.
    """
    if supabase_client:
        try:
            response = supabase_client.table("messages")\
                .select("created_at")\
                .eq("phone_number", phone_number)\
                .order("created_at", desc=True)\
                .limit(1)\
                .execute()
            if response.data:
                return response.data[0].get("created_at")
            return None
        except Exception as e:
            logger.error(f"Supabase error in get_last_message_time: {e}")
            return None
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT created_at FROM messages WHERE phone_number = ? ORDER BY created_at DESC LIMIT 1",
            (phone_number,)
        )
        row = cursor.fetchone()
        conn.close()
        if row:
            return row[0]
        return None


def update_followup_status(followup_id: int, status: str) -> bool:
    """
    Update status of a follow-up.
    """
    if supabase_client:
        try:
            response = supabase_client.table("followups").update({"status": status}).eq("id", followup_id).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in update_followup_status: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE followups SET status = ? WHERE id = ?", (status, followup_id))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def reschedule_followup(followup_id: int, new_scheduled_for: str) -> bool:
    """
    Reschedule a follow-up to a new time.
    """
    if supabase_client:
        try:
            response = supabase_client.table("followups").update({"scheduled_for": new_scheduled_for}).eq("id", followup_id).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in reschedule_followup: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE followups SET scheduled_for = ? WHERE id = ?", (new_scheduled_for, followup_id))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def get_all_leads() -> List[Dict[str, Any]]:
    """
    Retrieve all leads sorted by signup date.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").select("*").order("created_at", desc=True).execute()
            return response.data or []
        except Exception as e:
            logger.error(f"Supabase error in get_all_leads: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


def get_all_appointments() -> List[Dict[str, Any]]:
    """
    Retrieve all appointments sorted by booking date.
    """
    if supabase_client:
        try:
            response = supabase_client.table("appointments").select("*, leads(name)").order("created_at", desc=True).execute()
            data = []
            for item in (response.data or []):
                leads_info = item.get("leads")
                item["customer_name"] = leads_info.get("name") if leads_info else None
                data.append(item)
            return data
        except Exception as e:
            logger.error(f"Supabase error in get_all_appointments: {e}")
            return []
    else:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, l.name as customer_name 
            FROM appointments a 
            LEFT JOIN leads l ON a.phone_number = l.phone_number 
            ORDER BY a.created_at DESC
        """)
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]


def check_and_register_message(message_id: str) -> bool:
    """
    Check if a message_id has already been processed. If not, register it atomically.
    Returns True if this is a new message (successfully registered).
    Returns False if it has already been registered (or failed to register).
    """
    if not message_id:
        return True # If there's no message ID (shouldn't happen), bypass check to avoid blocking
        
    if supabase_client:
        try:
            response = supabase_client.table("processed_messages").insert({
                "message_id": message_id
            }).execute()
            # If no exception and data is inserted, it's successful
            return len(response.data) > 0
        except Exception as e:
            # Check if this is a unique key violation
            err_msg = str(e).lower()
            if "duplicate" in err_msg or "unique" in err_msg or "already exists" in err_msg or "409" in err_msg:
                logger.info(f"Duplicate message detected via Supabase: {message_id}")
            else:
                logger.error(f"Supabase error registering message {message_id}: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO processed_messages (message_id) VALUES (?)", (message_id,))
            conn.commit()
            conn.close()
            return True
        except sqlite3.IntegrityError:
            conn.close()
            logger.info(f"Duplicate message detected via SQLite: {message_id}")
            return False
        except Exception as e:
            conn.close()
            logger.error(f"SQLite error registering message {message_id}: {e}")
            return False


def get_conversation_state(phone_number: str) -> str:
    """
    Retrieve the current conversation state for a lead.
    Defaults to 'GREETING' if not set or lead doesn't exist.
    """
    lead = get_lead(phone_number)
    if lead:
        return lead.get("conversation_state") or "GREETING"
    return "GREETING"


def update_conversation_state(phone_number: str, state: str) -> bool:
    """
    Update the conversation state for a lead.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").update({"conversation_state": state}).eq("phone_number", phone_number).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in update_conversation_state: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE leads SET conversation_state = ? WHERE phone_number = ?", (state, phone_number))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def set_pending_booking(phone_number: str, service: str, time_str: str) -> bool:
    """
    Set pending booking details for a lead.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").update({
                "pending_service": service,
                "pending_time": time_str
            }).eq("phone_number", phone_number).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in set_pending_booking: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE leads SET pending_service = ?, pending_time = ? WHERE phone_number = ?", (service, time_str, phone_number))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def get_pending_booking(phone_number: str) -> tuple:
    """
    Get the pending booking details (service, time_str) for a lead.
    """
    lead = get_lead(phone_number)
    if lead:
        return lead.get("pending_service"), lead.get("pending_time")
    return None, None


def clear_pending_booking(phone_number: str) -> bool:
    """
    Clear pending booking details for a lead.
    """
    if supabase_client:
        try:
            response = supabase_client.table("leads").update({
                "pending_service": None,
                "pending_time": None
            }).eq("phone_number", phone_number).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in clear_pending_booking: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE leads SET pending_service = NULL, pending_time = NULL WHERE phone_number = ?", (phone_number,))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def cancel_appointment(appointment_id: int) -> bool:
    """
    Cancel an appointment by setting its status to 'cancelled'.
    """
    if supabase_client:
        try:
            response = supabase_client.table("appointments").update({"status": "cancelled"}).eq("id", appointment_id).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in cancel_appointment: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appointment_id,))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated


def reschedule_appointment(appointment_id: int, new_time: str) -> bool:
    """
    Reschedule an appointment by setting its preferred_time and setting status to 'confirmed'.
    """
    if supabase_client:
        try:
            response = supabase_client.table("appointments").update({
                "preferred_time": new_time,
                "status": "confirmed"
            }).eq("id", appointment_id).execute()
            return len(response.data) > 0
        except Exception as e:
            logger.error(f"Supabase error in reschedule_appointment: {e}")
            return False
    else:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE appointments SET preferred_time = ?, status = 'confirmed' WHERE id = ?", (new_time, appointment_id))
        conn.commit()
        updated = cursor.rowcount > 0
        conn.close()
        return updated
