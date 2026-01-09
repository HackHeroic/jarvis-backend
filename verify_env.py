#!/usr/bin/env python3
"""
Script to verify .env file configuration.
Run this from the jarvis-backend directory.
"""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

print("=" * 60)
print("Environment Variables Verification")
print("=" * 60)
print()

# Check JWT_SECRET_KEY
jwt_secret = os.getenv("JWT_SECRET_KEY")
if jwt_secret:
    print(f"✅ JWT_SECRET_KEY is SET")
    print(f"   Length: {len(jwt_secret)} characters")
    print(f"   First 20 chars: {jwt_secret[:20]}...")
    if len(jwt_secret) < 32:
        print("   ⚠️  WARNING: Key is shorter than recommended (should be at least 32 chars)")
    else:
        print("   ✅ Key length is good")
else:
    print("❌ JWT_SECRET_KEY is NOT SET")
    print("   This will cause authentication to fail after server restarts!")

print()

# Check other required variables
required_vars = {
    "GOOGLE_API_KEY": "Google Gemini API key",
    "GOOGLE_CLIENT_ID": "Google OAuth Client ID",
    "DATABASE_URL": "PostgreSQL database connection URL",
}

print("Required Variables:")
print("-" * 60)
all_good = True
for var_name, description in required_vars.items():
    value = os.getenv(var_name)
    if value:
        if "KEY" in var_name or "SECRET" in var_name or "TOKEN" in var_name or "PASSWORD" in var_name:
            masked = value[:8] + "..." + value[-4:] if len(value) > 12 else "***"
            print(f"✅ {var_name:20} SET ({description})")
            print(f"   Value: {masked}")
        else:
            print(f"✅ {var_name:20} SET ({description})")
    else:
        print(f"❌ {var_name:20} NOT SET ({description})")
        all_good = False
    print()

print("=" * 60)
if jwt_secret and all_good:
    print("✅ All required variables are set correctly!")
    print("   Your .env file looks good. Restart your backend server.")
elif jwt_secret:
    print("⚠️  JWT_SECRET_KEY is set, but some other required variables are missing.")
else:
    print("❌ JWT_SECRET_KEY is missing. Authentication will fail!")
    print("   Run: python3.11 add_jwt_secret.py")
print("=" * 60)
