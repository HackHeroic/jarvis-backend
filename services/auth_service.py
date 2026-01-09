import os
import jwt
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from functools import wraps
from flask import request, jsonify
import google.auth.transport.requests
import google.oauth2.id_token

class AuthService:
    def __init__(self):
        jwt_secret = os.getenv("JWT_SECRET_KEY")
        if not jwt_secret:
            # Generate a random key if not set (WARNING: tokens will be invalidated on restart)
            self.secret_key = os.urandom(32).hex()
            print("⚠️  WARNING: JWT_SECRET_KEY not set. Using randomly generated key.")
            print("⚠️  WARNING: All tokens will be invalidated when the server restarts.")
            print("⚠️  WARNING: Set JWT_SECRET_KEY in your .env file for persistent authentication.")
        else:
            self.secret_key = jwt_secret
            print(f"✅ JWT_SECRET_KEY loaded (length: {len(self.secret_key)})")
        self.algorithm = "HS256"
        self.token_expiry_hours = 24 * 7  # 7 days
    
    def verify_google_token(self, id_token: str) -> Optional[Dict[str, Any]]:
        """Verify Google ID token and return user info"""
        try:
            request_obj = google.auth.transport.requests.Request()
            id_info = google.oauth2.id_token.verify_oauth2_token(
                id_token, request_obj, os.getenv("GOOGLE_CLIENT_ID")
            )
            return {
                "id": id_info.get("sub"),
                "email": id_info.get("email"),
                "name": id_info.get("name"),
                "picture": id_info.get("picture"),
            }
        except ValueError:
            return None
    
    def generate_jwt_token(self, user_id: str, email: str, additional_claims: Dict[str, Any] = None) -> str:
        """Generate JWT token for authenticated user"""
        payload = {
            "user_id": user_id,
            "email": email,
            "iat": datetime.utcnow(),
            "exp": datetime.utcnow() + timedelta(hours=self.token_expiry_hours),
        }
        if additional_claims:
            payload.update(additional_claims)
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        return token
    
    def verify_jwt_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify JWT token and return payload"""
        try:
            # Handle Bearer token format
            if token.startswith("Bearer "):
                token = token[7:]
            
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except jwt.ExpiredSignatureError as e:
            print(f"DEBUG: JWT token expired: {e}")
            return None
        except jwt.InvalidTokenError as e:
            print(f"DEBUG: JWT token invalid: {e}")
            return None
        except Exception as e:
            print(f"DEBUG: JWT verification error: {type(e).__name__}: {e}")
            return None
    
    def get_user_from_request(self) -> Optional[Dict[str, Any]]:
        """Extract user info from request headers"""
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            print(f"DEBUG: No Authorization header found. Headers: {dict(request.headers)}")
            return None
        
        token = auth_header.replace("Bearer ", "") if auth_header.startswith("Bearer ") else auth_header
        if not token:
            print("DEBUG: Token is empty after extracting from Authorization header")
            return None
        
        payload = self.verify_jwt_token(token)
        if not payload:
            print(f"DEBUG: Token verification failed. Token length: {len(token)}, starts with: {token[:10]}...")
        return payload

# Global auth service instance
auth_service = AuthService()

# Decorator for protected routes
def require_auth(f):
    """Decorator to require JWT authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user_payload = auth_service.get_user_from_request()
        
        if not user_payload:
            return jsonify({"error": "Authentication required"}), 401
        
        # Add user_id to kwargs
        kwargs['user_id'] = user_payload.get('user_id')
        kwargs['user_email'] = user_payload.get('email')
        
        return f(*args, **kwargs)
    return decorated_function


