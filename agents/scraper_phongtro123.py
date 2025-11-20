"""
Phongtro123.com Scraper - Working HTML parser (no zstd needed)
Uses regular requests library to bypass zstd compression issue
"""
import requests
from bs4 import BeautifulSoup
import re
from typing import List, Optional
import json
from dataclasses import dataclass
import unicodedata

@dataclass
class RentalListing:
    """Standardized rental listing structure"""
    title: str
    price: Optional[int]  # VND per month
    area: Optional[float]  # m²
    district: Optional[str]
    address: Optional[str]
    phone: Optional[str]
    listing_url: str
    photo_url: Optional[str]
    source: str = 'phongtro123'
    description: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None

class Phongtro123Scraper:
    """Scraper for Phongtro123.com using regular requests"""
    
    BASE_URL = 'https://phongtro123.com'
    
    # District slug mapping
    DISTRICT_SLUGS = {
        'Quận 1': 'quan-1',
        'Quận 2': 'quan-2',
        'Quận 3': 'quan-3',
        'Quận 4': 'quan-4',
        'Quận 5': 'quan-5',
        'Quận 6': 'quan-6',
        'Quận 7': 'quan-7',
        'Quận 8': 'quan-8',
        'Quận 9': 'quan-9',
        'Quận 10': 'quan-10',
        'Quận 11': 'quan-11',
        'Quận 12': 'quan-12',
        'Thủ Đức': 'thu-duc',
        'Gò Vấp': 'go-vap',
        'Bình Thạnh': 'binh-thanh',
        'Tân Bình': 'tan-binh',
        'Tân Phú': 'tan-phu',
        'Phú Nhuận': 'phu-nhuan',
        'Bình Tân': 'binh-tan',
        'Hóc Môn': 'hoc-mon',
        'Củ Chi': 'cu-chi',
        'Nhà Bè': 'nha-be',
        'Cần Giờ': 'can-gio'
    }
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate',  # Explicitly NO zstd
        })
    
    def search_rentals(
        self,
        district: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        min_area: Optional[float] = None,
        max_area: Optional[float] = None,
        max_pages: int = 3  # NEW: Support multiple pages
    ) -> List[RentalListing]:
        """
        Search for rental listings with pagination support
        
        Args:
            district: District filter (e.g., "Quận 12")
            min_price: Minimum price in VND
            max_price: Maximum price in VND
            min_area: Minimum area in m²
            max_area: Maximum area in m²
            max_pages: Number of pages to fetch (default: 3, ~60 listings)
        
        Returns:
            List of RentalListing objects
        """
        
        all_rentals = []
        
        # Fetch multiple pages
        for page_num in range(1, max_pages + 1):
            # Build URL with page number
            if district and district in self.DISTRICT_SLUGS:
                district_slug = self.DISTRICT_SLUGS[district]
                # FIXED URL: Old pattern /quan-huyen/{district} returns 410
                # New working pattern: Use search with query parameter
                url = f"{self.BASE_URL}/tim-kiem"
                # Add district to search query
                search_query = f"phòng trọ {district}"
            else:
                # Fallback: Search all HCM rentals
                url = f"{self.BASE_URL}/tim-kiem"
                search_query = "phòng trọ Hồ Chí Minh"
            
            # Add page parameter and search query
            params = {'q': search_query}
            if page_num > 1:
                params['page'] = page_num
            
            try:
                # Fetch page with search parameters
                response = self.session.get(url, params=params, timeout=10)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Find all listing items - try multiple selectors
                items = soup.select('[data-post-id]')
                
                if not items:
                    # Fallback: Try alternative selectors for new site structure
                    items = soup.select('[class*="post"]')
                
                if not items:
                    break  # No more results, stop early
                
                page_rentals = []
                
                for item in items:
                    try:
                        # Extract JSON-LD structured data - it's INSIDE the parent <li> tag
                        li_tag = item.find_parent('li')
                        script_tag = None
                        if li_tag:
                            script_tag = li_tag.find('script', {'type': 'application/ld+json'})
                        
                        if not script_tag:
                            continue
                        
                        if script_tag:
                            try:
                                data = json.loads(script_tag.string)
                            except json.JSONDecodeError:
                                continue
                            
                            # Extract title
                            title = data.get('name', '').strip()
                            if not title:
                                continue
                            
                            # Extract description
                            description = data.get('description', '').split(' - ')[0].strip()
                            
                            # Extract address
                            address_obj = data.get('address', {})
                            street = address_obj.get('streetAddress', '')
                            district_name = address_obj.get('addressLocality', '')
                            
                            # Extract district from streetAddress if addressLocality is just "Hồ Chí Minh"
                            parsed_district = None
                            if district_name and district_name.lower() in ['hồ chí minh', 'ho chi minh', 'tp.hcm']:
                                # Try to extract district from streetAddress
                                # Pattern: "..., Quận X, ..."
                                if street:
                                    district_match = re.search(r'[,\s]+(Quận|Huyện)\s+(\d{1,2}|[\w\s]+)[,\s]*', street, re.IGNORECASE)
                                    if district_match:
                                        parsed_district = f"{district_match.group(1)} {district_match.group(2)}".strip()
                                
                                # Fallback: extract from description
                                if not parsed_district:
                                    district_match = re.search(r'[,\s]+(Quận|Huyện)\s+(\d{1,2}|[\w\s]+)[,\s]*', description, re.IGNORECASE)
                                    if district_match:
                                        parsed_district = f"{district_match.group(1)} {district_match.group(2)}".strip()
                            else:
                                parsed_district = district_name
                            
                            # Extract price from priceRange
                            price_value = data.get('priceRange')
                            price = None
                            if price_value:
                                try:
                                    price = int(price_value)
                                except:
                                    price = self._parse_price(str(price_value))
                            
                            # Extract phone from JSON-LD (preferred) or button fallback
                            phone = data.get('telephone')
                            if not phone:
                                phone_button = item.select_one('button i.bi-telephone-fill')
                                if phone_button and phone_button.parent:
                                    phone_text = phone_button.parent.get_text(strip=True)
                                    phone_match = re.search(r'(\d{10,11})', phone_text)
                                    if phone_match:
                                        phone = phone_match.group(1)
                            
                            # Extract photo from JSON-LD (preferred) or img tag fallback
                            photo = data.get('image')
                            if not photo:
                                img_tag = item.select_one('img[data-src]')
                                if img_tag:
                                    photo = img_tag.get('data-src')
                            
                            # Extract listing URL from JSON-LD (preferred) or link tag fallback
                            listing_url = data.get('url', '')
                            if not listing_url:
                                link_tag = item.select_one('a[href]')
                                if link_tag:
                                    href = link_tag.get('href', '')
                                    if href.startswith('/'):
                                        listing_url = self.BASE_URL + href
                                    elif href.startswith('http'):
                                        listing_url = href
                            
                            # Extract area (if available in description)
                            area = self._extract_area(description)
                            
                            # Create listing
                            rental = RentalListing(
                                title=title,
                                price=price,
                                area=area,
                                district=self._normalize_text(parsed_district) if parsed_district else None,
                                address=street,
                                phone=phone,
                                listing_url=listing_url,
                                photo_url=photo,
                                description=description,
                                source='phongtro123'
                            )
                            
                            # Apply filters
                            if self._match_filters(rental, min_price, max_price, min_area, max_area, district):
                                page_rentals.append(rental)
                            
                    except Exception:
                        continue
                
                # Add page rentals to total
                all_rentals.extend(page_rentals)
                
                # Early stopping if page has very few results
                if len(items) < 5:
                    break
                
            except Exception:
                break  # Stop on error
        
        return all_rentals
    
    def _parse_price(self, price_text: str) -> Optional[int]:
        """Parse Vietnamese price text to integer VND"""
        if not price_text:
            return None
        
        text = price_text.lower().replace(',', '.').replace(' ', '')
        
        # Handle "triệu", "tr"
        if 'triệu' in text or 'tr' in text:
            match = re.search(r'(\d+\.?\d*)', text)
            if match:
                return int(float(match.group(1)) * 1_000_000)
        
        # Handle "nghìn", "k"
        if 'nghìn' in text or 'ngàn' in text or text.endswith('k'):
            match = re.search(r'(\d+\.?\d*)', text)
            if match:
                return int(float(match.group(1)) * 1_000)
        
        # Handle plain numbers
        match = re.search(r'(\d+)', text)
        if match:
            return int(match.group(1))
        
        return None
    
    def _extract_area(self, text: str) -> Optional[float]:
        """Extract area from description text"""
        if not text:
            return None
        
        # Look for patterns like "25m2", "30 m²", "35m²"
        match = re.search(r'(\d+\.?\d*)\s*m[²2]', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        
        return None
    
    def _normalize_text(self, text: str) -> str:
        """Normalize Unicode text (NFC)"""
        if not text:
            return ""
        return unicodedata.normalize('NFC', text.strip())
    
    def _match_filters(
        self,
        rental: RentalListing,
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        district: Optional[str]
    ) -> bool:
        """Check if rental matches all filters"""
        
        # District filter
        if district:
            normalized_filter = self._normalize_text(district)
            normalized_rental = self._normalize_text(rental.district or '')
            if normalized_filter not in normalized_rental and normalized_rental not in normalized_filter:
                return False
        
        # Price filters
        if rental.price:
            if min_price and rental.price < min_price:
                return False
            if max_price and rental.price > max_price:
                return False
        
        # Area filters
        if rental.area:
            if min_area and rental.area < min_area:
                return False
            if max_area and rental.area > max_area:
                return False
        
        return True


# Demo/Testing
if __name__ == '__main__':
    print("="*70)
    print("PHONGTRO123 SCRAPER - DEMO")
    print("="*70)
    
    scraper = Phongtro123Scraper()
    
    # Test 1: All HCM
    print("\n[TEST 1] All Ho Chi Minh City rentals (first page):")
    print("-"*70)
    rentals = scraper.search_rentals()
    print(f"\n✅ Found {len(rentals)} rentals")
    
    for i, r in enumerate(rentals[:3], 1):
        print(f"\n{i}. {r.title}")
        print(f"   💰 {r.price:,} VND/tháng" if r.price else "   💰 Giá: Thỏa thuận")
        print(f"   📐 {r.area} m²" if r.area else "   📐 Diện tích: N/A")
        print(f"   📍 {r.district or 'N/A'}")
        print(f"   📞 {r.phone or 'N/A'}")
    
    # Test 2: District filter
    print("\n"*2 + "="*70)
    print("[TEST 2] Quận 12 rentals only:")
    print("-"*70)
    rentals_q12 = scraper.search_rentals(district='Quận 12')
    print(f"\n✅ Found {len(rentals_q12)} rentals in Quận 12")
    
    for i, r in enumerate(rentals_q12[:3], 1):
        print(f"\n{i}. {r.title}")
        print(f"   💰 {r.price:,} VND" if r.price else "   💰 Thỏa thuận")
        print(f"   📍 {r.district}")
    
    # Test 3: Price filter
    print("\n"*2 + "="*70)
    print("[TEST 3] Rentals under 3 million VND:")
    print("-"*70)
    rentals_cheap = scraper.search_rentals(max_price=3_000_000)
    print(f"\n✅ Found {len(rentals_cheap)} rentals under 3 triệu")
    
    for i, r in enumerate(rentals_cheap[:3], 1):
        print(f"\n{i}. {r.title}")
        print(f"   💰 {r.price:,} VND" if r.price else "   💰 Thỏa thuận")
