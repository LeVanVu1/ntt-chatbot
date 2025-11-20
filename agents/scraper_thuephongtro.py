#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Thuephongtro.com Scraper
Real-time scraping for rental listings in Ho Chi Minh City

Website: https://thuephongtro.com
Structure: <article class="property-item"> tags
"""

import asyncio
import aiohttp
import re
import logging
from typing import List, Optional, Dict
from dataclasses import dataclass
from datetime import datetime
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

@dataclass
class RentalListing:
    """Rental listing data model"""
    title: str
    price: int  # VND
    area: Optional[float]  # m²
    district: str
    address: str
    phone: Optional[str] = None
    contact_name: Optional[str] = None
    description: Optional[str] = None
    listing_url: str = ""
    photo_url: Optional[str] = None
    source: str = "thuephongtro"
    scraped_at: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class ThuephongtroScraper:
    """
    Scraper for thuephongtro.com
    
    URL Structure:
    - Homepage: https://thuephongtro.com/
    - District pages: https://thuephongtro.com/cho-thue-phong-tro-{district-slug}
    
    HTML Structure:
    <article class="property-item">
        <a href="/listing-url">
            <figure class="thumb">
                <img src="photo_url" />
            </figure>
            <aside class="post-aside">
                <h4 class="title">Title</h4>
                <div class="post-price">Price</div>
                <div class="post-address">Address</div>
                <div class="post-area">Area</div>
            </aside>
        </a>
    </article>
    """
    
    BASE_URL = "https://thuephongtro.com"  # Homepage has listings
    
    # District slug mapping (Quận → URL slug)
    DISTRICT_SLUGS = {
        "Quận 1": "quan-1",
        "Quận 2": "quan-2",
        "Quận 3": "quan-3",
        "Quận 4": "quan-4",
        "Quận 5": "quan-5",
        "Quận 6": "quan-6",
        "Quận 7": "quan-7",
        "Quận 8": "quan-8",
        "Quận 9": "quan-9",
        "Quận 10": "quan-10",
        "Quận 11": "quan-11",
        "Quận 12": "quan-12",
        "Quận Bình Thạnh": "quan-binh-thanh",
        "Quận Tân Bình": "quan-tan-binh",
        "Quận Tân Phú": "quan-tan-phu",
        "Quận Phú Nhuận": "quan-phu-nhuan",
        "Quận Gò Vấp": "quan-go-vap",
        "Quận Bình Tân": "quan-binh-tan",
        "Thủ Đức": "thu-duc",
        "Huyện Bình Chánh": "huyen-binh-chanh",
        "Huyện Hóc Môn": "huyen-hoc-mon",
        "Huyện Củ Chi": "huyen-cu-chi",
        "Huyện Nhà Bè": "huyen-nha-be",
        "Huyện Cần Giờ": "huyen-can-gio"
    }
    
    def __init__(self):
        self.session = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
                    'Referer': 'https://thuephongtro.com/'
                }
            )
        return self.session
    
    async def close(self):
        """Close aiohttp session"""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def _build_url(self, district: Optional[str] = None) -> str:
        """
        Build search URL for thuephongtro.com
        
        URL Pattern: /cho-thue-phong-tro-{slug}
        
        Examples:
        - quan-1 → https://thuephongtro.com/cho-thue-phong-tro-quan-1
        - quan-2 → https://thuephongtro.com/cho-thue-phong-tro-quan-2
        - binh-tan → https://thuephongtro.com/cho-thue-phong-tro-binh-tan
        
        Returns:
            Full URL for the district page (or general page if no district)
        """
        if not district:
            # Return general page (all HCM)
            return f"{self.BASE_URL}/cho-thue-phong-tro"
        
        # Get district slug
        slug = self.DISTRICT_SLUGS.get(district)
        if not slug:
            logger.warning(f"No slug found for district: {district}, using general page")
            return f"{self.BASE_URL}/cho-thue-phong-tro"
        
        # Build URL: /cho-thue-phong-tro-{slug}
        return f"{self.BASE_URL}/cho-thue-phong-tro-{slug}"
    
    def _extract_price(self, price_text: str) -> Optional[int]:
        """
        Extract price from text
        
        Examples:
        - "2.5 triệu/tháng" → 2_500_000
        - "3tr5/tháng" → 3_500_000
        - "Thỏa thuận" → None
        """
        if not price_text:
            return None
        
        price_text = price_text.lower().strip()
        
        # Skip negotiable prices
        if any(kw in price_text for kw in ['thỏa thuận', 'thoả thuận', 'liên hệ']):
            return None
        
        # Pattern 1: "2.5 triệu" → 2,500,000
        match = re.search(r'(\d+(?:[,\.]\d+)?)\s*(?:triệu|tr)', price_text)
        if match:
            price_str = match.group(1).replace(',', '.').replace('.', '')
            # If has decimal: "2.5" → "25" (need to handle carefully)
            if '.' in match.group(1) or ',' in match.group(1):
                # Split by decimal
                parts = re.split(r'[,\.]', match.group(1))
                if len(parts) == 2:
                    millions = int(parts[0])
                    hundreds = int(parts[1]) if parts[1] else 0
                    # "2.5" → 2 triệu 500 nghìn
                    return millions * 1_000_000 + hundreds * 100_000
            else:
                # No decimal: "3 triệu" → 3,000,000
                return int(price_str) * 1_000_000
        
        return None
    
    def _extract_area(self, area_text: str) -> Optional[float]:
        """
        Extract area from text
        
        Examples:
        - "30m²" → 30.0
        - "25 m2" → 25.0
        - "40m2" → 40.0
        """
        if not area_text:
            return None
        
        # Pattern: digits before m² or m2
        match = re.search(r'(\d+(?:[,\.]\d+)?)\s*m', area_text.lower())
        if match:
            area_str = match.group(1).replace(',', '.')
            return float(area_str)
        
        return None
    
    def _normalize_district(self, district_text: str) -> str:
        """
        Normalize district name from various formats
        
        Examples:
        - "Quận 1, TP.HCM" → "Quận 1"
        - "Bình Thạnh" → "Quận Bình Thạnh"
        - "Q.12" → "Quận 12"
        """
        if not district_text:
            return "Unknown"
        
        district_text = district_text.strip()
        
        # Remove "TP.HCM" suffix
        district_text = re.sub(r',?\s*tp\.?\s*h(ồ|o)\s*chí\s*minh.*', '', district_text, flags=re.IGNORECASE)
        district_text = re.sub(r',?\s*hcm.*', '', district_text, flags=re.IGNORECASE)
        
        # Pattern: "Q.12" → "Quận 12"
        match = re.search(r'q\.?\s*(\d+)', district_text, re.IGNORECASE)
        if match:
            return f"Quận {match.group(1)}"
        
        # Pattern: "Bình Thạnh" → "Quận Bình Thạnh"
        if not district_text.lower().startswith(('quận', 'huyện', 'thủ')):
            # Check if it's a known district name
            for full_name in self.DISTRICT_SLUGS.keys():
                if district_text.lower() in full_name.lower():
                    return full_name
        
        return district_text.strip()
    
    async def _fetch_detail_address(self, listing_url: str) -> Optional[str]:
        """
        Fetch full address from detail page
        
        Args:
            listing_url: URL of the detail page
            
        Returns:
            Full address string or None if failed
        """
        try:
            # Create NEW session for each fetch (avoid session reuse issues)
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'vi-VN,vi;q=0.9',
            }
            
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.get(listing_url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status != 200:
                        return None
                    
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Try multiple selectors for address
                    # Pattern 1: Look for "Địa chỉ:" label followed by text
                    address_labels = soup.find_all(['strong', 'b', 'span', 'p'])
                    for label in address_labels:
                        label_text = label.get_text(strip=True).lower()
                        if 'địa chỉ' in label_text or 'vị trí' in label_text:
                            # Get next sibling or parent's text
                            parent = label.parent
                            if parent:
                                # Get all text and clean up
                                full_text = parent.get_text(separator=' ', strip=True)
                                # Remove "Địa chỉ:" or "Vị trí:" prefix
                                full_text = re.sub(r'^(địa\s*chỉ|vị\s*trí)\s*:?\s*', '', full_text, flags=re.IGNORECASE)
                                # Clean unwanted text (price, area, dates, etc.)
                                full_text = self._clean_address(full_text)
                                # Check if valid address (contains district or street)
                                if full_text and len(full_text) > 15:
                                    logger.debug(f"Found address via label: {full_text[:50]}...")
                                    return full_text
                    
                    # Pattern 2: <h2 class="address"> or similar
                    address_heading = soup.find(['h2', 'h3'], class_=lambda c: c and 'address' in str(c).lower())
                    if address_heading:
                        full_address = address_heading.get_text(strip=True)
                        full_address = self._clean_address(full_address)
                        if full_address and len(full_address) > 15:
                            logger.debug(f"Found address via heading: {full_address[:50]}...")
                            return full_address
                    
                    # Pattern 3: meta property="og:street-address"
                    meta_address = soup.find('meta', property='og:street-address')
                    if meta_address and meta_address.get('content'):
                        cleaned = self._clean_address(meta_address.get('content'))
                        if cleaned and len(cleaned) > 15:
                            logger.debug(f"Found address via meta: {cleaned[:50]}...")
                            return cleaned
                    
                    return None
                
        except Exception as e:
            logger.debug(f"Failed to fetch detail address from {listing_url}: {e}")
            return None
    
    def _clean_address(self, address: str) -> str:
        """
        Clean address string by removing unwanted text
        
        Args:
            address: Raw address text
            
        Returns:
            Cleaned address string
        """
        if not address:
            return ""
        
        # Remove "Xem bản đồ" and everything after it
        address = re.split(r'\s*Xem\s+bản\s+đồ', address, flags=re.IGNORECASE)[0]
        
        # Remove price patterns (e.g., "2 Triệu/tháng", "1.5 triệu")
        address = re.sub(r'\d+(?:[,\.]\d+)?\s*(?:triệu|tr|trđ|nghìn|ngàn|k)[/\s]*(?:tháng|th)?', '', address, flags=re.IGNORECASE)
        
        # Remove area patterns (e.g., "20 m²", "14.47m2")
        address = re.sub(r'\d+(?:[,\.]\d+)?\s*m[²2]?', '', address, flags=re.IGNORECASE)
        
        # Remove listing IDs (e.g., "171359", "169395")
        address = re.sub(r'\b\d{6}\b', '', address)
        
        # Remove dates (e.g., "08/10/2025", "29-08-2025")
        address = re.sub(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b', '', address)
        
        # Remove multiple spaces and trim
        address = re.sub(r'\s+', ' ', address).strip()
        
        return address

    
    def _parse_article(self, article) -> Optional[RentalListing]:
        """
        Parse <article> tag to extract rental info
        
        Returns:
            RentalListing or None if parsing failed
        """
        try:
            # Find link (contains all info)
            link = article.find('a', href=True)
            if not link:
                return None
            
            listing_url = link.get('href', '')
            if not listing_url.startswith('http'):
                listing_url = self.BASE_URL + listing_url
            
            # Title (from <h3 class="title"> NOT h4)
            title_elem = article.find('h3', class_='title')
            title = title_elem.get_text(strip=True) if title_elem else ""
            
            if not title or len(title) < 10:
                return None
            
            # Price (from <span class="price">)
            price_elem = article.find('span', class_='price')
            price_text = price_elem.get_text(strip=True) if price_elem else ""
            price = self._extract_price(price_text)
            
            if not price or price <= 0:
                return None  # Skip listings without valid price
            
            # Area (from <span class="feature-item"> containing "ic-expand")
            area = None
            area_elem = article.find('span', class_='feature-item')
            if area_elem:
                area_text = area_elem.get_text(strip=True)
                area = self._extract_area(area_text)
            else:
                # Try to find in title or other text
                all_text = article.get_text()
                area = self._extract_area(all_text)
            
            # Address (from <div class="post-address">)
            address_elem = article.find('div', class_='post-address')
            address = address_elem.get_text(strip=True) if address_elem else ""
            
            if not address:
                address = "TP.HCM"  # Default
            
            # Extract district from address
            district = "Unknown"
            for dist_name in self.DISTRICT_SLUGS.keys():
                if dist_name.lower() in address.lower():
                    district = dist_name
                    break
            
            # If not found, try to extract from address text
            if district == "Unknown":
                district = self._normalize_district(address.split(',')[0] if ',' in address else address)
            
            # Photo URL
            photo_elem = article.find('img', src=True)
            photo_url = photo_elem.get('src', '') if photo_elem else None
            if photo_url and not photo_url.startswith('http'):
                photo_url = self.BASE_URL + photo_url if photo_url.startswith('/') else None
            
            # Create listing
            return RentalListing(
                title=title,
                price=price,
                area=area,
                district=district,
                address=address,
                listing_url=listing_url,
                photo_url=photo_url,
                source="thuephongtro",
                scraped_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            logger.debug(f"Failed to parse article: {e}")
            return None
    
    async def scrape(self, district: Optional[str] = None, limit: int = 20) -> List[RentalListing]:
        """
        Scrape rental listings for a district
        
        Args:
            district: District name (e.g., "Quận 1") or None for homepage
            limit: Maximum number of listings to return
        
        Returns:
            List of RentalListing objects
        """
        # PAGINATION: Scrape multiple pages để tăng số lượng
        # Thuephongtro có pagination: /page/2/, /page/3/...
        pages_to_scrape = max(1, min(4, (limit // 10) + 1))  # Max 4 pages
        
        all_rentals = []
        
        try:
            session = await self._get_session()
            
            for page in range(1, pages_to_scrape + 1):
                # Build URL with pagination
                base_url = self._build_url(district)  # Use _build_url for both cases
                
                if page == 1:
                    url = base_url
                else:
                    # Add page suffix
                    if base_url.endswith('/'):
                        url = f"{base_url}page/{page}/"
                    else:
                        url = f"{base_url}/page/{page}/"
                
                logger.info(f"🔗 Thuephongtro Page {page}: {url}")
                
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status != 200:
                        logger.warning(f"Thuephongtro Page {page} returned status {response.status}")
                        continue  # Try next page
                    
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Find all <article> tags - class is "post-item" NOT "property-item"
                    articles = soup.find_all('article', class_='post-item')
                    
                    logger.info(f"📥 Thuephongtro Page {page}: found {len(articles)} article tags")
                    
                    # FALLBACK: If district page has no results, try homepage (only for first page)
                    if not articles and district and page == 1:
                        logger.info(f"⚠️ No results for {district}, trying homepage...")
                        homepage_url = self.BASE_URL
                        
                        async with session.get(homepage_url, timeout=aiohttp.ClientTimeout(total=10)) as homepage_response:
                            if homepage_response.status == 200:
                                homepage_html = await homepage_response.text()
                                homepage_soup = BeautifulSoup(homepage_html, 'html.parser')
                                articles = homepage_soup.find_all('article', class_='post-item')
                                logger.info(f"📥 Thuephongtro homepage: found {len(articles)} article tags")
                                
                                # Filter by district in title/address
                                if district and articles:
                                    filtered_articles = []
                                    for article in articles:
                                        article_text = article.get_text().lower()
                                        if district.lower() in article_text:
                                            filtered_articles.append(article)
                                    articles = filtered_articles
                                    logger.info(f"🔍 Filtered to {len(articles)} articles matching '{district}'")
                    
                    if not articles:
                        logger.warning(f"No articles found on Page {page}")
                        if page == 1:
                            # If first page empty, stop pagination
                            break
                        continue
                    
                    # Parse articles
                    for article in articles:
                        listing = self._parse_article(article)
                        if listing:
                            all_rentals.append(listing)
                            
                            if len(all_rentals) >= limit:
                                break  # Reached limit
                    
                    # If reached limit, stop pagination
                    if len(all_rentals) >= limit:
                        break
                    
                    # Anti-bot delay between pages
                    if page < pages_to_scrape:
                        await asyncio.sleep(1.0)
            
            # FETCH FULL ADDRESSES from detail pages (parallel)
            logger.info(f"📍 Fetching full addresses for {len(all_rentals)} listings...")
            address_tasks = [
                self._fetch_detail_address(rental.listing_url) 
                for rental in all_rentals
            ]
            
            # Execute with timeout (max 15s total)
            try:
                full_addresses = await asyncio.wait_for(
                    asyncio.gather(*address_tasks, return_exceptions=True),
                    timeout=15.0
                )
                
                # Update addresses
                updated_count = 0
                for i, full_address in enumerate(full_addresses):
                    if full_address and isinstance(full_address, str) and len(full_address) > 15:
                        all_rentals[i].address = full_address
                        updated_count += 1
                
                logger.info(f"✅ Updated {updated_count}/{len(all_rentals)} addresses with full details")
                
            except asyncio.TimeoutError:
                logger.warning("⚠️ Address fetch timeout (15s), keeping original addresses")
            except Exception as e:
                logger.warning(f"⚠️ Address fetch error: {e}")
            
            logger.info(f"✅ Thuephongtro: {len(all_rentals)} valid listings after parsing")
            
            return all_rentals
                
        except asyncio.TimeoutError:
            logger.error("Thuephongtro scrape timeout")
            return []
        except Exception as e:
            logger.error(f"Thuephongtro scrape error: {e}")
            return []


# Test function
async def test_scraper():
    """Test thuephongtro scraper"""
    scraper = ThuephongtroScraper()
    
    try:
        print("=" * 60)
        print("TESTING THUEPHONGTRO SCRAPER")
        print("=" * 60)
        
        # Test 1: Quận 1
        print("\nTest 1: Quận 1")
        rentals = await scraper.scrape(district="Quận 1", limit=5)
        print(f"✅ Found {len(rentals)} rentals")
        for i, rental in enumerate(rentals[:3], 1):
            print(f"\n{i}. {rental.title}")
            print(f"   Price: {rental.price:,}đ")
            print(f"   Area: {rental.area}m²" if rental.area else "   Area: N/A")
            print(f"   District: {rental.district}")
            print(f"   URL: {rental.listing_url}")
        
        # Test 2: Homepage (no district)
        print("\n" + "=" * 60)
        print("Test 2: Homepage (featured listings)")
        rentals = await scraper.scrape(district=None, limit=5)
        print(f"✅ Found {len(rentals)} rentals")
        for i, rental in enumerate(rentals[:3], 1):
            print(f"\n{i}. {rental.title}")
            print(f"   Price: {rental.price:,}đ")
            print(f"   District: {rental.district}")
        
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(test_scraper())
