#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AGENT TRỌ - Real-time Multi-Source Rental Scraper
LLM-powered extraction & normalization (GPT-4-turbo / Claude 3.5 Sonnet)

Triết lý: 
- Mỗi lần user hỏi → Scrape real-time từ 4 nguồn
- NO DATABASE storage
- In-memory processing only
- LLM extract & normalize data
"""

import asyncio
import aiohttp
import hashlib
import logging
import re
import time
import unicodedata  # For Unicode normalization
import random
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,  # Changed back to INFO
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import working Phongtro123 scraper
try:
    from agents.scraper_phongtro123 import Phongtro123Scraper, RentalListing as Phongtro123Listing
    PHONGTRO123_AVAILABLE = True
except ImportError:
    try:
        from scraper_phongtro123 import Phongtro123Scraper, RentalListing as Phongtro123Listing
        PHONGTRO123_AVAILABLE = True
    except ImportError:
        PHONGTRO123_AVAILABLE = False
        logger.warning("Phongtro123Scraper not available")

# Import Thuephongtro scraper
try:
    from agents.scraper_thuephongtro import ThuephongtroScraper
    THUEPHONGTRO_AVAILABLE = True
except ImportError:
    try:
        from scraper_thuephongtro import ThuephongtroScraper
        THUEPHONGTRO_AVAILABLE = True
    except ImportError:
        THUEPHONGTRO_AVAILABLE = False
        logger.warning("ThuephongtroScraper not available")

# HTML parsing
try:
    from bs4 import BeautifulSoup
    BEAUTIFULSOUP_AVAILABLE = True
except ImportError:
    BeautifulSoup = None
    BEAUTIFULSOUP_AVAILABLE = False
    logger.warning("BeautifulSoup not installed, some scrapers will be disabled")

# Optional imports for future LLM integration
try:
    from openai import AsyncOpenAI
except ImportError:
    AsyncOpenAI = None

# Use importlib to perform a runtime import so static analyzers that cannot resolve
# the 'anthropic' package won't flag an unresolved import at module import time.
try:
    import importlib
    anthropic = importlib.import_module('anthropic')
except Exception:
    anthropic = None

try:
    import redis
    RedisType = redis.Redis
except ImportError:
    redis = None
    RedisType = None


@dataclass
class RentalListing:
    """Chuẩn hóa schema cho rental listing"""
    
    # Core fields
    title: str
    price: int  # VND
    area: Optional[float]  # m²
    district: str
    address: str
    
    # Contact
    phone: Optional[str] = None
    contact_name: Optional[str] = None
    
    # Details
    description: Optional[str] = None
    listing_url: str = ""
    photo_url: Optional[str] = None
    
    # Metadata
    source: str = ""  # chotot, batdongsan, muaban, phongtro123
    scraped_at: str = ""
    
    # Geocoding (optional, from Google Maps)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    formatted_address: Optional[str] = None  # Google Maps formatted address
    maps_url: Optional[str] = None
    distance_km: Optional[float] = None  # Distance from user location (when filtered)
    
    def to_dict(self) -> Dict:
        """Convert to dict for JSON serialization"""
        return asdict(self)
    
    def generate_hash(self) -> str:
        """
        Generate unique hash for deduplication
        
        Strategy: Use listing_url if available (most accurate)
        Fallback: title + price + district
        """
        if self.listing_url:
            # URL is the most unique identifier
            return hashlib.md5(self.listing_url.encode()).hexdigest()
        else:
            # Fallback to title + price + district
            normalized_title = ' '.join(self.title.lower().split())
            unique_str = f"{normalized_title}|{self.price}|{self.district}"
            return hashlib.md5(unique_str.encode()).hexdigest()


class AgentTro:
    """
    Agent Trọ - Real-time Rental Scraper
    
    Features:
    - Multi-source concurrent scraping (4 sources)
    - LLM-powered data extraction & normalization
    - Google Maps geocoding (cached in Redis)
    - In-memory deduplication
    - NO persistent database storage
    """
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        google_maps_api_key: Optional[str] = None,
        redis_client = None,  # Type hint removed for compatibility
        use_llm: bool = False  # Set True để enable LLM extraction
    ):
        """
        Initialize Agent Trọ
        
        Args:
            openai_api_key: OpenAI API key for GPT-4-turbo
            anthropic_api_key: Anthropic API key for Claude 3.5 Sonnet
            google_maps_api_key: Google Maps Geocoding API key
            redis_client: Redis client for caching
            use_llm: Enable LLM extraction (default: False, use regex for now)
        """
        self.openai_api_key = openai_api_key
        self.anthropic_api_key = anthropic_api_key
        self.google_maps_api_key = google_maps_api_key
        self.redis_client = redis_client
        self.use_llm = use_llm
        
        # Initialize LLM clients (lazy loading)
        self.openai_client = None
        self.anthropic_client = None
        
        # Keyword filtering for data quality (OPTIMIZED v2)
        self.BLACKLIST_KEYWORDS = [
            # Job postings - HIGH PRIORITY
            'tuyển', 'tuyên', 'tuyển dụng', 'tìm nhân viên', 'cần người',
            'sale', 'sales', 'môi giới', 'coreagent', 'agent', 'bds',
            'cvkd', 'kinh doanh', 'tuyển gấp',
            # For sale (not rental)
            'bán', 'cần bán', 'sang nhượng', 'chuyển nhượng',
            # Books/products/services
            'sách', 'cuốn sách', 'truyện', 'đầu sách',
            # Furniture/items (not rooms) - when standalone
            'thùng rác', 'nệm bông', 'chăn ga gối',
            # Spam indicators
            'inbox', 'zalo đt', 'liên hệ ngay', 'click xem',
            # Services (not rentals)
            'dịch vụ', 'làm đẹp', 'massage', 'spa'
        ]
        
        # Required keywords - must have at least ONE
        self.REQUIRED_KEYWORDS = [
            'phòng', 'trọ', 'thuê', 'cho thuê', 
            'ktx', 'ký túc xá', 'kí túc xá',
            'nhà trọ', 'homestay', 'home stay',
            'căn hộ mini', 'ccmini', 'studio',
            'chung cư mini', 'cho thue phong'
        ]
        
        # Whitelist - override blacklist if these appear
        self.WHITELIST_KEYWORDS = [
            'phòng trọ máy lạnh',  # OK: "máy lạnh" as amenity
            'phòng có nệm',         # OK: "nệm" as amenity
            'ktx có tủ lạnh'        # OK: "tủ lạnh" as amenity
        ]
        
        # Price range validation (VND)
        self.MIN_RENTAL_PRICE = 500_000      # 500k/month minimum
        self.MAX_RENTAL_PRICE = 25_000_000   # 25M/month maximum
        
        # Title validation
        self.MIN_TITLE_LENGTH = 10  # Too short = spam
        self.MAX_TITLE_LENGTH = 200 # Too long = spam
        
        if use_llm and openai_api_key and AsyncOpenAI:
            # Support both OpenAI and OpenAI-compatible APIs (Groq, Together, etc.)
            # If base_url is provided, it overrides default OpenAI endpoint
            import os
            base_url = os.getenv('API_URL')  # For Groq: https://api.groq.com/openai/v1
            
            # Fix: Groq API URL should be https://api.groq.com/openai/v1 (without /chat/completions)
            # AsyncOpenAI will append /chat/completions automatically
            if base_url and '/chat/completions' in base_url:
                base_url = base_url.replace('/chat/completions', '')
            
            if base_url:
                self.openai_client = AsyncOpenAI(
                    api_key=openai_api_key,
                    base_url=base_url
                )
                logger.info(f"✅ LLM client initialized with custom base_url: {base_url}")
            else:
                self.openai_client = AsyncOpenAI(api_key=openai_api_key)
                logger.info("✅ OpenAI client initialized")
        
        if use_llm and anthropic_api_key and anthropic:
            self.anthropic_client = anthropic.AsyncAnthropic(api_key=anthropic_api_key)
        
        # District mapping for normalization
        self.district_mapping = {
            'quận 1': 'Quận 1', 'q1': 'Quận 1', 'q.1': 'Quận 1',
            'quận 2': 'Quận 2', 'q2': 'Quận 2', 'q.2': 'Quận 2',
            'quận 3': 'Quận 3', 'q3': 'Quận 3', 'q.3': 'Quận 3',
            'quận 4': 'Quận 4', 'q4': 'Quận 4', 'q.4': 'Quận 4',
            'quận 5': 'Quận 5', 'q5': 'Quận 5', 'q.5': 'Quận 5',
            'quận 6': 'Quận 6', 'q6': 'Quận 6', 'q.6': 'Quận 6',
            'quận 7': 'Quận 7', 'q7': 'Quận 7', 'q.7': 'Quận 7',
            'quận 8': 'Quận 8', 'q8': 'Quận 8', 'q.8': 'Quận 8',
            'quận 9': 'Quận 9', 'q9': 'Quận 9', 'q.9': 'Quận 9',
            'quận 10': 'Quận 10', 'q10': 'Quận 10', 'q.10': 'Quận 10',
            'quận 11': 'Quận 11', 'q11': 'Quận 11', 'q.11': 'Quận 11',
            'quận 12': 'Quận 12', 'q12': 'Quận 12', 'q.12': 'Quận 12',
            'bình tân': 'Bình Tân', 'binh tan': 'Bình Tân',
            'bình thạnh': 'Bình Thạnh', 'binh thanh': 'Bình Thạnh',
            'gò vấp': 'Gò Vấp', 'go vap': 'Gò Vấp',
            'phú nhuận': 'Phú Nhuận', 'phu nhuan': 'Phú Nhuận',
            'tân bình': 'Tân Bình', 'tan binh': 'Tân Bình',
            'tân phú': 'Tân Phú', 'tan phu': 'Tân Phú',
            'thủ đức': 'Thủ Đức', 'thu duc': 'Thủ Đức',
        }
        
        logger.info(f"✅ AgentTrọ initialized (LLM: {use_llm})")
    
    
    async def search_rentals(
        self,
        district: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        min_area: Optional[float] = None,
        max_area: Optional[float] = None,
        limit: int = 20,
        timeout: int = 30,
        user_location: Optional[Dict[str, float]] = None,  # NEW: {"lat": 10.xx, "lng": 106.xx}
        max_distance_km: Optional[float] = None  # NEW: Max distance in km from user_location
    ) -> Dict:
        """
        Real-time search rentals từ 4 nguồn với geocoding và distance filtering
        
        Args:
            district: Quận/huyện (e.g., "Quận 12")
            min_price: Giá tối thiểu (VND)
            max_price: Giá tối đa (VND)
            min_area: Diện tích tối thiểu (m²)
            max_area: Diện tích tối đa (m²)
            limit: Số kết quả tối đa
            timeout: Timeout tổng (seconds)
            user_location: User's location {"lat": 10.xx, "lng": 106.xx} (optional)
            max_distance_km: Maximum distance in km from user_location (optional)
        
        Returns:
            min_price: Giá tối thiểu (VND)
            max_price: Giá tối đa (VND)
            min_area: Diện tích tối thiểu (m²)
            max_area: Diện tích tối đa (m²)
            limit: Số kết quả tối đa
            timeout: Timeout tổng (seconds)
        
        Returns:
            {
                "success": True,
                "data": {
                    "rentals": [...],
                    "total": 20,
                    "sources": {
                        "chotot": 8,
                        "batdongsan": 6,
                        "muaban": 4,
                        "phongtro123": 2
                    }
                },
                "metadata": {
                    "query_params": {...},
                    "scraped_at": "2025-10-28T10:30:00",
                    "total_time": 9.2
                }
            }
        """
        start_time = time.time()
        
        # Generate cache key for this search query (includes location if provided)
        cache_key = self._generate_cache_key(
            district, min_price, max_price, min_area, max_area, limit,
            user_location, max_distance_km
        )
        
        # Check Redis cache first (5 minute TTL)
        if self.redis_client:
            try:
                cached_result = self.redis_client.get(cache_key)
                if cached_result:
                    logger.info(f"⚡ Cache HIT: {cache_key[:30]}... (returning cached results)")
                    result = json.loads(cached_result)
                    # Update metadata with cache info
                    result['metadata']['cached'] = True
                    result['metadata']['cache_time'] = round(time.time() - start_time, 3)
                    return result
            except Exception as e:
                logger.warning(f"⚠️ Redis cache read error: {e}")
        
        logger.info(f"🔍 AgentTrọ searching: district={district}, price={min_price}-{max_price}")
        
        try:
            # Launch parallel scraping - 3 WORKING SOURCES (Task 3)
            # ✅ Working: Phongtro123, Alonhadat, Thuephongtro
            # ❌ Disabled: Chotot (API returns furniture/sales, not rooms)
            # ❌ Disabled: Muaban (React rendering, needs Selenium)
            
            # INCREASED LIMITS: Mỗi nguồn cào nhiều phòng hơn
            # Target: Tùy theo limit parameter (20-100)
            # 
            # Phân bổ theo nguồn:
            # - Phongtro123: Có duplicates cao → Cần 6x limit
            # - Alonhadat: Limit thực tế ~2.5x
            # - Thuephongtro: Limit thực tế ~1.5x
            
            # DYNAMIC LIMITS: Tăng theo limit parameter
            if district:
                # Có filter quận
                phongtro_limit = min(limit * 6, 500)      # Max 500 để tránh scrape quá lâu
                alonhadat_limit = min(limit * 2.5, 150)
                thuephongtro_limit = min(limit * 1.5, 100)
            else:
                # Không filter: tăng thêm 50%
                phongtro_limit = min(limit * 9, 800)
                alonhadat_limit = min(limit * 3.5, 200)
                thuephongtro_limit = min(limit * 2, 150)
            
            # Convert to int
            phongtro_limit = int(phongtro_limit)
            alonhadat_limit = int(alonhadat_limit)
            thuephongtro_limit = int(thuephongtro_limit)
            
            print(f"🌐 SCRAPING LIMITS:", flush=True)
            print(f"   Phongtro123: {phongtro_limit}", flush=True)
            print(f"   Alonhadat: {alonhadat_limit}", flush=True)
            print(f"   Thuephongtro: {thuephongtro_limit}", flush=True)
            print(f"   Total target: {limit} phòng", flush=True)
            
            tasks = [
                # self._scrape_chotot(district, min_price, max_price, min_area, max_area, extended_limit),  # DISABLED: Unsuitable API
                self._scrape_phongtro123(district, min_price, max_price, min_area, max_area, phongtro_limit),
                # self._scrape_muaban(district, min_price, max_price, min_area, max_area, extended_limit),  # DISABLED: React rendering
                self._scrape_alonhadat(district, min_price, max_price, min_area, max_area, alonhadat_limit),
                self._scrape_thuephongtro(district, min_price, max_price, min_area, max_area, thuephongtro_limit),  # NEW: Thuephongtro
            ]
            
            # Execute với timeout
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=timeout
            )
            
            # Process results - 3 working sources
            all_rentals = []
            source_counts = {
                # "chotot": 0,      # DISABLED
                "phongtro123": 0,
                # "muaban": 0,      # DISABLED
                "alonhadat": 0,
                "thuephongtro": 0,  # NEW
            }
            
            for i, result in enumerate(results):
                source_name = list(source_counts.keys())[i]
                
                if isinstance(result, Exception):
                    logger.error(f"❌ {source_name} failed: {result}")
                    continue
                
                if result and isinstance(result, list):
                    all_rentals.extend(result)
                    source_counts[source_name] = len(result)
                    logger.info(f"✅ {source_name}: {len(result)} rentals")
            
            # Apply filtering for data quality
            logger.info(f"🔍 Filtering {len(all_rentals)} rentals for quality...")
            
            # Step 1: Keyword filtering (fast, eliminates obvious spam)
            keyword_filtered = [r for r in all_rentals if self._is_valid_rental(r)]
            keyword_removed = len(all_rentals) - len(keyword_filtered)
            if keyword_removed > 0:
                logger.info(f"❌ Keyword filter removed {keyword_removed} spam/invalid listings")
            
            # Step 2: District, Price & Area filtering (CRITICAL FIX - Apply user's criteria!)
            criteria_filtered = keyword_filtered
            criteria_removed = 0
            district_removed = 0
            
            if district or min_price or max_price or min_area or max_area:
                logger.info(f"🔍 Applying filters: district={district}, price={min_price}-{max_price}, area={min_area}-{max_area}")
                
                before_count = len(criteria_filtered)
                criteria_filtered = []
                
                # Normalize district query for comparison
                normalized_query_district = None
                if district:
                    normalized_query_district = unicodedata.normalize('NFC', district).lower().strip()
                
                for rental in keyword_filtered:
                    # District filtering (CRITICAL FIX: Filter out wrong districts!)
                    if district:
                        normalized_rental_district = unicodedata.normalize('NFC', rental.district).lower().strip()
                        
                        # Check if districts match (substring or exact)
                        district_match = (
                            normalized_query_district in normalized_rental_district or
                            normalized_rental_district in normalized_query_district
                        )
                        
                        # Also try extracting district number for comparison
                        if not district_match:
                            query_num = re.search(r'qu[aậ]n\s*(\d{1,2})', normalized_query_district)
                            rental_num = re.search(r'qu[aậ]n\s*(\d{1,2})', normalized_rental_district)
                            
                            if query_num and rental_num:
                                district_match = (query_num.group(1) == rental_num.group(1))
                        
                        if not district_match:
                            district_removed += 1
                            logger.debug(f"❌ District mismatch: '{rental.title[:40]}' - '{normalized_rental_district}' != '{normalized_query_district}'")
                            continue
                    
                    # Price filtering
                    if min_price and rental.price < min_price:
                        criteria_removed += 1
                        continue
                    
                    if max_price and rental.price > max_price:
                        criteria_removed += 1
                        continue
                    
                    # Area filtering (if area is available)
                    if rental.area:
                        if min_area and rental.area < min_area:
                            criteria_removed += 1
                            continue
                        
                        if max_area and rental.area > max_area:
                            criteria_removed += 1
                            continue
                    
                    # Passed all filters
                    criteria_filtered.append(rental)
                
                if district_removed > 0:
                    logger.info(f"🗺️ District filter removed {district_removed} rentals (wrong district)")
                if criteria_removed > 0:
                    logger.info(f"✂️ Criteria filter removed {criteria_removed} rentals (price/area mismatch)")
                logger.info(f"✅ {len(criteria_filtered)} rentals match user's criteria")
            
            # Step 3: LLM validation (intelligent, final quality check)
            if self.use_llm and self.openai_client:
                logger.info(f"🤖 LLM validating {len(criteria_filtered)} rentals...")
                llm_validated = []
                llm_rejected = 0
                
                # Validate each rental with LLM
                validation_tasks = [self._llm_validate_rental(r) for r in criteria_filtered]
                validation_results = await asyncio.gather(*validation_tasks, return_exceptions=True)
                
                for rental, result in zip(criteria_filtered, validation_results):
                    if isinstance(result, Exception):
                        # On error, fallback to accepting (already passed keyword filter)
                        logger.warning(f"⚠️ LLM error for '{rental.title[:30]}': {result}")
                        llm_validated.append(rental)
                    else:
                        is_valid, reason = result
                        if is_valid:
                            llm_validated.append(rental)
                        else:
                            llm_rejected += 1
                            logger.debug(f"🤖 LLM rejected: {rental.title[:40]} - {reason}")
                
                if llm_rejected > 0:
                    logger.info(f"🤖 LLM removed {llm_rejected} additional low-quality listings")
                
                valid_rentals = llm_validated
            else:
                # No LLM, use keyword + criteria filtering only
                valid_rentals = criteria_filtered
            
            # Deduplicate in-memory
            unique_rentals = self._deduplicate(valid_rentals)
            
            # Geocoding: Add lat/lng to each rental (if needed for distance filtering)
            if user_location and max_distance_km:
                logger.info(f"🗺️ Geocoding {len(unique_rentals)} rentals for distance filtering...")
                geocoded_count = 0
                
                for rental in unique_rentals:
                    # Build full address for geocoding
                    full_address = f"{rental.address}, {rental.district}, TPHCM, Việt Nam"
                    
                    # Geocode address (Redis cached for 1h)
                    geo_result = await self.geocode_address(full_address)
                    
                    if geo_result:
                        rental.latitude = geo_result['latitude']
                        rental.longitude = geo_result['longitude']
                        rental.formatted_address = geo_result.get('formatted_address', rental.address)
                        rental.maps_url = geo_result.get('maps_url', '')
                        geocoded_count += 1
                    else:
                        # Geocoding failed, set None (will be excluded from distance filter)
                        rental.latitude = None
                        rental.longitude = None
                
                logger.info(f"✅ Geocoded {geocoded_count}/{len(unique_rentals)} rentals")
                
                # Distance filtering: Keep only rentals within max_distance_km
                distance_filtered = []
                excluded_count = 0
                
                for rental in unique_rentals:
                    if rental.latitude and rental.longitude:
                        # Calculate distance from user location
                        distance = self.calculate_distance(
                            user_location['lat'],
                            user_location['lng'],
                            rental.latitude,
                            rental.longitude
                        )
                        
                        if distance <= max_distance_km:
                            rental.distance_km = round(distance, 2)  # Add distance to rental
                            distance_filtered.append(rental)
                        else:
                            excluded_count += 1
                    else:
                        # No coordinates, exclude from results
                        excluded_count += 1
                
                logger.info(f"📍 Distance filter: {len(distance_filtered)} within {max_distance_km}km, {excluded_count} excluded")
                unique_rentals = distance_filtered
                
                # Sort by distance (closest first) when using location filter
                unique_rentals.sort(key=lambda x: x.distance_km)
            else:
                # No location filter, sort by price (low to high)
                unique_rentals.sort(key=lambda x: x.price)
            
            # UPDATED LIMIT LOGIC:
            # - Có filter quận: giới hạn 20-30 (đủ để chọn)
            # - Không filter (tất cả quận): trả về tất cả (~100-150)
            if district:
                # Có filter quận: giới hạn
                final_rentals = unique_rentals[:limit]
            else:
                # Không filter: trả về tất cả (không giới hạn)
                # Để đạt 200+ khi search tất cả quận
                final_rentals = unique_rentals  # NO LIMIT!
            
            total_time = time.time() - start_time
            
            logger.info(f"✅ AgentTrọ completed: {len(final_rentals)} rentals in {total_time:.2f}s")
            
            result = {
                "success": True,
                "data": {
                    "rentals": [r.to_dict() for r in final_rentals],
                    "total": len(final_rentals),
                    "sources": source_counts
                },
                "metadata": {
                    "query_params": {
                        "district": district,
                        "min_price": min_price,
                        "max_price": max_price,
                        "min_area": min_area,
                        "max_area": max_area,
                        "limit": limit,
                        "user_location": user_location,
                        "max_distance_km": max_distance_km
                    },
                    "scraped_at": datetime.now().isoformat(),
                    "total_time": round(total_time, 2),
                    "cached": False
                }
            }
            
            # Cache result in Redis (5 minute TTL)
            if self.redis_client:
                try:
                    cache_ttl = 300  # 5 minutes
                    self.redis_client.setex(
                        cache_key,
                        cache_ttl,
                        json.dumps(result)
                    )
                    logger.info(f"💾 Cached result: {cache_key[:30]}... (TTL: {cache_ttl}s)")
                except Exception as e:
                    logger.warning(f"⚠️ Redis cache write error: {e}")
            
            return result
            
        except asyncio.TimeoutError:
            logger.error(f"⏱️ AgentTrọ timeout after {timeout}s")
            return {
                "success": False,
                "error": {
                    "code": "TIMEOUT",
                    "message": f"Tìm kiếm vượt quá {timeout}s"
                }
            }
        
        except Exception as e:
            logger.error(f"❌ AgentTrọ error: {e}")
            return {
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": str(e)
                }
            }
    
    
    # ========================================================================
    # SCRAPER METHODS (Multi-source)
    # ========================================================================
    
    async def _scrape_chotot(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """Scrape Nhatot.com (Chotot) API for rental rooms"""
        
        try:
            url = "https://gateway.chotot.com/v1/public/ad-listing"
            
            # Build search query with district
            search_query = "phòng trọ cho thuê"
            if district:
                search_query += f" {district}"
            
            # Build params - don't use cg=1050 (no data), use search query instead
            params = {
                'region': '13',  # TP.HCM (region ID 13)
                'q': search_query,  # Search query with district
                'limit': min(limit, 50),
                'page': 1,
                'st': 's,k'  # Available, newest first
            }
            
            # Add price filter if provided (helps reduce spam)
            if min_price or max_price:
                price_min = min_price or 0
                price_max = max_price or 15_000_000  # Cap at 15M to filter sales
                params['price'] = f"{price_min}-{price_max}"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=10) as response:
                    if response.status != 200:
                        logger.warning(f"Chotot API returned {response.status}")
                        return []
                    
                    data = await response.json()
                    ads = data.get('ads', [])
                    
                    logger.info(f"📥 Chotot: fetched {len(ads)} raw ads")
                    
                    # Parse ads with spam detection
                    rentals = []
                    spam_keywords = [
                        # Sales
                        'thùng rác', 'tuyển dụng', 'tuyển sale', 'cần thợ',
                        'nhà bán', 'bán nhà', 'cần bán', 'cho bán',
                        'đất bán', 'bán đất', 'mặt tiền', 'góc 2 mặt tiền',
                        # Equipment rental (not room)
                        'cho thuê loa', 'thuê loa', 'cho thuê xe', 'thuê xe',
                        'cho thuê máy', 'thuê máy', 'cho thuê micro', 'thuê micro',
                        'cho thuê âm thanh', 'thuê âm thanh',
                        # Furniture/items (not room)
                        'thanh lý', 'thanh ly', 'ghế', 'bàn', 'tủ lạnh',
                        'đệm', 'đệm xe', 'nệm', 'giường', 'quần áo',
                        'phong thủy', 'phong thuỷ', 'feng shui',
                        # Office/commercial
                        'cho thuê văn phòng', 'văn phòng', 'mặt bằng',
                        'cho thuê mặt bằng', 'cho thuê nhà', 'thuê nhà',
                        # Services
                        'dịch vụ', 'tư vấn', 'thiết kế'
                    ]
                    
                    # Valid room rental keywords (at least one must be present)
                    # Note: Chotot API returns "bán nhà trọ" for "phòng trọ cho thuê" query
                    # So we check if title talks about rooms, then rely on price filter
                    valid_keywords = [
                        'phòng trọ', 'phong tro', 'phòng ngủ', 'phong ngu',
                        'cho thuê phòng', 'thue phong', 'ktx', 'ký túc xá'
                    ]
                    
                    for ad in ads:
                        try:
                            # Quick spam check before parsing
                            subject = ad.get('subject', '').lower()
                            price = ad.get('price', 0)
                            
                            # MUST contain valid room rental keywords
                            if not any(keyword in subject for keyword in valid_keywords):
                                logger.debug(f"Spam detected (no room keywords): {subject[:50]}")
                                continue
                            
                            # Filter spam by blacklist keywords
                            if any(keyword in subject for keyword in spam_keywords):
                                logger.debug(f"Spam detected (blacklist): {subject[:50]}")
                                continue
                            
                            # Filter out sales (price too high - over 100M likely sale not rental)
                            if price > 100_000_000:
                                logger.debug(f"Spam detected (price {price:,}): {subject[:50]}")
                                continue
                            
                            # Parse the ad
                            rental = self._parse_chotot_ad(ad)
                            
                            # Apply location/price/area filters
                            if not self._match_filters(
                                rental, district, min_price, max_price, min_area, max_area
                            ):
                                logger.debug(f"Filtered out: {rental.district} != {district}")
                                continue
                            
                            rentals.append(rental)
                            
                        except Exception as e:
                            logger.warning(f"Failed to parse Chotot ad: {e}")
                            continue
                    
                    logger.info(f"✅ Chotot: {len(rentals)} after filtering (from {len(ads)} raw)")
                    return rentals[:limit]
        
        except asyncio.TimeoutError:
            logger.warning("Chotot scraping timeout")
            return []
        except Exception as e:
            logger.error(f"Chotot scraping error: {e}")
            return []
    
    
    def _parse_chotot_ad(self, ad: Dict) -> RentalListing:
        """Parse Chotot ad JSON → RentalListing"""
        
        # Extract basic fields
        title = ad.get('subject', '').strip()
        price = ad.get('price', 0)
        
        # Extract area (m²)
        area = None
        size = ad.get('size')
        if size:
            area = float(size)
        
        # Extract location
        area_name = ad.get('area_name', '')
        region_name = ad.get('region_name', 'TP.HCM')
        
        # Debug raw data
        logger.debug(f"Raw area_name from Chotot: '{area_name}'")
        
        # Normalize district
        district = self._normalize_district(area_name)
        if not district:
            district = area_name  # Fallback
        
        logger.debug(f"Normalized district: '{district}'")
        
        # Full address
        address = f"{area_name}, {region_name}"
        
        # Contact
        phone = None
        account = ad.get('account', {})
        if account:
            phone = account.get('phone')
        
        # URLs
        ad_id = ad.get('ad_id', '')
        listing_url = f"https://chotot.com/{ad_id}.htm" if ad_id else ""
        
        # Photo
        photo_url = None
        images = ad.get('images', [])
        if images:
            photo_url = images[0]
        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            phone=phone,
            listing_url=listing_url,
            photo_url=photo_url,
            source="chotot",
            scraped_at=datetime.now().isoformat()
        )
    
    
    async def _scrape_batdongsan(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Batdongsan.com.vn
        
        Strategy: Search page HTML parsing với BeautifulSoup
        """
        
        if not BEAUTIFULSOUP_AVAILABLE:
            logger.warning("BeautifulSoup not installed, skipping Batdongsan")
            return []
        
        try:
            # Build search URL
            base_url = "https://batdongsan.com.vn/cho-thue-phong-tro"
            
            # Add district to URL if provided
            if district:
                # Convert "Quận 12" → "quan-12"
                district_slug = district.lower().replace(" ", "-")
                district_slug = unicodedata.normalize('NFKD', district_slug)
                district_slug = district_slug.encode('ascii', 'ignore').decode('utf-8')
                base_url = f"{base_url}/{district_slug}"
            
            # Params
            params = {}
            
            # Price filter (Batdongsan uses price codes)
            if max_price:
                if max_price <= 1_000_000:
                    params['price'] = '1'  # Dưới 1 triệu
                elif max_price <= 3_000_000:
                    params['price'] = '2'  # 1-3 triệu
                elif max_price <= 5_000_000:
                    params['price'] = '3'  # 3-5 triệu
                elif max_price <= 10_000_000:
                    params['price'] = '4'  # 5-10 triệu
            
            # Randomize User-Agent to avoid blocking
            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            ]
            
            headers = {
                'User-Agent': random.choice(user_agents),
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
                'Referer': 'https://batdongsan.com.vn/',
            }
            
            # Random delay (anti-bot)
            await asyncio.sleep(random.uniform(0.5, 1.5))
            
            async with aiohttp.ClientSession() as session:
                async with session.get(base_url, params=params, headers=headers, timeout=15) as response:
                    if response.status != 200:
                        logger.warning(f"Batdongsan returned {response.status}")
                        return []
                    
                    html = await response.text()
                    
                    # Parse HTML
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Find listing items (CSS selector may change, need to inspect)
                    # Typical selectors: .js__product-link-for-product-id, .re__card-info
                    listings = soup.select('.js__product-link-for-product-id')
                    
                    if not listings:
                        # Fallback selector
                        listings = soup.select('.re__card-full')
                    
                    logger.info(f"� Batdongsan: fetched {len(listings)} listings from HTML")
                    
                    rentals = []
                    for item in listings[:limit]:
                        try:
                            rental = self._parse_batdongsan_html(item)
                            
                            # Apply filters
                            if not self._match_filters(
                                rental, district, min_price, max_price, min_area, max_area
                            ):
                                continue
                            
                            rentals.append(rental)
                            
                        except Exception as e:
                            logger.debug(f"Failed to parse Batdongsan item: {e}")
                            continue
                    
                    logger.info(f"✅ Batdongsan: {len(rentals)} after filtering")
                    return rentals
        
        except asyncio.TimeoutError:
            logger.warning("Batdongsan scraping timeout")
            return []
        except Exception as e:
            logger.error(f"Batdongsan scraping error: {e}")
            return []
    
    
    def _parse_batdongsan_html(self, item) -> RentalListing:
        """Parse Batdongsan HTML element → RentalListing"""
        
        # Extract title
        title_elem = item.select_one('.re__card-title, .pr-title, h3 a')
        title = title_elem.get_text(strip=True) if title_elem else "N/A"
        
        # Extract price
        price = 0
        price_elem = item.select_one('.re__card-config-price, .product-price')
        if price_elem:
            price_text = price_elem.get_text(strip=True)
            # Parse "3 triệu/tháng" → 3000000
            price = self._parse_price_text(price_text)
        
        # Extract area
        area = None
        area_elem = item.select_one('.re__card-config-area, .product-area')
        if area_elem:
            area_text = area_elem.get_text(strip=True)
            # Parse "25 m²" → 25.0
            match = re.search(r'(\d+(?:\.\d+)?)', area_text)
            if match:
                area = float(match.group(1))
        
        # Extract location
        location_elem = item.select_one('.re__card-location, .product-location')
        location = location_elem.get_text(strip=True) if location_elem else ""
        
        # Extract district from location
        district = self._extract_district_from_text(location) or "TP.HCM"
        
        # Address
        address = location
        
        # Extract URL
        link_elem = item.select_one('a[href]')
        listing_url = ""
        if link_elem:
            href = link_elem.get('href')
            if href:
                if href.startswith('http'):
                    listing_url = href
                else:
                    listing_url = f"https://batdongsan.com.vn{href}"
        
        # Extract image
        photo_url = None
        img_elem = item.select_one('img[src], img[data-src]')
        if img_elem:
            photo_url = img_elem.get('src') or img_elem.get('data-src')
        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            listing_url=listing_url,
            photo_url=photo_url,
            source="batdongsan",
            scraped_at=datetime.now().isoformat()
        )
    
    
    def _parse_price_text(self, text: str) -> int:
        """
        Parse Vietnamese price text → integer VND
        
        Examples:
        - "3 triệu/tháng" → 3000000
        - "2.5 tr" → 2500000
        - "500 nghìn" → 500000
        - "Thỏa thuận" → 0
        """
        
        text = text.lower().strip()
        
        # Handle "Thỏa thuận", "Liên hệ"
        if any(x in text for x in ['thỏa thuận', 'liên hệ', 'thoả thuận']):
            return 0
        
        # Extract number
        match = re.search(r'(\d+(?:[.,]\d+)?)', text)
        if not match:
            return 0
        
        number_str = match.group(1).replace(',', '.')
        number = float(number_str)
        
        # Determine multiplier
        if 'tỷ' in text or 'ty' in text:
            multiplier = 1_000_000_000
        elif 'triệu' in text or 'trieu' in text or 'tr' in text:
            multiplier = 1_000_000
        elif 'nghìn' in text or 'nghin' in text or 'k' in text:
            multiplier = 1_000
        else:
            # Assume VND if no unit
            multiplier = 1
        
        return int(number * multiplier)
    
    
    def _extract_district_from_text(self, text: str) -> Optional[str]:
        """Extract district name from location text"""
        
        if not text:
            return None
        
        # Normalize
        normalized = unicodedata.normalize('NFC', text.lower())
        
        # Check all known districts
        for key, value in self.district_mapping.items():
            if key in normalized:
                return value
        
        # Try regex match for "Quận X"
        match = re.search(r'qu[aậ]n\s*(\d{1,2})', normalized)
        if match:
            return f"Quận {match.group(1)}"
        
        return None
    
    
    async def _fetch_full_address(self, listing_url: str, source: str = "generic") -> Optional[str]:
        """
        Fetch full address from detail page (universal for all sources)
        
        Args:
            listing_url: URL of detail page
            source: Source name (alonhadat, phongtro123, etc.)
            
        Returns:
            Full address string or None
        """
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(listing_url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status != 200:
                        logger.debug(f"[{source}] Detail page returned {response.status}: {listing_url}")
                        return None
                    
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Try multiple patterns for address extraction
                    
                    # Pattern 1: Look for "Địa chỉ:" or "Vị trí:" labels
                    address_labels = soup.find_all(['strong', 'b', 'span', 'p', 'div', 'td'])
                    for label in address_labels:
                        label_text = label.get_text(strip=True).lower()
                        if any(keyword in label_text for keyword in ['địa chỉ', 'vị trí', 'location', 'address']):
                            # Try next sibling first
                            next_elem = label.find_next_sibling()
                            if next_elem:
                                full_text = next_elem.get_text(separator=' ', strip=True)
                                if full_text and len(full_text) > 15:
                                    cleaned = self._clean_address(full_text)
                                    logger.debug(f"[{source}] Found address via label+sibling: {cleaned[:50]}...")
                                    return cleaned
                            
                            # Try parent's text
                            parent = label.parent
                            if parent:
                                full_text = parent.get_text(separator=' ', strip=True)
                                # Remove label text
                                full_text = re.sub(r'^(địa\s*chỉ|vị\s*trí|location|address)\s*:?\s*', '', full_text, flags=re.IGNORECASE)
                                if full_text and len(full_text) > 15:
                                    cleaned = self._clean_address(full_text)
                                    logger.debug(f"[{source}] Found address via label+parent: {cleaned[:50]}...")
                                    return cleaned
                    
                    # Pattern 2: Look for address in class names
                    address_elem = soup.find(['div', 'span', 'p', 'h2', 'h3'], class_=lambda c: c and any(
                        keyword in str(c).lower() for keyword in ['address', 'location', 'dia-chi', 'vi-tri']
                    ))
                    if address_elem:
                        full_address = address_elem.get_text(strip=True)
                        if full_address and len(full_address) > 15:
                            cleaned = self._clean_address(full_address)
                            logger.debug(f"[{source}] Found address via class: {cleaned[:50]}...")
                            return cleaned
                    
                    # Pattern 3: Meta tags
                    meta_address = soup.find('meta', property='og:street-address')
                    if not meta_address:
                        meta_address = soup.find('meta', attrs={'name': 'address'})
                    if meta_address and meta_address.get('content'):
                        cleaned = self._clean_address(meta_address.get('content'))
                        logger.debug(f"[{source}] Found address via meta: {cleaned[:50]}...")
                        return cleaned
                    
                    # Pattern 4: Structured data (JSON-LD)
                    script_tags = soup.find_all('script', type='application/ld+json')
                    for script in script_tags:
                        try:
                            data = json.loads(script.string)
                            if isinstance(data, dict):
                                address = data.get('address') or data.get('streetAddress')
                                if address:
                                    if isinstance(address, dict):
                                        # Schema.org PostalAddress format
                                        street = address.get('streetAddress', '')
                                        locality = address.get('addressLocality', '')
                                        region = address.get('addressRegion', '')
                                        full = f"{street}, {locality}, {region}".strip(', ')
                                        if full and len(full) > 15:
                                            cleaned = self._clean_address(full)
                                            logger.debug(f"[{source}] Found address via JSON-LD: {cleaned[:50]}...")
                                            return cleaned
                                    elif isinstance(address, str) and len(address) > 15:
                                        cleaned = self._clean_address(address)
                                        logger.debug(f"[{source}] Found address via JSON-LD string: {cleaned[:50]}...")
                                        return cleaned
                        except:
                            continue
                    
                    logger.debug(f"[{source}] No address found in: {listing_url}")
                    return None
                    
        except Exception as e:
            logger.debug(f"[{source}] Failed to fetch full address from {listing_url}: {e}")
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
        
        # Remove "Xem bản đồ" and similar phrases
        address = re.split(r'\s*(?:Xem\s+bản\s+đồ|View\s+map|Show\s+map|Chi\s+tiết)', address, flags=re.IGNORECASE)[0]
        
        # Remove price patterns (e.g., "2 Triệu/tháng", "1.5 triệu")
        address = re.sub(r'\d+(?:[,\.]\d+)?\s*(?:triệu|tr|trđ|nghìn|ngàn|k|million)[/\s]*(?:tháng|th|month)?', '', address, flags=re.IGNORECASE)
        
        # Remove area patterns (e.g., "20 m²", "14.47m2")
        address = re.sub(r'\d+(?:[,\.]\d+)?\s*m[²2]?', '', address, flags=re.IGNORECASE)
        
        # Remove listing IDs (6+ digits)
        address = re.sub(r'\b\d{6,}\b', '', address)
        
        # Remove dates (e.g., "08/10/2025", "29-08-2025")
        address = re.sub(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b', '', address)
        
        # Remove phone numbers (10-11 digits)
        address = re.sub(r'\b0\d{9,10}\b', '', address)
        
        # Remove "Cập nhật:", "Đăng:", etc.
        address = re.sub(r'(?:Cập\s+nhật|Đăng|Posted|Updated)\s*:?\s*', '', address, flags=re.IGNORECASE)
        
        # Remove multiple spaces and trim
        address = re.sub(r'\s+', ' ', address).strip()
        
        # Remove trailing commas/periods
        address = address.rstrip(',.;: ')
        
        return address
    
    
    async def _scrape_muaban(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Muaban.net
        
        Strategy: Search results HTML parsing
        """
        
        if not BEAUTIFULSOUP_AVAILABLE:
            logger.warning("BeautifulSoup not installed, skipping Muaban")
            return []
        
        try:
            # Build search URL - Muaban uses search query
            base_url = "https://muaban.net/s/viet-nam/ho-chi-minh"
            params = {
                'q': 'phòng trọ'
            }
            
            # Add district to query if provided
            if district:
                params['q'] = f"phòng trọ {district}"
            
            # Headers with User-Agent rotation
            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            ]
            
            headers = {
                'User-Agent': random.choice(user_agents),
                'Accept': 'text/html,application/xhtml+xml',
                'Accept-Language': 'vi-VN,vi;q=0.9',
                'Referer': 'https://muaban.net/',
            }
            
            # Anti-bot delay
            await asyncio.sleep(random.uniform(0.5, 1.2))
            
            async with aiohttp.ClientSession() as session:
                async with session.get(base_url, params=params, headers=headers, timeout=15) as response:
                    if response.status != 200:
                        logger.warning(f"Muaban returned {response.status}")
                        return []
                    
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Find listing items - Muaban uses different selectors
                    listings = soup.select('.main-list-item, .list-item, .card-item')
                    
                    if not listings:
                        # Try alternative
                        listings = soup.select('article, .product-item')
                    
                    logger.info(f"📥 Muaban: fetched {len(listings)} listings from HTML")
                    
                    rentals = []
                    for item in listings[:limit * 2]:
                        try:
                            rental = self._parse_muaban_html(item)
                            
                            # Apply filters
                            if not self._match_filters(
                                rental, district, min_price, max_price, min_area, max_area
                            ):
                                continue
                            
                            rentals.append(rental)
                            
                            if len(rentals) >= limit:
                                break
                            
                        except Exception as e:
                            logger.debug(f"Failed to parse Muaban item: {e}")
                            continue
                    
                    logger.info(f"✅ Muaban: {len(rentals)} after filtering")
                    return rentals
        
        except asyncio.TimeoutError:
            logger.warning("Muaban scraping timeout")
            return []
        except Exception as e:
            logger.error(f"Muaban scraping error: {e}")
            return []
    
    
    def _parse_muaban_html(self, item) -> RentalListing:
        """Parse Muaban HTML element → RentalListing"""
        
        # Extract title
        title_elem = item.select_one('.hl-name a, .item-title, h3 a')
        title = title_elem.get_text(strip=True) if title_elem else "N/A"
        
        # Extract price
        price = 0
        price_elem = item.select_one('.hl-price, .item-price, .price')
        if price_elem:
            price_text = price_elem.get_text(strip=True)
            price = self._parse_price_text(price_text)
        
        # Extract area
        area = None
        # Muaban often includes area in description or specs
        specs = item.select('.hl-spec, .item-spec, .specs')
        for spec in specs:
            text = spec.get_text()
            if 'm²' in text or 'm2' in text:
                match = re.search(r'(\d+(?:\.\d+)?)\s*m', text)
                if match:
                    area = float(match.group(1))
                    break
        
        # Extract location
        location_elem = item.select_one('.hl-location, .item-location, .location')
        location = location_elem.get_text(strip=True) if location_elem else ""
        
        # Extract district
        district = self._extract_district_from_text(location) or "TP.HCM"
        
        # Address
        address = location
        
        # Extract URL
        link_elem = item.select_one('a[href]')
        listing_url = ""
        if link_elem:
            href = link_elem.get('href')
            if href:
                if href.startswith('http'):
                    listing_url = href
                else:
                    listing_url = f"https://muaban.net{href}"
        
        # Extract image
        photo_url = None
        img_elem = item.select_one('img[src], img[data-src]')
        if img_elem:
            photo_url = img_elem.get('src') or img_elem.get('data-src')
        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            listing_url=listing_url,
            photo_url=photo_url,
            source="muaban",
            scraped_at=datetime.now().isoformat()
        )
    
    
    async def _scrape_alonhadat(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Alonhadat.com.vn - FIXED VERSION
        
        Strategy: HTML parsing with BeautifulSoup
        URL pattern: https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh/{DISTRICT_ID}/{district-slug}.html
        Selector: article (20 items per page)
        
        CRITICAL FIX (Oct 29, 2025):
        - Old pattern /143/{district}.html was WRONG → returned fake data (always Quận 12)
        - New pattern /{DISTRICT_ID}/{slug}.html is CORRECT → returns real data
        - District IDs discovered from actual website URLs provided by user
        """
        
        if not BEAUTIFULSOUP_AVAILABLE:
            logger.warning("BeautifulSoup not installed, skipping Alonhadat")
            return []
        
        try:
            # Import district mapping
            from agents.alonhadat_mapping import ALONHADAT_DISTRICT_MAPPING
            
            base_url = "https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh"
            
            # Map district to (district_id, slug)
            district_id = 132  # Default: Quận 1
            district_slug = "quan-1"
            
            if district:
                district_normalized = district.lower().strip()
                # Remove "quận " prefix for lookup
                district_normalized = district_normalized.replace("quận ", "")
                
                # Lookup in mapping
                if district_normalized in ALONHADAT_DISTRICT_MAPPING:
                    district_id, district_slug = ALONHADAT_DISTRICT_MAPPING[district_normalized]
                elif f"quận {district_normalized}" in ALONHADAT_DISTRICT_MAPPING:
                    district_id, district_slug = ALONHADAT_DISTRICT_MAPPING[f"quận {district_normalized}"]
                else:
                    logger.warning(f"⚠️ District '{district}' not in Alonhadat mapping, using default Quận 1")
            
            # Build final URL with CORRECT pattern
            search_url = f"{base_url}/{district_id}/{district_slug}.html"
            
            logger.info(f"🔗 Alonhadat URL: {search_url}")
            
            # Headers to bypass anti-scraping
            user_agents = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
                "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"
            ]
            
            headers = {
                'User-Agent': random.choice(user_agents),
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
                'Accept-Encoding': 'gzip, deflate, br',
                'Referer': 'https://alonhadat.com.vn/',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            # Anti-bot delay
            await asyncio.sleep(random.uniform(0.8, 1.5))
            
            # PAGINATION: Scrape multiple pages để đạt limit
            # Alonhadat có 20 listings/page, cần 3 pages cho 60 rentals
            pages_to_scrape = max(1, min(3, (limit // 20) + 1))  # Max 3 pages
            
            all_rentals = []
            
            async with aiohttp.ClientSession() as session:
                for page in range(1, pages_to_scrape + 1):
                    # Alonhadat pagination: /page/{page}/ suffix
                    if page == 1:
                        page_url = search_url
                    else:
                        # Remove .html and add page suffix
                        page_url = search_url.replace('.html', f'/page/{page}/')
                    
                    logger.info(f"🔗 Alonhadat Page {page}: {page_url}")
                    
                    async with session.get(page_url, headers=headers, timeout=20) as response:
                        if response.status == 403:
                            logger.warning(f"Alonhadat Page {page} returned 403 Forbidden")
                            break  # Stop pagination on 403
                        
                        if response.status != 200:
                            logger.warning(f"Alonhadat Page {page} returned {response.status}")
                            continue  # Try next page
                        
                        html = await response.text()
                        soup = BeautifulSoup(html, 'html.parser')
                        
                        # CORRECTED SELECTOR (discovered Oct 29, 2025):
                        # Simply use 'article' tag - works reliably and returns 5-20 items
                        listings = soup.select('article')
                        
                        if not listings:
                            # Fallback to class-based selectors
                            listings = soup.select('.content-item, .property-item')
                        
                        logger.info(f"📥 Alonhadat Page {page}: fetched {len(listings)} listings")
                        
                        for item in listings:
                            try:
                                rental = self._parse_alonhadat_html(item)
                                
                                # Apply filters (including district since we fetch city-wide)
                                if not self._match_filters(
                                    rental, district, min_price, max_price, min_area, max_area
                                ):
                                    continue
                                
                                all_rentals.append(rental)
                                
                                if len(all_rentals) >= limit:
                                    break  # Stop when reached limit
                                
                            except Exception as e:
                                logger.debug(f"Failed to parse Alonhadat item: {e}")
                        
                        # If reached limit, stop pagination
                        if len(all_rentals) >= limit:
                            break
                    
                    # Anti-bot delay between pages
                    if page < pages_to_scrape:
                        await asyncio.sleep(random.uniform(1.0, 2.0))
            
            logger.info(f"✅ Alonhadat: {len(all_rentals)} after filtering")
            
            # ⚠️ KHÔNG FETCH FULL ADDRESS - Alonhadat has CAPTCHA on detail pages
            # Address from listing page is already extracted in _parse_alonhadat_html()
            
            return all_rentals
        
        except asyncio.TimeoutError:
            logger.warning("Alonhadat scraping timeout")
            return []
        except Exception as e:
            logger.error(f"Alonhadat scraping error: {e}")
            return []
    
    
    def _parse_alonhadat_html(self, item) -> RentalListing:
        """
        Parse Alonhadat HTML element → RentalListing
        
        Updated selectors based on actual HTML structure:
        - article.property-item is the main container
        - Link: a (first <a> tag in article)
        - Title: from link text
        - Price: .price, .product-price
        - Area: .acreage, .area
        - Location: .location, .address
        """
        
        # Extract title and URL from first link
        link_elem = item.select_one('a[href]')
        title = link_elem.get_text(strip=True) if link_elem else "N/A"
        listing_url = link_elem.get('href', '') if link_elem else ''
        
        # Fix relative URLs
        if listing_url and not listing_url.startswith('http'):
            listing_url = f"https://alonhadat.com.vn{listing_url}"

        
        # Extract price
        
        # Extract price - try multiple selectors
        price = 0
        price_elem = item.select_one('.price, .product-price, .ct_price, .money, [class*="price"]')
        if price_elem:
            price_text = price_elem.get_text(strip=True)
            price = self._parse_price_text(price_text)
        
        # Extract area from various possible locations
        area = None
        area_elem = item.select_one('.acreage, .area, .dt, [class*="acreage"], [class*="dientich"]')
        if area_elem:
            area_text = area_elem.get_text(strip=True)
            match = re.search(r'(\d+(?:[.,]\d+)?)\s*m', area_text, re.IGNORECASE)
            if match:
                area = float(match.group(1).replace(',', '.'))
        
        # Fallback: search in entire text
        if area is None:
            all_text = item.get_text()
            match = re.search(r'(\d+(?:[.,]\d+)?)\s*m[²2]', all_text, re.IGNORECASE)
            if match:
                area = float(match.group(1).replace(',', '.'))
        
        # Extract location/address
        location_elem = item.select_one('.address, .location, .dia-chi, [class*="address"], [class*="location"]')
        location = location_elem.get_text(strip=True) if location_elem else ""
        
        # Fallback: get text from entire item if no specific location found
        if not location:
            # Extract from link text or any text mentioning district/location
            text = item.get_text()
            # Look for common location patterns
            loc_match = re.search(r'(Quận|Huyện|Q\.|H\.)\s*[\w\s]+', text)
            if loc_match:
                location = loc_match.group(0)
        
        # Extract district from location text
        district = self._extract_district_from_text(location) if location else None
        if not district:
            district = self._extract_district_from_text(title)  # Try from title
        if not district:
            district = "TP.HCM"  # Default
        
        # Address
        address = location if location else title[:100]  # Use title if no location
        
        # Extract image
        photo_url = None
        img_elem = item.select_one('img[src], img[data-src], img[data-original], img[data-lazy-src]')
        if img_elem:
            photo_url = (
                img_elem.get('src') or 
                img_elem.get('data-src') or 
                img_elem.get('data-original') or
                img_elem.get('data-lazy-src')
            )
            # Fix relative URLs and lazy loading placeholders
            if photo_url:
                if photo_url.startswith('data:image'):
                    # Skip data URIs (placeholders)
                    photo_url = None
                elif not photo_url.startswith('http'):
                    photo_url = f"https://alonhadat.com.vn{photo_url}"
        
        # Extract description (if available)
        desc_elem = item.select_one('.description, .desc, .content, [class*="desc"]')
        description = desc_elem.get_text(strip=True)[:500] if desc_elem else None  # Limit length
        if not description:
            # Use title as fallback description
            description = title[:200]

        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            description=description,
            listing_url=listing_url,
            photo_url=photo_url,
            source="alonhadat",
            scraped_at=datetime.now().isoformat()
        )
    
    
    async def _scrape_phongtro123(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Phongtro123.com using working requests-based scraper
        
        Wraps sync scraper in async executor to maintain async interface
        """
        
        if not PHONGTRO123_AVAILABLE:
            logger.warning("Phongtro123Scraper not installed, skipping")
            return []
        
        try:
            # Create scraper instance
            scraper = Phongtro123Scraper()
            
            # Calculate pages based on limit (20 listings per page)
            # INCREASED PAGINATION: Để đạt 120 rentals (cho 20 unique), cần ~6 pages
            # Phongtro123 API returns ~20 items per page
            if limit >= 120:
                max_pages = 6  # 6 pages × 20 = 120 rentals → ~20 unique
            elif limit >= 100:
                max_pages = 5  # 5 pages × 20 = 100 rentals
            elif limit >= 60:
                max_pages = 3  # 3 pages × 20 = 60 rentals
            else:
                max_pages = 2  # 2 pages × 20 = 40 rentals
            
            # Run sync scraper in thread pool with pagination
            loop = asyncio.get_event_loop()
            phongtro123_rentals = await loop.run_in_executor(
                None,
                lambda: scraper.search_rentals(
                    district=district,
                    min_price=min_price,
                    max_price=max_price,
                    min_area=min_area,
                    max_area=max_area,
                    max_pages=max_pages  # NEW: Pagination support
                )
            )
            
            logger.info(f"📥 Phongtro123: fetched {len(phongtro123_rentals)} rentals")
            
            # Convert Phongtro123Listing to AgentTro RentalListing
            rentals = []
            for p123_listing in phongtro123_rentals:
                rental = RentalListing(
                    title=p123_listing.title,
                    price=p123_listing.price or 0,
                    area=p123_listing.area,
                    district=p123_listing.district or "",
                    address=p123_listing.address or "",
                    phone=p123_listing.phone,
                    description=p123_listing.description,
                    listing_url=p123_listing.listing_url,
                    photo_url=p123_listing.photo_url,
                    source="phongtro123",
                    scraped_at=datetime.now().isoformat(),
                    latitude=p123_listing.lat,
                    longitude=p123_listing.lng
                )
                rentals.append(rental)
            
            logger.info(f"✅ Phongtro123: {len(rentals)} after conversion")
            
            # ⚠️ KHÔNG FETCH FULL ADDRESS - Phongtro123 may have anti-bot protection
            # Address from API is already available (though limited to district/ward level)
            
            return rentals[:limit]
            
        except Exception as e:
            logger.error(f"Phongtro123 scraping error: {e}")
            return []
    
    
    def _parse_phongtro123_html(self, item) -> RentalListing:
        """Parse Phongtro123 HTML element → RentalListing"""
        
        # Extract title
        title_elem = item.select_one('.post-title a, h3 a, .title a')
        title = title_elem.get_text(strip=True) if title_elem else "N/A"
        
        # Extract price
        price = 0
        price_elem = item.select_one('.post-price, .price')
        if price_elem:
            price_text = price_elem.get_text(strip=True)
            price = self._parse_price_text(price_text)
        
        # Extract area
        area = None
        area_elem = item.select_one('.post-area, .area')
        if area_elem:
            area_text = area_elem.get_text(strip=True)
            match = re.search(r'(\d+(?:\.\d+)?)', area_text)
            if match:
                area = float(match.group(1))
        
        # Extract location
        location_elem = item.select_one('.post-location, .location')
        location = location_elem.get_text(strip=True) if location_elem else ""
        
        # Extract district
        district = self._extract_district_from_text(location) or "TP.HCM"
        
        # Address
        address = location
        
        # Extract URL
        link_elem = item.select_one('a[href]')
        listing_url = ""
        if link_elem:
            href = link_elem.get('href')
            if href:
                if href.startswith('http'):
                    listing_url = href
                else:
                    listing_url = f"https://phongtro123.com{href}"
        
        # Extract image
        photo_url = None
        img_elem = item.select_one('img[src], img[data-src], img[data-lazy-src]')
        if img_elem:
            photo_url = img_elem.get('src') or img_elem.get('data-src') or img_elem.get('data-lazy-src')
        
        # Extract contact (if available)
        phone = None
        phone_elem = item.select_one('.post-contact, .contact-phone')
        if phone_elem:
            phone_text = phone_elem.get_text(strip=True)
            # Extract phone number with regex
            phone_match = re.search(r'(\d{10,11})', phone_text.replace(' ', '').replace('.', ''))
            if phone_match:
                phone = phone_match.group(1)
        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            phone=phone,
            listing_url=listing_url,
            photo_url=photo_url,
            source="phongtro123",
            scraped_at=datetime.now().isoformat()
        )
    
    
    async def _scrape_thuephongtro(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Thuephongtro.com - NEW SOURCE (Phase 7)
        
        Strategy: HTML scraping with <article> tags
        URL: https://thuephongtro.com/cho-thue-phong-tro-{district-slug}
        
        Returns:
            List of RentalListing objects
        """
        
        if not THUEPHONGTRO_AVAILABLE:
            logger.warning("Thuephongtro scraper not available (import failed)")
            return []
        
        try:
            scraper = ThuephongtroScraper()
            
            # Scrape with district filter
            rentals_raw = await scraper.scrape(district=district, limit=limit)
            
            logger.info(f"📥 Thuephongtro: fetched {len(rentals_raw)} rentals")
            
            # Convert to AgentTro RentalListing format
            rentals = []
            for rental_raw in rentals_raw:
                # Convert dataclass to dict then to our RentalListing
                rental_dict = {
                    'title': rental_raw.title,
                    'price': rental_raw.price,
                    'area': rental_raw.area,
                    'district': rental_raw.district,
                    'address': rental_raw.address,
                    'phone': rental_raw.phone,
                    'contact_name': rental_raw.contact_name,
                    'description': rental_raw.description,
                    'listing_url': rental_raw.listing_url,
                    'photo_url': rental_raw.photo_url,
                    'source': 'thuephongtro',
                    'scraped_at': rental_raw.scraped_at,
                    'latitude': rental_raw.latitude,
                    'longitude': rental_raw.longitude
                }
                
                rentals.append(RentalListing(**rental_dict))
            
            # Close session
            await scraper.close()
            
            logger.info(f"✅ Thuephongtro: {len(rentals)} after conversion")
            
            return rentals
            
        except Exception as e:
            logger.error(f"Thuephongtro scraping error: {e}")
            return []
    
    
    async def _scrape_mogi(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int
    ) -> List[RentalListing]:
        """
        Scrape Mogi.vn (Nguồn mới!)
        
        Strategy: API-based search (Mogi có public API)
        """
        
        try:
            # Mogi API endpoint
            api_url = "https://api.mogi.vn/search/properties"
            
            # Build params
            params = {
                'region_id': '1',  # TP.HCM
                'category_id': '1',  # Cho thuê
                'property_type_id': '11',  # Phòng trọ
                'limit': min(limit * 2, 50),
                'offset': 0
            }
            
            # Add district filter
            if district:
                # Mogi uses district IDs, need mapping (simplified for now)
                district_mapping_mogi = {
                    'Quận 1': 1, 'Quận 2': 2, 'Quận 3': 3, 'Quận 4': 4,
                    'Quận 5': 5, 'Quận 6': 6, 'Quận 7': 7, 'Quận 8': 8,
                    'Quận 9': 9, 'Quận 10': 10, 'Quận 11': 11, 'Quận 12': 12,
                }
                
                normalized_district = self._normalize_district(district)
                if normalized_district in district_mapping_mogi:
                    params['district_id'] = district_mapping_mogi[normalized_district]
            
            # Add price filter
            if min_price:
                params['min_price'] = min_price
            if max_price:
                params['max_price'] = max_price
            
            # Add area filter
            if min_area:
                params['min_area'] = min_area
            if max_area:
                params['max_area'] = max_area
            
            # Headers
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'application/json',
            }
            
            # Anti-bot delay
            await asyncio.sleep(random.uniform(0.2, 0.6))
            
            async with aiohttp.ClientSession() as session:
                async with session.get(api_url, params=params, headers=headers, timeout=15) as response:
                    if response.status != 200:
                        logger.warning(f"Mogi API returned {response.status}")
                        return []
                    
                    data = await response.json()
                    
                    properties = data.get('properties', [])
                    
                    logger.info(f"📥 Mogi: fetched {len(properties)} properties from API")
                    
                    rentals = []
                    for prop in properties[:limit * 2]:
                        try:
                            rental = self._parse_mogi_api(prop)
                            
                            # Apply filters (API already filtered, but double-check)
                            if not self._match_filters(
                                rental, district, min_price, max_price, min_area, max_area
                            ):
                                continue
                            
                            rentals.append(rental)
                            
                            if len(rentals) >= limit:
                                break
                            
                        except Exception as e:
                            logger.debug(f"Failed to parse Mogi property: {e}")
                            continue
                    
                    logger.info(f"✅ Mogi: {len(rentals)} after filtering")
                    return rentals
        
        except asyncio.TimeoutError:
            logger.warning("Mogi scraping timeout")
            return []
        except Exception as e:
            logger.error(f"Mogi scraping error: {e}")
            return []
    
    
    def _parse_mogi_api(self, prop: Dict) -> RentalListing:
        """Parse Mogi API response → RentalListing"""
        
        # Extract fields from API response
        title = prop.get('title', '').strip()
        price = prop.get('price', 0)
        area = prop.get('area')
        
        # Location
        address = prop.get('address', '')
        district_name = prop.get('district_name', '')
        
        # Normalize district
        district = self._normalize_district(district_name) or district_name
        
        # Contact
        phone = prop.get('contact_phone')
        contact_name = prop.get('contact_name')
        
        # URL
        prop_id = prop.get('id')
        listing_url = f"https://mogi.vn/thue-phong-tro/{prop_id}" if prop_id else ""
        
        # Photo
        photos = prop.get('photos', [])
        photo_url = photos[0].get('url') if photos else None
        
        # Description
        description = prop.get('description', '')
        
        return RentalListing(
            title=title,
            price=price,
            area=area,
            district=district,
            address=address,
            phone=phone,
            contact_name=contact_name,
            description=description,
            listing_url=listing_url,
            photo_url=photo_url,
            source="mogi",
            scraped_at=datetime.now().isoformat()
        )
    
    
    # ========================================================================
    # HELPER METHODS
    # ========================================================================
    
    def _normalize_district(self, raw_district: str) -> Optional[str]:
        """Normalize district name with Unicode normalization"""
        
        if not raw_district:
            return None
        
        # Normalize Unicode (NFC form - canonical composition)
        normalized = unicodedata.normalize('NFC', raw_district)
        
        # Convert to lowercase for matching
        lower = normalized.lower().strip()
        
        # Check mapping
        if lower in self.district_mapping:
            return self.district_mapping[lower]
        
        # Try extracting with regex
        # Match: "Quận 12", "Q.12", "Q12"
        match = re.search(r'qu[aậ]n\s*(\d{1,2})', lower)
        if match:
            num = match.group(1)
            return f"Quận {num}"
        
        # Match: "Bình Tân", "Gò Vấp", etc.
        for key, value in self.district_mapping.items():
            if key in lower:
                return value
        
        return None
    
    
    def _match_filters(
        self,
        rental: RentalListing,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float]
    ) -> bool:
        """
        Check if rental matches filters
        
        FIXED: More flexible district matching
        - Allows substring match (e.g., "Quận 1" matches "Phường X, Quận 1, TP.HCM")
        - Case-insensitive
        - Unicode normalization
        """
        
        # District filter with flexible matching
        if district:
            # Normalize both for comparison
            normalized_query = unicodedata.normalize('NFC', district).lower().strip()
            normalized_rental = unicodedata.normalize('NFC', rental.district).lower().strip()
            
            # FIXED: Use substring match instead of exact match
            # This allows "Quận 1" to match "Phường Tân Định, Quận 1"
            if normalized_query not in normalized_rental and normalized_rental not in normalized_query:
                # Also try extracting district number for comparison
                query_num = re.search(r'qu[aậ]n\s*(\d{1,2})', normalized_query)
                rental_num = re.search(r'qu[aậ]n\s*(\d{1,2})', normalized_rental)
                
                if query_num and rental_num:
                    # Compare district numbers
                    if query_num.group(1) != rental_num.group(1):
                        logger.debug(f"District mismatch: '{normalized_rental}' != '{normalized_query}'")
                        return False
                else:
                    logger.debug(f"District mismatch: '{normalized_rental}' != '{normalized_query}'")
                    return False
        
        # Price filters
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
    
    
    def _deduplicate(self, rentals: List[RentalListing]) -> List[RentalListing]:
        """
        Deduplicate rentals in-memory
        
        Strategy:
        - Hash based on: title + price + district
        - Keep first occurrence
        """
        
        seen_hashes = set()
        unique_rentals = []
        
        for rental in rentals:
            rental_hash = rental.generate_hash()
            
            if rental_hash not in seen_hashes:
                seen_hashes.add(rental_hash)
                unique_rentals.append(rental)
        
        duplicates = len(rentals) - len(unique_rentals)
        if duplicates > 0:
            logger.info(f"🔄 Deduplication: removed {duplicates} duplicates ({len(unique_rentals)} unique)")
        
        return unique_rentals
    
    
    def _generate_cache_key(
        self,
        district: Optional[str],
        min_price: Optional[int],
        max_price: Optional[int],
        min_area: Optional[float],
        max_area: Optional[float],
        limit: int,
        user_location: Optional[Dict] = None,
        max_distance_km: Optional[float] = None
    ) -> str:
        """
        Generate cache key for search query
        
        Format: search:district:minprice-maxprice:minarea-maxarea:limit:location:distance
        Example: search:quan12:0-5000000:0-50:20:10.85-106.75:5km
        
        Returns:
            MD5 hash of cache key for consistent length
        """
        
        # Normalize district (handle None and variations)
        district_key = (district or "all").lower().replace(" ", "")
        
        # Location key
        if user_location and max_distance_km:
            location_key = f"{user_location['lat']:.4f}-{user_location['lng']:.4f}:{max_distance_km}km"
        else:
            location_key = "noloc"
        
        # Build cache key components
        key_parts = [
            "search",
            district_key,
            f"{min_price or 0}-{max_price or 999999999}",
            f"{min_area or 0}-{max_area or 9999}",
            str(limit),
            location_key
        ]
        
        # Join and hash for consistent key length
        cache_key_raw = ":".join(key_parts)
        cache_key_hash = hashlib.md5(cache_key_raw.encode()).hexdigest()
        
        # Prefix with readable part for debugging
        return f"agentro:search:{cache_key_hash}"
    
    
    def _deduplicate(self, rentals: List[RentalListing]) -> List[RentalListing]:
        """
        Deduplicate rentals in-memory
        
        Strategy:
        - Hash based on: title + price + district
        - Keep first occurrence
        """
        
        seen_hashes = set()
        unique_rentals = []
        
        for rental in rentals:
            rental_hash = rental.generate_hash()
            
            if rental_hash not in seen_hashes:
                seen_hashes.add(rental_hash)
                unique_rentals.append(rental)
        
        duplicates = len(rentals) - len(unique_rentals)
        if duplicates > 0:
            logger.debug(f"� Removed {duplicates} duplicates")
        
        return unique_rentals
    
    
    def _is_valid_rental(self, rental: RentalListing) -> bool:
        """
        Validate if rental is actually a room rental (not job post, product sale, etc.)
        
        Strategy (OPTIMIZED v2):
        1. URL Blacklist check (specific spam/promoted listings)
        2. Title length validation (10-200 chars)
        3. Whitelist override check
        4. Blacklist keywords check
        5. Required keywords check
        6. Price validation (500k-25M VND)
        
        Returns:
            True if valid rental, False if spam/irrelevant
        """
        
        # 0. URL BLACKLIST - Block specific spam/promoted listings
        BLACKLISTED_URLS = [
            'phongtro123.com/cuc-pham-ktx-phong-tro-sang-xin-min-gia-sieu-re-thu-duc',  # Always shows up in wrong districts
        ]
        
        for blacklisted_url in BLACKLISTED_URLS:
            if rental.listing_url and blacklisted_url in rental.listing_url:
                logger.debug(f"❌ Rejected (URL blacklisted): {rental.title[:50]} - {rental.listing_url}")
                return False
        
        title_lower = rental.title.lower().strip()
        
        # 1. Title length validation
        if len(rental.title) < self.MIN_TITLE_LENGTH:
            logger.debug(f"❌ Rejected (title too short): {rental.title}")
            return False
        
        if len(rental.title) > self.MAX_TITLE_LENGTH:
            logger.debug(f"❌ Rejected (title too long): {rental.title[:50]}...")
            return False
        
        # 2. Whitelist override - if contains whitelist phrase, auto-accept
        for whitelist_phrase in self.WHITELIST_KEYWORDS:
            if whitelist_phrase in title_lower:
                logger.debug(f"✅ Whitelisted: {rental.title[:50]}")
                return True
        
        # 3. Blacklist check - reject if contains spam keywords
        for keyword in self.BLACKLIST_KEYWORDS:
            if keyword in title_lower:
                logger.debug(f"❌ Rejected (blacklist '{keyword}'): {rental.title[:50]}")
                return False
        
        # 4. Required keywords - RELAXED FOR TRUSTED SOURCES
        # Các source như Phongtro123, Alonhadat đã filter sẵn
        # Chỉ check required keywords nếu source KHÔNG tin cậy
        trusted_sources = ['phongtro123', 'alonhadat', 'thuephongtro']
        
        if rental.source not in trusted_sources:
            # Source không tin cậy: cần có required keywords
            has_required = any(keyword in title_lower for keyword in self.REQUIRED_KEYWORDS)
            if not has_required:
                logger.debug(f"❌ Rejected (no required keywords, untrusted source): {rental.title[:50]}")
                return False
        # Else: Trusted source → skip required keywords check
        
        # 5. Price validation - reasonable range for rentals
        if rental.price > 0:  # Skip if price is 0 (Thỏa thuận)
            if rental.price < self.MIN_RENTAL_PRICE:
                logger.debug(f"❌ Rejected (price too low {rental.price:,}): {rental.title[:50]}")
                return False
            
            if rental.price > self.MAX_RENTAL_PRICE:
                logger.debug(f"❌ Rejected (price too high {rental.price:,}): {rental.title[:50]}")
                return False
        
        # All checks passed
        return True
    
    
    async def _llm_validate_rental(self, rental: RentalListing) -> Tuple[bool, str]:
        """
        Use LLM (GPT-4-turbo or Groq) to intelligently validate if listing is a real room rental
        
        Returns:
            Tuple[bool, str]: (is_valid, reason)
            
        Example:
            (True, "Valid room rental with reasonable price")
            (False, "Job posting, not a rental")
        """
        
        if not self.use_llm or not self.openai_client:
            # Fallback to keyword validation
            is_valid = self._is_valid_rental(rental)
            return (is_valid, "Keyword validation only (LLM disabled)")
        
        try:
            # Build prompt for LLM
            prompt = f"""Bạn là chuyên gia phân tích tin đăng phòng trọ tại Việt Nam.

Hãy xác định xem đây có phải là tin đăng CHO THUÊ PHÒNG TRỌ/CĂN HỘ thực sự hay không.

THÔNG TIN TIN ĐĂNG:
- Tiêu đề: {rental.title}
- Giá: {rental.price:,} VND/tháng
- Quận/Huyện: {rental.district}
- Địa chỉ: {rental.address}
- Nguồn: {rental.source}

TIÊU CHÍ ĐÁNH GIÁ:
✅ TIN HỢP LỆ nếu:
- Rõ ràng là cho thuê phòng trọ/căn hộ/homestay/ktx
- Giá từ 500k-25 triệu VND/tháng (hợp lý)
- Có địa chỉ tại TP.HCM
- Tiêu đề liên quan đến thuê nhà/phòng

❌ TIN KHÔNG HỢP LỆ nếu:
- Tin tuyển dụng (sales, môi giới, nhân viên...)
- Tin bán hàng (sách, đồ dùng, thùng rác...)
- Tin cho thuê dịch vụ (không phải phòng)
- Giá không hợp lý (quá rẻ < 500k hoặc quá đắt > 25M)
- Spam/quảng cáo không liên quan

Trả lời CHÍNH XÁC theo format JSON:
{{
    "is_valid": true/false,
    "confidence": 0-100,
    "reason": "Lý do ngắn gọn (1 câu)"
}}"""

            # Call LLM (GPT-4-turbo or Groq Llama)
            # OpenAI client supports OpenAI-compatible APIs (including Groq)
            response = await self.openai_client.chat.completions.create(
                model="llama-3.1-8b-instant",  # Groq model (fast & free) or "gpt-4-turbo-preview"
                messages=[
                    {"role": "system", "content": "Bạn là chuyên gia phân tích tin đăng bất động sản. Trả lời chính xác theo format JSON."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=150,
                temperature=0.2,  # Low temperature for consistent validation
                response_format={"type": "json_object"}
            )
            
            # Parse response
            result_text = response.choices[0].message.content
            result = json.loads(result_text)
            
            is_valid = result.get("is_valid", False)
            confidence = result.get("confidence", 0)
            reason = result.get("reason", "No reason provided")
            
            # Require 70%+ confidence for valid
            if is_valid and confidence < 70:
                is_valid = False
                reason = f"Low confidence ({confidence}%): {reason}"
            
            logger.debug(f"🤖 LLM: {'✅ Valid' if is_valid else '❌ Invalid'} ({confidence}%) - {rental.title[:50]}")
            
            return (is_valid, reason)
            
        except Exception as e:
            logger.warning(f"⚠️ LLM validation error: {e}, falling back to keyword validation")
            # Fallback to keyword validation on error
            is_valid = self._is_valid_rental(rental)
            return (is_valid, f"LLM error, keyword fallback: {str(e)[:50]}")
    
    
    async def geocode_address(self, address: str) -> Optional[Dict]:
        """
        Geocode address with Google Maps API (using googlemaps library)
        
        Args:
            address: Address string to geocode
            
        Returns:
            {
                "latitude": 10.85,
                "longitude": 106.75,
                "formatted_address": "123 Nguyen Trai, Q1, TPHCM",
                "maps_url": "https://maps.google.com/?q=10.85,106.75"
            }
        """
        
        if not self.google_maps_api_key:
            logger.debug("📍 Geocoding disabled (no API key)")
            return None
        
        # Check Redis cache first (1 hour TTL)
        cache_key = f"geo:{hashlib.md5(address.encode()).hexdigest()}"
        
        if self.redis_client:
            try:
                cached = self.redis_client.get(cache_key)
                if cached:
                    logger.debug(f"⚡ Geocoding cache HIT: {address[:30]}...")
                    return json.loads(cached)
            except Exception as e:
                logger.warning(f"⚠️ Redis cache read error: {e}")
        
        # Call Google Maps Geocoding API
        try:
            import googlemaps
            
            # Initialize Google Maps client (lazy loading)
            if not hasattr(self, '_gmaps_client'):
                self._gmaps_client = googlemaps.Client(key=self.google_maps_api_key)
            
            # Geocode address (synchronous call, run in thread pool)
            loop = asyncio.get_event_loop()
            geocode_result = await loop.run_in_executor(
                None,
                lambda: self._gmaps_client.geocode(
                    address,
                    region='vn',
                    language='vi'
                )
            )
            
            if not geocode_result:
                logger.debug(f"📍 Geocoding failed: {address[:30]}... (no results)")
                return None
            
            # Extract location data
            location = geocode_result[0]['geometry']['location']
            formatted_address = geocode_result[0].get('formatted_address', address)
            
            geocode_data = {
                "latitude": location['lat'],
                "longitude": location['lng'],
                "formatted_address": formatted_address,
                "maps_url": f"https://maps.google.com/?q={location['lat']},{location['lng']}"
            }
            
            # Cache for 1 hour
            if self.redis_client:
                try:
                    self.redis_client.setex(
                        cache_key,
                        3600,  # 1 hour TTL
                        json.dumps(geocode_data)
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Redis cache write error: {e}")
            
            logger.debug(f"📍 Geocoded: {address[:30]}... → {location['lat']:.4f},{location['lng']:.4f}")
            return geocode_data
            
        except Exception as e:
            logger.warning(f"📍 Geocoding error for '{address[:30]}...': {e}")
            return None
    
    
    def calculate_distance(
        self,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float
    ) -> float:
        """
        Calculate distance between two coordinates using Haversine formula
        
        Args:
            lat1, lon1: First coordinate (latitude, longitude)
            lat2, lon2: Second coordinate (latitude, longitude)
            
        Returns:
            Distance in kilometers
        """
        from math import radians, sin, cos, sqrt, atan2
        
        # Earth radius in kilometers
        R = 6371.0
        
        # Convert to radians
        lat1_rad = radians(lat1)
        lon1_rad = radians(lon1)
        lat2_rad = radians(lat2)
        lon2_rad = radians(lon2)
        
        # Differences
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        
        # Haversine formula
        a = sin(dlat / 2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distance = R * c
        
        return round(distance, 2)


# ============================================================================
# DEMO / TESTING
# ============================================================================

async def demo_agent_tro():
    """Demo AgentTrọ real-time search with Redis caching"""
    
    import os
    from dotenv import load_dotenv
    import redis
    
    # Load environment variables
    load_dotenv()
    
    print("=" * 80)
    print("AGENT TRO - REDIS CACHING + LLM VALIDATION DEMO")
    print("=" * 80)
    print()
    
    # Initialize Redis client (local Redis server)
    redis_client = None
    try:
        redis_client = redis.Redis(
            host='localhost',
            port=6379,
            db=0,
            decode_responses=True,
            socket_connect_timeout=2
        )
        # Test connection
        redis_client.ping()
        print("✅ Redis: CONNECTED (localhost:6379)")
        print("💾 Cache TTL: 5 minutes for search results")
    except Exception as e:
        print(f"⚠️ Redis: NOT AVAILABLE ({e})")
        print("ℹ️  Caching disabled, will still work without Redis")
        redis_client = None
    
    # Initialize agent with LLM + Redis
    groq_api_key = os.getenv('API_KEY')  # Groq API key from .env
    
    if groq_api_key:
        print("🤖 LLM Validation: ENABLED (Groq Llama-3.1-8b-instant)")
        print("🎯 Expected: 70%+ data quality (intelligent spam filtering)")
        print()
        agent = AgentTro(
            openai_api_key=groq_api_key,  # Groq API key (OpenAI-compatible)
            redis_client=redis_client,     # Redis for caching
            use_llm=True  # ENABLE LLM VALIDATION
        )
    else:
        print("⚠️ LLM Validation: DISABLED (No API key found)")
        print("🎯 Using keyword-only filtering (50% quality)")
        print()
        agent = AgentTro(
            redis_client=redis_client,
            use_llm=False
        )
    
    # Test search 1: Quan 12
    print("\n[TEST 1] Searching: Quan 12, duoi 5 trieu...")
    print("-" * 80)
    
    result = await agent.search_rentals(
        district="Quận 12",
        max_price=5_000_000,
        limit=20
    )
    
    if result['success']:
        data = result['data']
        metadata = result['metadata']
        
        print(f"SUCCESS: {data['total']} rentals found in {metadata['total_time']}s")
        print(f"Sources: {data['sources']}")
        
        for i, rental in enumerate(data['rentals'][:3], 1):
            print(f"\n{i}. {rental['title'][:60]}...")
            print(f"   {rental['price']:,} VND | {rental.get('area', 'N/A')} m² | {rental['district']}")
    
    else:
        print(f"ERROR: {result['error']}")
    
    
    # Test search 2: No filters (all HCM) - This is the main test for LLM
    print("\n\n[TEST 2] Searching: All HCM, max_price=3 trieu (LLM VALIDATION TEST)...")
    print("-" * 80)
    
    result2 = await agent.search_rentals(
        max_price=3_000_000,
        limit=10
    )
    
    if result2['success']:
        data = result2['data']
        metadata = result2['metadata']
        
        cached_status = "⚡ CACHED" if metadata.get('cached') else "🔍 FRESH"
        print(f"SUCCESS: {data['total']} rentals found in {metadata['total_time']}s {cached_status}")
        print(f"Sources: {data['sources']}")
        
        print("\n📊 QUALITY COMPARISON:")
        print(f"- Previous (keyword-only): 10 rentals, ~37% quality")
        print(f"- Current (with LLM): {data['total']} rentals, target 70%+ quality")
        print(f"- Response time: {metadata['total_time']}s")
        
        for i, rental in enumerate(data['rentals'][:3], 1):
            print(f"\n{i}. {rental['title'][:60]}...")
            print(f"   {rental['price']:,} VND | {rental['district']}")
    
    else:
        print(f"ERROR: {result2['error']}")
    
    
    # Test search 3: REPEAT TEST 2 to demonstrate caching
    if redis_client:
        print("\n\n[TEST 3] CACHE TEST: Repeating same query (should be instant)...")
        print("-" * 80)
        
        result3 = await agent.search_rentals(
            max_price=3_000_000,
            limit=10
        )
        
        if result3['success']:
            data3 = result3['data']
            metadata3 = result3['metadata']
            
            cached_status = "⚡ CACHED" if metadata3.get('cached') else "🔍 FRESH"
            cache_time = metadata3.get('cache_time', metadata3['total_time'])
            
            print(f"SUCCESS: {data3['total']} rentals in {cache_time}s {cached_status}")
            print(f"\n⚡ PERFORMANCE IMPROVEMENT:")
            print(f"- First query (fresh):  {metadata['total_time']}s (scraping + LLM)")
            print(f"- Second query (cache): {cache_time}s (instant from Redis)")
            
            # Calculate speedup (avoid division by zero)
            if cache_time > 0:
                speedup = metadata['total_time'] / cache_time
                print(f"- Speedup: {speedup:.1f}x faster! 🚀")
            else:
                print(f"- Speedup: ∞x faster! (cache < 0.001s) 🚀")
        else:
            print(f"ERROR: {result3['error']}")


if __name__ == "__main__":
    # Run demo
    asyncio.run(demo_agent_tro())
