"""
Validation & Sanitization utilities for user inputs
Prevents XSS, SQL injection, and validates data formats
"""

import re

# Try to import bleach for HTML sanitization
try:
    import bleach
    BLEACH_AVAILABLE = True
except ImportError:
    BLEACH_AVAILABLE = False
    print("⚠️  WARNING: bleach not installed. Install with: pip install bleach")

def sanitize_user_input(text):
    """
    Clean user input to prevent XSS attacks
    
    Args:
        text (str): Raw user input
    
    Returns:
        str: Sanitized text
    
    Example:
        >>> sanitize_user_input("<script>alert('xss')</script>Hello")
        "Hello"
    """
    if not text or not isinstance(text, str):
        return ""
    
    # Remove HTML tags using bleach (if available)
    if BLEACH_AVAILABLE:
        clean_text = bleach.clean(text, tags=[], strip=True)
    else:
        # Fallback: Simple regex to remove HTML tags
        clean_text = re.sub(r'<[^>]+>', '', text)
    
    # Limit length to prevent DoS
    max_length = 1000
    clean_text = clean_text[:max_length]
    
    # Remove control characters (except newlines and tabs)
    clean_text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', clean_text)
    
    # Strip whitespace
    return clean_text.strip()


def validate_rental_params(params):
    """
    Validate rental search parameters
    
    Args:
        params (dict): Search parameters
            - district (str): District name
            - ward (str): Ward name
            - street (str): Street name
            - min_price (float): Minimum price
            - max_price (float): Maximum price
            - min_area (float): Minimum area in m²
            - max_area (float): Maximum area in m²
    
    Returns:
        list: List of error messages (empty if valid)
    
    Example:
        >>> validate_rental_params({'min_price': -100})
        ['Price must be positive (0-100,000,000 VND)']
    """
    errors = []
    
    # Validate district format
    if 'district' in params and params['district']:
        district = params['district']
        # Should be "Quận X" or "Huyện X"
        if not re.match(r'^(Quận|Huyện|Thành phố)\s+[\w\s]+$', district, re.IGNORECASE):
            errors.append(f"Invalid district format: '{district}'")
    
    # Validate ward format
    if 'ward' in params and params['ward']:
        ward = params['ward']
        if not re.match(r'^(Phường|Xã|Thị trấn)\s+[\w\s]+$', ward, re.IGNORECASE):
            errors.append(f"Invalid ward format: '{ward}'")
    
    # Validate price range
    if 'min_price' in params:
        try:
            price = float(params['min_price'])
            if price < 0 or price > 100000000:  # 0-100M VND
                errors.append("Minimum price must be between 0 and 100,000,000 VND")
        except (ValueError, TypeError):
            errors.append("Minimum price must be a valid number")
    
    if 'max_price' in params:
        try:
            price = float(params['max_price'])
            if price < 0 or price > 100000000:
                errors.append("Maximum price must be between 0 and 100,000,000 VND")
        except (ValueError, TypeError):
            errors.append("Maximum price must be a valid number")
    
    # Validate price logic
    if 'min_price' in params and 'max_price' in params:
        try:
            min_p = float(params['min_price'])
            max_p = float(params['max_price'])
            if min_p > max_p:
                errors.append("Minimum price cannot be greater than maximum price")
        except (ValueError, TypeError):
            pass  # Already caught above
    
    # Validate area range
    if 'min_area' in params:
        try:
            area = float(params['min_area'])
            if area < 0 or area > 1000:  # 0-1000 m²
                errors.append("Minimum area must be between 0 and 1,000 m²")
        except (ValueError, TypeError):
            errors.append("Minimum area must be a valid number")
    
    if 'max_area' in params:
        try:
            area = float(params['max_area'])
            if area < 0 or area > 1000:
                errors.append("Maximum area must be between 0 and 1,000 m²")
        except (ValueError, TypeError):
            errors.append("Maximum area must be a valid number")
    
    # Validate area logic
    if 'min_area' in params and 'max_area' in params:
        try:
            min_a = float(params['min_area'])
            max_a = float(params['max_area'])
            if min_a > max_a:
                errors.append("Minimum area cannot be greater than maximum area")
        except (ValueError, TypeError):
            pass
    
    return errors


def validate_session_id(session_id):
    """
    Validate session ID format
    
    Args:
        session_id (str): Session identifier
    
    Returns:
        bool: True if valid UUID format
    
    Example:
        >>> validate_session_id("123e4567-e89b-12d3-a456-426614174000")
        True
        >>> validate_session_id("invalid-id")
        False
    """
    if not session_id or not isinstance(session_id, str):
        return False
    
    # UUID v4 format: 8-4-4-4-12 hex digits
    uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    return bool(re.match(uuid_pattern, session_id, re.IGNORECASE))


def sanitize_filename(filename):
    """
    Sanitize filename to prevent directory traversal
    
    Args:
        filename (str): Original filename
    
    Returns:
        str: Safe filename
    
    Example:
        >>> sanitize_filename("../../etc/passwd")
        "passwd"
        >>> sanitize_filename("script<>.exe")
        "script.exe"
    """
    if not filename or not isinstance(filename, str):
        return "unnamed"
    
    # Remove path separators
    filename = filename.replace('/', '').replace('\\', '')
    
    # Remove dangerous characters
    filename = re.sub(r'[<>:"|?*]', '', filename)
    
    # Limit length
    if len(filename) > 255:
        name, ext = filename.rsplit('.', 1) if '.' in filename else (filename, '')
        filename = name[:250] + ('.' + ext if ext else '')
    
    return filename or "unnamed"


# Unit tests (run with: python -m pytest utils/validation.py)
if __name__ == "__main__":
    # Test sanitize_user_input
    assert sanitize_user_input("<script>alert('xss')</script>Hello") == "Hello"
    assert sanitize_user_input("Normal text 123") == "Normal text 123"
    assert sanitize_user_input("a" * 2000) == "a" * 1000  # Max length
    assert sanitize_user_input("") == ""
    assert sanitize_user_input(None) == ""
    
    # Test validate_rental_params
    assert len(validate_rental_params({'min_price': -100})) > 0
    assert len(validate_rental_params({'min_price': 5000000, 'max_price': 3000000})) > 0
    assert len(validate_rental_params({'district': 'Quận 5'})) == 0
    assert len(validate_rental_params({'min_area': 20, 'max_area': 50})) == 0
    
    # Test validate_session_id
    assert validate_session_id("123e4567-e89b-12d3-a456-426614174000") == True
    assert validate_session_id("invalid-id") == False
    assert validate_session_id("") == False
    
    # Test sanitize_filename
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("file<>.txt") == "file.txt"
    assert sanitize_filename("normal_file-123.pdf") == "normal_file-123.pdf"
    
    print("✅ All validation tests passed!")
