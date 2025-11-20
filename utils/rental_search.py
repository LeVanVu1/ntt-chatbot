"""
Rental Search Module for Chatbot
Integrates with rental database to search for room listings
"""

import mysql.connector
import re
from typing import Dict, List, Optional, Tuple

class RentalSearcher:
    """Search rentals from database with smart filtering"""
    
    def __init__(self, host='localhost', database='ntt_student_support', user='root', password=''):
        """Initialize database connection"""
        self.config = {
            'host': host,
            'database': database,
            'user': user,
            'password': password,
            'charset': 'utf8mb4'
        }
    
    def detect_rental_intent(self, user_input: str) -> Tuple[bool, Dict]:
        """
        Detect if user wants to search for rentals
        Returns: (is_rental_query, extracted_params)
        """
        user_input_lower = user_input.lower()
        
        # Keywords for rental search
        rental_keywords = [
            'phòng trọ', 'phong tro', 'nhà trọ', 'nha tro',
            'cho thuê', 'cho thue', 'thuê phòng', 'thue phong',
            'tìm phòng', 'tim phong', 'tìm trọ', 'tim tro',
            'rental', 'room for rent'
        ]
        
        is_rental = any(keyword in user_input_lower for keyword in rental_keywords)
        
        if not is_rental:
            return False, {}
        
        # Extract parameters from query - IMPROVED with street/ward
        params = {
            'district': self._extract_district(user_input),
            'ward': self._extract_ward(user_input),
            'street': self._extract_street(user_input),
            'min_price': self._extract_price(user_input, 'min'),
            'max_price': self._extract_price(user_input, 'max'),
            'min_area': self._extract_area(user_input, 'min'),
            'max_area': self._extract_area(user_input, 'max'),
            'require_phone': self._check_require_phone(user_input),
            'require_verified': self._check_require_verified(user_input)
        }
        
        return True, params
    
    def _extract_district(self, text: str) -> Optional[str]:
        """
        Extract district from user query
        
        IMPROVEMENT: Flexible matching for Huyện - allow "quận bình chánh", "hóc môn", etc.
        """
        # Common district patterns (SORTED BY LENGTH - longest first to avoid partial matches)
        districts = [
            'Quận Bình Thạnh', 'Quận Tân Bình',
            'Quận Tân Phú', 'Quận Phú Nhuận', 'Quận Gò Vấp',
            'Quận Bình Tân', 'Huyện Bình Chánh',
            'Huyện Hóc Môn', 'Huyện Củ Chi', 'Huyện Nhà Bè',
            'Quận 10', 'Quận 11', 'Quận 12',  # TWO DIGITS FIRST!
            'Thủ Đức',
            'Quận 1', 'Quận 2', 'Quận 3', 'Quận 4', 'Quận 5', 
            'Quận 6', 'Quận 7', 'Quận 8', 'Quận 9'
        ]
        
        text_lower = text.lower()
        
        # Normalize text for matching (remove Vietnamese accents for fuzzy matching)
        text_normalized = text_lower
        
        # CRITICAL FIX: Check for Huyện names even if user says "quận" (common mistake)
        # "quận bình chánh" → "Huyện Bình Chánh"
        # "hóc môn" → "Huyện Hóc Môn"
        huyen_mappings = {
            'bình chánh': 'Huyện Bình Chánh',
            'binh chanh': 'Huyện Bình Chánh',
            'hóc môn': 'Huyện Hóc Môn',
            'hoc mon': 'Huyện Hóc Môn',
            'củ chi': 'Huyện Củ Chi',
            'cu chi': 'Huyện Củ Chi',
            'nhà bè': 'Huyện Nhà Bè',
            'nha be': 'Huyện Nhà Bè',
            'cần giờ': 'Huyện Cần Giờ',
            'can gio': 'Huyện Cần Giờ'
        }
        
        # IMPROVEMENT: Mapping for Quận names WITHOUT prefix
        # "bình thạnh" → "Quận Bình Thạnh" (user quên "quận")
        quan_mappings = {
            'bình thạnh': 'Quận Bình Thạnh',
            'binh thanh': 'Quận Bình Thạnh',
            'tân bình': 'Quận Tân Bình',
            'tan binh': 'Quận Tân Bình',
            'tân phú': 'Quận Tân Phú',
            'tan phu': 'Quận Tân Phú',
            'phú nhuận': 'Quận Phú Nhuận',
            'phu nhuan': 'Quận Phú Nhuận',
            'gò vấp': 'Quận Gò Vấp',
            'go vap': 'Quận Gò Vấp',
            'bình tân': 'Quận Bình Tân',
            'binh tan': 'Quận Bình Tân',
            'thủ đức': 'Thủ Đức',
            'thu duc': 'Thủ Đức'
        }
        
        # Check Huyện mappings first (more specific)
        for key, huyen in huyen_mappings.items():
            # Pattern: "quận bình chánh", "bình chánh", "huyện bình chánh"
            if key in text_lower:
                return huyen
        
        # Check Quận mappings (without prefix)
        for key, quan in quan_mappings.items():
            # Only match if NOT preceded by another district name
            # "bình thạnh" → OK
            # "quận bình thạnh" → Will be caught by exact match below
            if key in text_lower:
                return quan
        
        for district in districts:
            # Try exact match first with word boundary
            district_pattern = r'\b' + re.escape(district.lower()) + r'\b'
            if re.search(district_pattern, text_lower):
                return district
            
            # Try normalized match (without accents)
            district_norm = district.lower().replace('ă', 'a').replace('â', 'a')\
                                   .replace('đ', 'd').replace('ê', 'e')\
                                   .replace('ô', 'o').replace('ơ', 'o')\
                                   .replace('ư', 'u')
            norm_pattern = r'\b' + re.escape(district_norm) + r'\b'
            if re.search(norm_pattern, text_normalized):
                return district
        
        # Check for number patterns like "quận 7", "q7", "q.7", "quan 7", "quận 12"
        # FIXED: Use \d{1,2} to match 1-2 digits (for Quận 10, 11, 12)
        patterns = [
            r'qu[aậ]n\s*(\d{1,2})',
            r'q\.?\s*(\d{1,2})',
            r'district\s*(\d{1,2})'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                num = match.group(1)
                return f'Quận {num}'
        
        return None
    
    def _extract_ward(self, text: str) -> Optional[str]:
        """
        Extract ward/phường/xã from user query
        Examples: "Phường Tân Hưng", "P. Bình Trưng Đông"
        """
        text_lower = text.lower()
        
        # Patterns for ward
        patterns = [
            r'phường\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s|,|$)',
            r'phuong\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s|,|$)',
            r'p\.\s*([a-zA-ZÀ-ỹ\s]+?)(?:\s|,|$)',
            r'xã\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s|,|$)',
            r'xa\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s|,|$)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                ward_name = match.group(1).strip()
                # Capitalize properly
                return ' '.join(word.capitalize() for word in ward_name.split())
        
        return None
    
    def _extract_street(self, text: str) -> Optional[str]:
        """
        Extract street name from user query
        Examples: "đường Nguyễn Thị Thập", "Đ. Lê Văn Việt"
        """
        text_lower = text.lower()
        
        # Common street patterns - FIXED: stop at "có", "từ", etc.
        patterns = [
            r'đường\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s+quận|\s+q\.|\s+phường|\s+dưới|\s+trên|\s+giá|\s+có|\s+từ|\s+đến|,|$)',
            r'duong\s+([a-zA-ZÀ-ỹ\s]+?)(?:\s+quận|\s+q\.|\s+phường|\s+dưới|\s+trên|\s+giá|\s+có|\s+co|\s+từ|\s+tu|\s+đến|\s+den|,|$)',
            r'đ\.\s*([a-zA-ZÀ-ỹ\s]+?)(?:\s+quận|\s+q\.|\s+phường|\s+dưới|\s+trên|\s+giá|\s+có|\s+từ|,|$)',
            r'd\.\s*([a-zA-ZÀ-ỹ\s]+?)(?:\s+quận|\s+q\.|\s+phường|\s+dưới|\s+trên|\s+giá|\s+có|\s+co|\s+từ|\s+tu|,|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                street_name = match.group(1).strip()
                # Capitalize properly
                return ' '.join(word.capitalize() for word in street_name.split())
        
        # Check for specific common streets in HCMC
        common_streets = [
            'Nguyễn Thị Thập', 'Nguyễn Văn Linh', 'Võ Văn Kiệt', 
            'Điện Biên Phủ', 'Lê Văn Việt', 'Xa Lộ Hà Nội',
            'Hoàng Diệu', 'Tôn Đức Thắng', 'Trần Hưng Đạo',
            'Lê Duẩn', 'Cách Mạng Tháng Tám', 'Lý Thường Kiệt'
        ]
        
        for street in common_streets:
            if street.lower() in text_lower:
                return street
        
        return None
    
    def _check_require_phone(self, text: str) -> bool:
        """Check if user requires phone number"""
        text_lower = text.lower()
        keywords = ['có điện thoại', 'co dien thoai', 'có sđt', 'co sdt', 
                   'có số điện thoại', 'phone', 'contact']
        return any(kw in text_lower for kw in keywords)
    
    def _check_require_verified(self, text: str) -> bool:
        """Check if user requires verified listings only"""
        text_lower = text.lower()
        keywords = ['đã xác minh', 'da xac minh', 'verified', 'chính chủ', 'chinh chu']
        return any(kw in text_lower for kw in keywords)
    
    def _extract_price(self, text: str, price_type: str) -> Optional[int]:
        """
        Extract min/max price from query
        
        CRITICAL FIX: "giá X triệu" means EXACT price (±0.5M range), not MAX!
        """
        text_lower = text.lower()
        
        # Normalize Vietnamese accents for matching
        text_norm = text_lower.replace('ư', 'u').replace('ớ', 'o').replace('ị', 'i')
        
        # CHECK FOR EXACT PRICE PATTERN FIRST (highest priority)
        # "giá 3 triệu" → min=2.5M, max=3.5M (±0.5M tolerance)
        exact_patterns = [
            r'giá\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu)',
            r'gia\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu)',
            r'khoảng\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu)',
            r'khoang\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu)'
        ]
        
        for pattern in exact_patterns:
            match = re.search(pattern, text_norm)
            if match:
                # EXACT price detected → return range
                price_str = match.group(1).replace(',', '').replace('.', '')
                exact_price = int(price_str) * 1_000_000
                
                # Return min/max with ±0.5M tolerance
                if price_type == 'min':
                    return int(exact_price - 500_000)  # -0.5M
                else:  # max
                    return int(exact_price + 500_000)  # +0.5M
        
        # If not exact price, check for range patterns
        if price_type == 'min':
            patterns = [
                # NEW: Handle "2 triệu 5" format (2.5 million)
                r'từ\s*(\d+)\s*triệu\s*(\d+)',  # "từ 2 triệu 5"
                r'tu\s*(\d+)\s*trieu\s*(\d+)',  # "tu 2 trieu 5"
                # Original patterns
                r'từ\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'tu\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'trên\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'tren\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'>\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)'
            ]
        else:  # max
            patterns = [
                # NEW: Handle "5 triệu" or "đến 5 triệu"
                r'đến\s*(\d+)\s*triệu\s*(\d+)',  # "đến 5 triệu 5"
                r'den\s*(\d+)\s*trieu\s*(\d+)',  # "den 5 trieu 5"
                # Original patterns
                r'đến\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'den\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'dưới\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'duoi\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)',
                r'<\s*(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr|trieu|million)'
            ]
        
        for pattern in patterns:
            match = re.search(pattern, text_norm)
            if match:
                # Check if pattern has 2 groups (e.g., "2 triệu 5")
                if len(match.groups()) == 2:
                    # Combine: "2 triệu 5" → 2.5 million
                    millions = int(match.group(1))
                    hundreds_thousands = int(match.group(2))
                    return millions * 1_000_000 + hundreds_thousands * 100_000
                else:
                    # Single group: normal processing
                    price_str = match.group(1).replace(',', '').replace('.', '')
                    return int(price_str) * 1_000_000
        
        return None
    
    def _extract_area(self, text: str, area_type: str) -> Optional[int]:
        """
        Extract min/max area from query
        
        CRITICAL FIX: Add pattern for "diện tích 40 m2" (exact area without từ/đến)
        """
        text_lower = text.lower()
        
        if area_type == 'min':
            patterns = [
                r'từ\s*(\d+)\s*m',
                r'trên\s*(\d+)\s*m',
                r'>\s*(\d+)\s*m'
            ]
        else:  # max
            patterns = [
                r'đến\s*(\d+)\s*m',
                r'dưới\s*(\d+)\s*m',
                r'<\s*(\d+)\s*m',
                # CRITICAL FIX: Match "diện tích 40 m2" (exact area)
                r'diện\s*tích\s*(\d+)\s*m',  # "diện tích 40 m2"
                r'dien\s*tich\s*(\d+)\s*m',  # "dien tich 40 m2"
                r'dt\s*(\d+)\s*m',  # "dt 40 m2" (abbreviation)
            ]
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                return int(match.group(1))
        
        return None
    
    def search_rentals(self, params: Dict, limit: int = 5, exclude_ids: List[int] = None) -> List[Dict]:
        """
        Search rentals from database with STRICT validation
        Returns list of VALID rental dictionaries only
        
        CRITICAL FIX: If user specifies district but it doesn't exist in DB,
        return empty list instead of all rentals
        
        Args:
            params: Search parameters (district, price, etc.)
            limit: Maximum results to return
            exclude_ids: List of rental IDs to exclude (for "tìm thêm" pagination)
        """
        # RETRY LOGIC: Try connecting to MySQL up to 3 times
        max_retries = 3
        conn = None
        
        for attempt in range(max_retries):
            try:
                conn = mysql.connector.connect(**self.config)
                break  # Connection successful
            except mysql.connector.Error as e:
                if attempt < max_retries - 1:
                    import time
                    print(f"⚠️ MySQL connection failed (attempt {attempt + 1}/{max_retries}): {e}")
                    time.sleep(1)  # Wait 1 second before retry
                    continue
                else:
                    # Last attempt failed
                    print(f"❌ MySQL connection failed after {max_retries} attempts: {e}")
                    raise  # Re-raise exception to be caught by outer try-except
        
        if not conn:
            raise Exception("Failed to connect to MySQL database")
        
        try:
            conn = mysql.connector.connect(**self.config)
            cursor = conn.cursor(dictionary=True)
            
            # CRITICAL FIX: Check if user specified district but we can't find it
            # This prevents returning ALL rentals when searching for non-existent districts
            if params.get('district'):
                # First, verify this district exists in database
                check_query = "SELECT COUNT(*) as count FROM rentals WHERE district = %s AND status = 'available'"
                cursor.execute(check_query, (params['district'],))
                district_exists = cursor.fetchone()['count'] > 0
                
                if not district_exists:
                    # District specified but doesn't exist in DB → return empty
                    cursor.close()
                    conn.close()
                    return []
            
            # Build query with strict validation
            query = """
                SELECT * FROM rentals 
                WHERE status = 'available'
                AND price IS NOT NULL 
                AND price > 0
                AND address IS NOT NULL 
                AND address != ''
            """
            query_params = []
            
            # District filter (EXACT match)
            if params.get('district'):
                query += " AND district = %s"
                query_params.append(params['district'])
            
            # Ward filter (EXACT match)
            if params.get('ward'):
                query += " AND ward LIKE %s"
                query_params.append(f"%{params['ward']}%")
            
            # Street filter (PARTIAL match in address)
            if params.get('street'):
                query += " AND address LIKE %s"
                query_params.append(f"%{params['street']}%")
            
            # Price filters (EXACT range)
            if params.get('min_price'):
                query += " AND price >= %s"
                query_params.append(params['min_price'])
            
            if params.get('max_price'):
                query += " AND price <= %s"
                query_params.append(params['max_price'])
            
            # Area filters (EXACT range)
            if params.get('min_area'):
                query += " AND area >= %s"
                query_params.append(params['min_area'])
            
            if params.get('max_area'):
                query += " AND area <= %s"
                query_params.append(params['max_area'])
            
            # Phone requirement (MUST have valid phone)
            if params.get('require_phone'):
                query += " AND phone IS NOT NULL AND phone != ''"
            
            # Verified requirement
            if params.get('require_verified'):
                query += " AND verified = TRUE"
            
            # PAGINATION: Exclude already-shown rental IDs
            if exclude_ids:
                placeholders = ','.join(['%s'] * len(exclude_ids))
                query += f" AND id NOT IN ({placeholders})"
                query_params.extend(exclude_ids)
            
            # Sort by newest first (không có verified column nên dùng scraped_at)
            query += " ORDER BY scraped_at DESC LIMIT %s"
            query_params.append(limit)
            
            cursor.execute(query, query_params)
            results = cursor.fetchall()
            
            # POST-PROCESSING: Validate each result
            validated_results = []
            for rental in results:
                # Skip if missing critical fields
                if not rental.get('price') or rental['price'] <= 0:
                    continue
                if not rental.get('address') or rental['address'].strip() == '':
                    continue
                if not rental.get('district'):
                    continue
                
                # Validate Google Maps coordinates
                if rental.get('latitude') and rental.get('longitude'):
                    # Has valid coordinates
                    rental['has_maps'] = True
                else:
                    # Try to generate from address
                    rental['has_maps'] = False
                
                # Validate phone format (10-11 digits)
                if rental.get('phone'):
                    phone_clean = re.sub(r'[^\d]', '', rental['phone'])
                    if len(phone_clean) >= 10 and len(phone_clean) <= 11:
                        rental['phone_valid'] = True
                    else:
                        rental['phone_valid'] = False
                else:
                    rental['phone_valid'] = False
                
                # Parse amenities if JSON
                if rental.get('amenities'):
                    try:
                        import json
                        rental['amenities_list'] = json.loads(rental['amenities'])
                    except:
                        rental['amenities_list'] = []
                else:
                    rental['amenities_list'] = []
                
                validated_results.append(rental)
            
            cursor.close()
            conn.close()
            
            return validated_results
        
        except Exception as e:
            print(f"Error searching rentals: {e}")
            return []
    
    def format_rental_response(self, rentals: List[Dict], user_query: str) -> str:
        """
        Format rental results as clean, organized markdown
        Following document format: Simple card layout with essential info
        """
        if not rentals:
            return "❌ **Không tìm thấy phòng trọ phù hợp**\n\n" \
                   "💡 **Gợi ý:**\n" \
                   "• Thử mở rộng khu vực tìm kiếm (thêm quận lân cận)\n" \
                   "• Tăng khoảng giá hoặc diện tích\n" \
                   "• Bỏ các yêu cầu về số điện thoại/xác minh"
        
        # Header with count
        response = f"🏠 **KẾT QUẢ TÌM KIẾM PHÒNG TRỌ TP.HCM**\n\n"
        response += f"✅ Tìm thấy **{len(rentals)} phòng trọ** phù hợp với yêu cầu của bạn\n\n"
        response += "---\n\n"
        
        for i, rental in enumerate(rentals, 1):
            # Format price
            price = f"{rental['price']:,.0f}đ" if rental['price'] < 1_000_000_000 else f"{rental['price']/1_000_000_000:.1f} tỷ"
            
            # Build compact card format (theo document)
            response += f"### 🏠 {i}. {rental['title']}\n\n"
            
            # Price (highlight)
            response += f"� **Giá:** {price}/tháng\n"
            
            # Address (full detail)
            response += f"� **Địa chỉ:** {rental['address']}\n"
            
            # Area (if available)
            if rental.get('area') and rental['area'] > 0:
                response += f"📐 **Diện tích:** {rental['area']}m²\n"
            
            # Phone (if available)
            if rental.get('contact_phone'):
                response += f"📞 **Liên hệ:** {rental['contact_phone']}\n"
            
            # Google Maps link (always include)
            if rental.get('latitude') and rental.get('longitude'):
                maps_url = f"https://www.google.com/maps?q={rental['latitude']},{rental['longitude']}"
                response += f"🗺️ [**Xem bản đồ**]({maps_url})\n"
            else:
                # Fallback: search by address
                import urllib.parse
                address_encoded = urllib.parse.quote(f"{rental['address']}, TP.HCM")
                maps_url = f"https://www.google.com/maps/search/?api=1&query={address_encoded}"
                response += f"🗺️ [**Tìm trên bản đồ**]({maps_url})\n"
            
            response += "\n---\n\n"
        
        # Footer summary
        response += "📊 **THỐNG KÊ:**\n"
        
        # Price range
        prices = [r['price'] for r in rentals if r.get('price') and r['price'] > 0]
        if prices:
            min_price = min(prices)
            max_price = max(prices)
            min_str = f"{min_price:,.0f}đ" if min_price < 1_000_000_000 else f"{min_price/1_000_000_000:.1f} tỷ"
            max_str = f"{max_price:,.0f}đ" if max_price < 1_000_000_000 else f"{max_price/1_000_000_000:.1f} tỷ"
            response += f"• Giá từ {min_str} đến {max_str}\n"
        
        # Area range
        areas = [r['area'] for r in rentals if r.get('area') and r['area'] > 0]
        if areas:
            response += f"• Diện tích từ {min(areas):.0f}m² đến {max(areas):.0f}m²\n"
        
        # Phone availability
        phone_count = sum(1 for r in rentals if r.get('contact_phone'))
        if phone_count > 0:
            response += f"• {phone_count}/{len(rentals)} kết quả có số điện thoại\n"
        
        response += "\n💡 **Lưu ý:** Click vào link bản đồ để xem vị trí chính xác!\n"
        response += "• Sử dụng link **Xem bản đồ** để kiểm tra vị trí chính xác\n"
        response += "• Liên hệ trực tiếp với chủ nhà qua số điện thoại\n"
        response += "• Luôn xác minh thông tin và xem phòng trực tiếp trước khi đặt cọc\n\n"
        
        # Add search refinement suggestions
        response += "🔍 **Tìm kiếm chính xác hơn?** Thử:\n"
        response += "• 'Tìm phòng trọ Quận 7 đường Nguyễn Thị Thập dưới 5 triệu'\n"
        response += "• 'Phòng trọ Phường Tân Hưng có điện thoại từ 3-5 triệu'\n"
        response += "• 'Cho thuê phòng Bình Thạnh đã xác minh trên 30m²'\n"
        
        return response


def format_rental_response_multisource(rentals: List[Dict], user_query: str) -> str:
    """
    PHASE 6: Format multi-source rental results
    Enhanced version with source tracking and live data indicators
    
    Args:
        rentals: List of rental dicts (from AgentTro RentalListing)
        user_query: Original user search query
    
    Returns:
        Formatted markdown string for chatbot
    """
    if not rentals:
        return "❌ **Không tìm thấy phòng trọ phù hợp**\n\n" \
               "💡 **Gợi ý:**\n" \
               "• Thử mở rộng khu vực tìm kiếm (thêm quận lân cận)\n" \
               "• Tăng khoảng giá (ví dụ: từ 2-7 triệu thay vì 2-4 triệu)\n" \
               "• Tìm kiếm theo phường/đường cụ thể\n" \
               "• Gõ 'tìm thêm' để xem thêm kết quả\n\n" \
               "🔄 **Dữ liệu LIVE** được cập nhật từ Alonhadat.com.vn và Phongtro123.com"
    
    # Count sources
    source_counts = {}
    for r in rentals:
        source = r.get('source', 'unknown')
        source_counts[source] = source_counts.get(source, 0) + 1
    
    # Header with source info
    response = f"🏠 **KẾT QUẢ TÌM KIẾM PHÒNG TRỌ TP.HCM** 🔄 LIVE\n\n"
    response += f"✅ Tìm thấy **{len(rentals)} phòng trọ** từ "
    
    # Display sources
    sources_str = ", ".join([f"{src.upper()}: {cnt}" for src, cnt in source_counts.items()])
    response += f"({sources_str})\n\n"
    response += "---\n\n"
    
    # Display each rental
    for i, rental in enumerate(rentals, 1):
        # Format price
        price = rental['price']
        if price >= 1_000_000_000:
            price_str = f"{price/1_000_000_000:.1f} tỷ"
        elif price >= 1_000_000:
            price_str = f"{price/1_000_000:.1f} triệu"
        else:
            price_str = f"{price:,.0f}đ"
        
        # Source emoji
        source_emoji = {
            'alonhadat': '🏘️',
            'phongtro123': '🏠',
            'chotot': '🛒',
            'muaban': '🏪'
        }.get(rental.get('source', '').lower(), '📍')
        
        # Build card
        response += f"### {source_emoji} {i}. {rental['title']}\n\n"
        
        # Price (highlight)
        response += f"💰 **Giá:** {price_str}/tháng\n"
        
        # Address
        response += f"📍 **Địa chỉ:** {rental['address']}\n"
        
        # Area (if available)
        if rental.get('area') and rental['area'] > 0:
            response += f"📐 **Diện tích:** {rental['area']:.0f}m²\n"
        
        # Phone (if available)
        if rental.get('contact_phone'):
            response += f"📞 **Liên hệ:** {rental['contact_phone']}\n"
        
        # Source link
        if rental.get('listing_url'):
            source_name = rental.get('source', 'nguồn').upper()
            response += f"🔗 [**Xem chi tiết trên {source_name}**]({rental['listing_url']})\n"
        
        # Google Maps link
        if rental.get('latitude') and rental.get('longitude'):
            maps_url = f"https://www.google.com/maps?q={rental['latitude']},{rental['longitude']}"
            response += f"🗺️ [**Xem bản đồ**]({maps_url})\n"
        else:
            # Fallback: search by address
            import urllib.parse
            address_encoded = urllib.parse.quote(f"{rental['address']}, TP.HCM")
            maps_url = f"https://www.google.com/maps/search/?api=1&query={address_encoded}"
            response += f"🗺️ [**Tìm trên bản đồ**]({maps_url})\n"
        
        response += "\n---\n\n"
    
    # Footer statistics
    response += "📊 **THỐNG KÊ:**\n"
    
    # Price range
    prices = [r['price'] for r in rentals if r.get('price') and r['price'] > 0]
    if prices:
        min_p = min(prices)
        max_p = max(prices)
        min_str = f"{min_p/1_000_000:.1f} triệu" if min_p >= 1_000_000 else f"{min_p:,.0f}đ"
        max_str = f"{max_p/1_000_000:.1f} triệu" if max_p >= 1_000_000 else f"{max_p:,.0f}đ"
        response += f"• Giá từ {min_str} đến {max_str}\n"
    
    # Area range
    areas = [r['area'] for r in rentals if r.get('area') and r['area'] > 0]
    if areas:
        response += f"• Diện tích từ {min(areas):.0f}m² đến {max(areas):.0f}m²\n"
    
    # Phone availability
    phone_count = sum(1 for r in rentals if r.get('contact_phone'))
    response += f"• {phone_count}/{len(rentals)} kết quả có số điện thoại\n"
    
    # Source breakdown
    response += f"• Nguồn: {sources_str}\n"
    
    response += "\n💡 **Hướng dẫn:**\n"
    response += "• Click **Xem chi tiết** để xem tin đầy đủ trên website nguồn\n"
    response += "• Click **Xem bản đồ** để kiểm tra vị trí chính xác\n"
    response += "• Liên hệ trực tiếp qua số điện thoại\n"
    response += "• Luôn xác minh thông tin và xem phòng trực tiếp!\n\n"
    
    # Pagination hint
    response += "🔄 **Muốn xem thêm?** Gõ '**tìm thêm**' để tải thêm kết quả\n\n"
    
    # Live data indicator
    from datetime import datetime
    now = datetime.now().strftime("%H:%M %d/%m/%Y")
    response += f"⏰ Dữ liệu cập nhật lúc: {now}\n"
    response += "📡 Nguồn: Alonhadat.com.vn + Phongtro123.com (cào dữ liệu LIVE)\n"
    
    return response


# Global instance
rental_searcher = None

def initialize_rental_search():
    """Initialize rental searcher"""
    global rental_searcher
    try:
        rental_searcher = RentalSearcher()
        return True
    except Exception as e:
        print(f"Failed to initialize rental searcher: {e}")
        return False

def search_rentals_for_chatbot(user_input: str, exclude_ids: List[int] = None, session_id: str = None) -> Optional[tuple]:
    """
    PHASE 6+: Multi-source scraping with pagination support
    
    Main function to be called from chatbot
    Supports "tìm thêm" (load more) with session context
    
    Args:
        user_input: User's search query
        exclude_ids: DEPRECATED - kept for backward compatibility
        session_id: Session ID for tracking search context (REQUIRED for pagination)
    
    Returns:
        tuple: (formatted_response_string, list_of_rental_urls) or None
    """
    # 🚨 CRITICAL DEBUG: Log function call
    print(f"\n{'='*80}", flush=True)
    print(f"🔥 RENTAL SEARCH CALLED", flush=True)
    print(f"   Query: {user_input}", flush=True)
    print(f"   Session ID: {session_id}", flush=True)
    print(f"{'='*80}\n", flush=True)
    
    import asyncio
    from agents.agent_tro import AgentTro
    from utils.session_context import (
        session_manager, 
        detect_load_more_intent, 
        RentalSearchContext
    )
    
    # Initialize searcher for intent detection (keep existing logic)
    global rental_searcher
    if not rental_searcher:
        if not initialize_rental_search():
            return None
    
        # Check if this is a "load more" request
    is_load_more = detect_load_more_intent(user_input)
    
    # DEBUG: Log session info
    print(f"\n{'='*60}")
    print(f"🔍 SEARCH REQUEST")
    print(f"{'='*60}")
    print(f"Query: '{user_input}'")
    print(f"Session ID: {session_id}")
    print(f"Is load more: {is_load_more}")
    
    # CRITICAL DEBUG: Check context BEFORE deciding
    if session_id:
        existing_context = session_manager.get_context(session_id)
        if existing_context:
            print(f"📋 EXISTING CONTEXT FOUND:")
            print(f"   District: {existing_context.district}")
            print(f"   Price: {existing_context.min_price} - {existing_context.max_price}")
            print(f"   Shown URLs: {len(existing_context.shown_urls)} rentals")
            print(f"   Last query: '{existing_context.last_query}'")
        else:
            print(f"⚠️ NO EXISTING CONTEXT for session {session_id}")
    
    print(f"{'='*60}\n")
    
    if is_load_more:
        # User wants more results → retrieve previous search context
        if not session_id:
            return ("⚠️ Không thể tải thêm kết quả (không có session ID)", [])
        
        context = session_manager.get_context(session_id)
        
        if not context or not context.has_search_params():
            return ("⚠️ Vui lòng tìm kiếm phòng trước khi gõ 'tìm thêm'", [])
        
        # Use previous search params
        is_rental = True
        params = {
            'district': context.district,
            'min_price': context.min_price,
            'max_price': context.max_price,
            'min_area': context.min_area,
            'max_area': context.max_area,
            'ward': context.ward,
            'street': context.street
        }
        
        print(f"🔄 Load more request for session {session_id}")
        print(f"   Previous params: {params}")
        print(f"   Already shown: {len(context.shown_urls)} rentals")
        
    else:
        # New search → detect intent
        is_rental, params = rental_searcher.detect_rental_intent(user_input)
        
        if not is_rental:
            return None
        
        # Clear previous context for new search
        if session_id:
            session_manager.clear_context(session_id)
    
    # PHASE 6+: Multi-source scraping with deduplication
    try:
        # Initialize AgentTro (no LLM needed for scraping)
        agent = AgentTro(use_llm=False)
        
        # Extract parameters from intent detection
        district = params.get('district')
        min_price = params.get('min_price')
        max_price = params.get('max_price')
        min_area = params.get('min_area')
        max_area = params.get('max_area')
        
        # Get already-shown URLs for deduplication
        # CRITICAL FIX: Always check context, not just for "load more"
        shown_urls = []
        if session_id:
            context = session_manager.get_context(session_id)
            if context:
                shown_urls = context.shown_urls if context.shown_urls else []
                print(f"📋 Retrieved context: {len(shown_urls)} URLs already shown")
                print(f"   Context district: {context.district}")
                print(f"   Context shown_urls: {shown_urls[:2] if shown_urls else []}...")
            else:
                print(f"⚠️ No context found for session {session_id} (new session)")
        
        print(f"🔍 Scraping with params: district={district}, price={min_price}-{max_price}")
        print(f"   Excluding {len(shown_urls)} already-shown rentals")
        
        # Run async scraping (3 sources: Phongtro123 + Alonhadat + Thuephongtro)
        # INCREASED LIMIT: Scrape 50-100 phòng để đảm bảo đủ kết quả sau deduplication
        # Lý do: Mỗi lần "tìm thêm" hiển thị 5 phòng → Cần buffer lớn
        limit = 100 if is_load_more else 50
        
        print(f"   Scraping limit: {limit} phòng từ tất cả nguồn", flush=True)
        
        search_results = asyncio.run(
            agent.search_rentals(
                district=district,
                min_price=min_price,
                max_price=max_price,
                min_area=min_area,
                max_area=max_area,
                limit=limit  # TĂNG GẤP ĐÔI để có nhiều phòng hơn
            )
        )
        
        # Check if search was successful
        if not search_results.get('success'):
            error_msg = search_results.get('error', {}).get('message', 'Unknown error')
            raise Exception(f"Search failed: {error_msg}")
        
        # Extract rentals list from search results dict
        # Structure: {"success": True, "data": {"rentals": [...], "total": N, "sources": {...}}}
        data = search_results.get('data', {})
        rentals_raw = data.get('rentals', [])
        
        print(f"📥 Scraped {len(rentals_raw)} raw rentals from sources")
        
        # Convert RentalListing dicts to chatbot-compatible format
        # FILTER OUT already-shown rentals by URL
        rentals_dict = []
        new_urls = []
        duplicates_found = 0
        
        # DEBUG: ALWAYS log shown_urls (not just is_load_more)
        print(f"🔍 DEBUG DEDUPLICATION:", flush=True)
        print(f"   shown_urls count: {len(shown_urls)}", flush=True)
        if shown_urls:
            print(f"   First 2 shown URLs:", flush=True)
            print(f"   - {shown_urls[0]}", flush=True)
            if len(shown_urls) > 1:
                print(f"   - {shown_urls[1]}", flush=True)
        
        for rental in rentals_raw:
            rental_url = rental['listing_url']
            
            # DEBUG: Print EVERY URL being checked
            print(f"   Checking: {rental_url[:80]}", flush=True)
            
            # Skip if URL already shown (deduplication)
            if rental_url in shown_urls:
                duplicates_found += 1
                print(f"   ⚠️ DUPLICATE FOUND! Skipping: {rental['title'][:50]}", flush=True)
                continue
            else:
                print(f"   ✅ NEW rental: {rental['title'][:50]}", flush=True)
            
            # Generate unique ID from URL hash
            rental_id = hash(rental_url) % (10 ** 8)  # 8-digit ID
            
            # Convert to dict with chatbot-compatible schema
            rentals_dict.append({
                'id': rental_id,
                'title': rental['title'],
                'price': rental['price'],
                'area': rental.get('area'),
                'district': rental['district'],
                'address': rental['address'],
                'contact_phone': rental.get('phone'),  # Match chatbot format
                'latitude': rental.get('latitude'),
                'longitude': rental.get('longitude'),
                'source': rental['source'],  # NEW: Track source
                'listing_url': rental_url  # NEW: Original URL
            })
            
            # Track new URL
            new_urls.append(rental_url)
        
        print(f"✅ After deduplication: {len(rentals_dict)} new rentals", flush=True)
        if duplicates_found > 0:
            print(f"⚠️ Skipped {duplicates_found} duplicates", flush=True)
        
        # Check if no new rentals found (all duplicates)
        if len(rentals_dict) == 0 and is_load_more:
            return (
                "📭 **ĐÃ XEM HẾT CÁC KẾT QUẢ ĐANG CÓ**\n\n"
                f"✅ Bạn đã xem tất cả **{len(shown_urls)} phòng trọ** từ kết quả scraping hiện tại.\n\n"
                "� **Các trang web phòng trọ cập nhật liên tục!**\n"
                "Hãy thử:\n"
                "• **Đợi 5-10 phút** rồi tìm lại (có thể có tin mới)\n"
                "• **Tìm kiếm mới** với điều kiện khác (quận khác, giá khác, diện tích khác)\n"
                "• **Mở rộng khu vực**: Thử các quận lân cận (Tân Bình, Tân Phú, Gò Vấp)\n"
                "• **Điều chỉnh giá**: Nới rộng khoảng giá để có thêm lựa chọn\n\n"
                "💡 **Lưu ý:** Scraper chỉ lấy được số lượng giới hạn từ các website trong mỗi lần cào. "
                "Nếu muốn nhiều hơn, hãy thử tìm kiếm lại sau hoặc truy cập trực tiếp các website nguồn!",
                []
            )
        
        # Limit to 5 results for cleaner chatbot response
        rentals_to_show = rentals_dict[:5]
        new_urls_shown = new_urls[:5]
        
        # DEBUG: Log what we're returning
        print(f"📤 RETURNING TO USER:")
        print(f"   Showing {len(rentals_to_show)} rentals")
        print(f"   URLs: {new_urls_shown[:2] if new_urls_shown else []}...")
        print(f"   Total new_urls before slice: {len(new_urls)}")
        
        # Save search context for future "tìm thêm" requests
        if session_id:
            existing_context = session_manager.get_context(session_id)
            
            # Check if this is same search (same district + price range)
            is_same_search = (
                existing_context and
                existing_context.district == district and
                existing_context.min_price == min_price and
                existing_context.max_price == max_price
            )
            
            if is_same_search:
                # UPDATE existing context (whether is_load_more or not)
                print(f"💾 UPDATING context for session {session_id} (same search params)", flush=True)
                print(f"   Current shown URLs: {len(existing_context.shown_urls)}", flush=True)
                print(f"   Adding {len(new_urls_shown)} new URLs", flush=True)
                session_manager.update_shown_urls(session_id, new_urls_shown)
                updated_context = session_manager.get_context(session_id)
                print(f"   Total URLs now: {len(updated_context.shown_urls) if updated_context else 0}", flush=True)
            else:
                # Create NEW context (different search params)
                print(f"💾 CREATING NEW context for session {session_id} (different search)", flush=True)
                if existing_context:
                    print(f"   Old: {existing_context.district}, {existing_context.min_price}-{existing_context.max_price}", flush=True)
                print(f"   New: {district}, {min_price}-{max_price}", flush=True)
                context = RentalSearchContext(
                    district=district,
                    min_price=min_price,
                    max_price=max_price,
                    min_area=min_area,
                    max_area=max_area,
                    ward=params.get('ward'),
                    street=params.get('street'),
                    shown_urls=new_urls_shown,
                    last_query=user_input
                )
                session_manager.set_context(session_id, context)
            
            print(f"💾 Saved context for session {session_id}")
            print(f"   Total shown: {len(session_manager.get_shown_urls(session_id))} rentals")
        
        # Extract rental URLs for tracking (return URLs instead of IDs)
        rental_urls = new_urls_shown
        
        # Format response with multi-source info
        formatted_response = format_rental_response_multisource(rentals_to_show, user_input)
        
        # Add "load more" hint if there are more results available
        if len(rentals_dict) > 5:
            remaining = len(rentals_dict) - 5
            formatted_response += f"\n\n🔄 **Còn {remaining} phòng khác chưa hiển thị!**\n"
            formatted_response += "Gõ '**tìm thêm**' hoặc '**xem thêm**' để xem tiếp\n"
        
        return (formatted_response, rental_urls)
        
    except Exception as e:
        print(f"❌ Error in multi-source search: {e}")
        import traceback
        traceback.print_exc()
        
        # Fallback: Return error message
        error_msg = "❌ **LỖI TÌM KIẾM**\n\n" \
                   f"Không thể tìm kiếm phòng trọ từ nguồn trực tuyến.\n\n" \
                   f"**Chi tiết lỗi:** {str(e)}\n\n" \
                   "💡 **Gợi ý:** Thử lại sau vài phút hoặc kiểm tra kết nối mạng."
        return (error_msg, [])
