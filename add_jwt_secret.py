#!/usr/bin/env python3
"""
Script to add JWT_SECRET_KEY to .env file if it doesn't exist.
Run this from the jarvis-backend directory.
"""
import os
import secrets
from pathlib import Path

def add_jwt_secret():
    env_path = Path(".env")
    
    # Generate a secure random key
    jwt_secret = secrets.token_urlsafe(64)
    
    # Check if JWT_SECRET_KEY already exists
    if env_path.exists():
        with open(env_path, 'r') as f:
            content = f.read()
            if 'JWT_SECRET_KEY' in content:
                print("⚠️  JWT_SECRET_KEY already exists in .env file")
                print("   If you want to regenerate it, remove the existing line first.")
                return
    
    # Add JWT_SECRET_KEY to .env
    with open(env_path, 'a') as f:
        f.write(f"\n# JWT Authentication Secret Key (auto-generated)\n")
        f.write(f"JWT_SECRET_KEY={jwt_secret}\n")
    
    print("✅ JWT_SECRET_KEY added to .env file")
    print(f"   Key length: {len(jwt_secret)} characters")
    print("\n⚠️  IMPORTANT: Restart your backend server for the change to take effect.")
    print("⚠️  IMPORTANT: All existing tokens will be invalid. Users will need to log in again.")

if __name__ == "__main__":
    add_jwt_secret()
