import datetime
from typing import Optional, List, Dict, Any

# Standard salon service menu with matching aliases/keywords
SERVICES_MENU = {
    "Basic Haircut": ["haircut", "hair cut", "haircut men", "haircut women"],
    "Hair Wash & Blow Dry": ["blow dry", "blowdry", "hair wash", "blow-dry"],
    "Hair Coloring (Global/Root Touch-up)": ["coloring", "colouring", "hair color", "hair colour", "global color", "root touch-up", "root touchup"],
    "Premium Hair Spa": ["hair spa", "hairspa"],
    "Keratin Treatment": ["keratin"],
    "Smoothening / Straightening": ["straightening", "straighten", "smoothening", "smoothen"],
    "Clean-up (Hydrating/Detox)": ["cleanup", "clean up", "detox clean"],
    "Premium Gold Facial": ["gold facial", "facial"],
    "Charcoal Facial": ["charcoal facial", "charcoal"],
    "Tan Removal Pack": ["tan removal", "tan pack", "detan"],
    "Eyebrow Threading": ["eyebrow threading", "eyebrow", "eyebrows"],
    "Upper Lip Threading": ["upper lip"],
    "Full Arms Waxing (Rica)": ["full arms waxing", "arms waxing", "waxing arms"],
    "Full Legs Waxing (Rica)": ["full legs waxing", "legs waxing", "waxing legs"],
    "Underarms Waxing": ["underarms", "underarm waxing"],
    "Classic Manicure": ["manicure", "classic manicure"],
    "Classic Pedicure": ["pedicure", "classic pedicure"],
    "Mani-Pedi combo": ["mani-pedi", "manipedi", "combo"],
    "Gel Nail Polish": ["gel polish", "nail polish", "gel nail polish"],
    "Nail Art / Extensions": ["nail art", "extensions", "nail extensions"],
    "Party Makeup & Hair Styling": ["makeup", "party makeup", "hair styling"],
    "Bridal Makeup & Draping (Package)": ["bridal", "bridal makeup", "bridal package"]
}

def normalize_service(raw_service: str) -> Optional[str]:
    """
    Match raw user service strings against the business service menu.
    Returns the standard menu service name, or None if no match.
    """
    if not raw_service:
        return None
    s_clean = raw_service.lower().strip()
    
    # Direct match first
    for standard_name in SERVICES_MENU:
        if s_clean == standard_name.lower():
            return standard_name
            
    # Alias / Substring match
    for standard_name, aliases in SERVICES_MENU.items():
        for alias in aliases:
            if alias in s_clean:
                return standard_name
                
    return None

def parse_and_validate_datetime(raw_time: str) -> Optional[datetime.datetime]:
    """
    Parses relative ISO standard string formats 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD morning/evening'.
    - If morning is specified, defaults to 10:00 AM (opening).
    - If afternoon is specified, defaults to 2:00 PM.
    - If evening is specified, defaults to 6:00 PM.
    Verifies that the date/time is in the future and falls within business hours (10:00 AM to 8:00 PM).
    """
    if not raw_time:
        return None
        
    s_clean = raw_time.strip().lower()
    
    # Normalize times of day
    if "morning" in s_clean:
        date_part = s_clean.split()[0]
        s_clean = f"{date_part} 10:00"
    elif "evening" in s_clean:
        date_part = s_clean.split()[0]
        s_clean = f"{date_part} 18:00"
    elif "afternoon" in s_clean:
        date_part = s_clean.split()[0]
        s_clean = f"{date_part} 14:00"

    s_clean = s_clean.replace("t", " ")

    # Parse supported formats
    formats = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d"
    ]
    
    parsed_dt = None
    for fmt in formats:
        try:
            parsed_dt = datetime.datetime.strptime(s_clean, fmt)
            if fmt == "%Y-%m-%d":
                parsed_dt = parsed_dt.replace(hour=10, minute=0)
            break
        except ValueError:
            pass
            
    if not parsed_dt:
        return None
        
    # Check date is in the future (relative to local server time)
    now = datetime.datetime.now()
    if parsed_dt < now:
        return None
        
    # Check business hours: 10:00 AM to 8:00 PM
    if parsed_dt.hour < 10 or parsed_dt.hour >= 20:
        return None
        
    return parsed_dt
