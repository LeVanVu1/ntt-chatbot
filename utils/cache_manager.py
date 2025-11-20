"""
Redis Cache Manager for Chatbot
=================================

Features:
1. Cache frequent queries (embeddings + results)
2. Cache rental search results
3. TTL-based expiration
4. Graceful fallback if Redis unavailable
"""

import redis
import json
import hashlib
import os
from typing import Optional, Any, Union
from functools import wraps
import time

# Redis configuration
REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
REDIS_DB = int(os.getenv('REDIS_DB', 0))
REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', None)
REDIS_ENABLED = os.getenv('REDIS_ENABLED', 'true').lower() == 'true'

# TTL settings (in seconds)
EMBEDDING_CACHE_TTL = 3600 * 24 * 7  # 7 days
QUERY_RESULT_TTL = 3600 * 2  # 2 hours
RENTAL_CACHE_TTL = 3600 * 12  # 12 hours
SUGGESTED_QUESTIONS_TTL = 3600 * 24  # 24 hours


class RedisCache:
    """
    Redis cache manager with graceful fallback
    """
    
    def __init__(self):
        self.client = None
        self.enabled = REDIS_ENABLED
        
        if self.enabled:
            try:
                self.client = redis.Redis(
                    host=REDIS_HOST,
                    port=REDIS_PORT,
                    db=REDIS_DB,
                    password=REDIS_PASSWORD,
                    decode_responses=True,  # Auto-decode bytes to strings
                    socket_connect_timeout=2,
                    socket_timeout=2
                )
                # Test connection
                self.client.ping()
                print(f"✅ Redis connected: {REDIS_HOST}:{REDIS_PORT}")
            except Exception as e:
                print(f"⚠️ Redis connection failed: {e}")
                print("📝 Continuing without cache (fallback mode)")
                self.enabled = False
                self.client = None
    
    def _generate_key(self, prefix: str, value: str) -> str:
        """Generate cache key with hash"""
        hash_value = hashlib.md5(value.encode()).hexdigest()[:12]
        return f"chatbot:{prefix}:{hash_value}"
    
    def get(self, prefix: str, key: str) -> Optional[Any]:
        """Get value from cache"""
        if not self.enabled or not self.client:
            return None
        
        try:
            cache_key = self._generate_key(prefix, key)
            value = self.client.get(cache_key)
            
            if value:
                # Try to parse JSON
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            
            return None
        except Exception as e:
            print(f"⚠️ Redis GET error: {e}")
            return None
    
    def set(self, prefix: str, key: str, value: Any, ttl: int = 3600) -> bool:
        """Set value in cache with TTL"""
        if not self.enabled or not self.client:
            return False
        
        try:
            cache_key = self._generate_key(prefix, key)
            
            # Serialize to JSON if dict/list
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            
            self.client.setex(cache_key, ttl, value)
            return True
        except Exception as e:
            print(f"⚠️ Redis SET error: {e}")
            return False
    
    def delete(self, prefix: str, key: str) -> bool:
        """Delete key from cache"""
        if not self.enabled or not self.client:
            return False
        
        try:
            cache_key = self._generate_key(prefix, key)
            self.client.delete(cache_key)
            return True
        except Exception as e:
            print(f"⚠️ Redis DELETE error: {e}")
            return False
    
    def clear_pattern(self, pattern: str) -> int:
        """Clear all keys matching pattern"""
        if not self.enabled or not self.client:
            return 0
        
        try:
            keys = self.client.keys(f"chatbot:{pattern}:*")
            if keys:
                return self.client.delete(*keys)
            return 0
        except Exception as e:
            print(f"⚠️ Redis CLEAR error: {e}")
            return 0
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        if not self.enabled or not self.client:
            return {
                "status": "disabled",
                "total_keys": 0
            }
        
        try:
            info = self.client.info()
            keys = len(self.client.keys("chatbot:*"))
            
            return {
                "status": "connected",
                "total_keys": keys,
                "used_memory": info.get('used_memory_human', 'N/A'),
                "connected_clients": info.get('connected_clients', 0),
                "uptime_days": info.get('uptime_in_days', 0)
            }
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }


# Global cache instance
cache = RedisCache()


def cache_query_result(ttl: int = QUERY_RESULT_TTL):
    """
    Decorator to cache function results
    
    Usage:
        @cache_query_result(ttl=3600)
        def search_function(query: str):
            # expensive operation
            return result
    """
    def decorator(func):
        @wraps(func)
        def wrapper(query: str, *args, **kwargs):
            # Try to get from cache
            cached = cache.get("query", query)
            if cached is not None:
                print(f"💾 Cache HIT: {query[:50]}...")
                return cached
            
            # Cache miss - execute function
            print(f"🔍 Cache MISS: {query[:50]}...")
            result = func(query, *args, **kwargs)
            
            # Save to cache
            if result:
                cache.set("query", query, result, ttl)
            
            return result
        return wrapper
    return decorator


def cache_embedding(ttl: int = EMBEDDING_CACHE_TTL):
    """
    Decorator to cache embeddings
    
    Usage:
        @cache_embedding(ttl=86400*7)
        def get_embedding(text: str):
            return openai.embeddings.create(input=text)
    """
    def decorator(func):
        @wraps(func)
        def wrapper(text: str, *args, **kwargs):
            # Try to get from cache
            cached = cache.get("embedding", text)
            if cached is not None:
                print(f"💾 Embedding cache HIT")
                return cached
            
            # Cache miss - call API
            print(f"🔍 Embedding cache MISS - calling API")
            result = func(text, *args, **kwargs)
            
            # Save to cache
            if result:
                cache.set("embedding", text, result, ttl)
            
            return result
        return wrapper
    return decorator


# Export for use in other modules
__all__ = [
    'cache',
    'RedisCache',
    'cache_query_result',
    'cache_embedding',
    'EMBEDDING_CACHE_TTL',
    'QUERY_RESULT_TTL',
    'RENTAL_CACHE_TTL'
]
