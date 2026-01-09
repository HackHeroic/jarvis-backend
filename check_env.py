#!/usr/bin/env python3
"""
Script to verify all required environment variables are set correctly.
Run this from the jarvis-backend directory.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

print("=" * 60)
print("Environment Variables Check")
print("=" * 60)
print()

# Required variables
required_vars = {
    "GOOGLE_API_KEY": "Google Gemini API key",
    "GOOGLE_CLIENT_ID": "Google OAuth Client ID",
    "DATABASE_URL": "PostgreSQL database connection URL",
}

# Optional variables with defaults
optional_vars = {
    "GEMINI_MODEL": ("gemini-2.0-flash", "Gemini model name"),
    "FIRECRAWL_API_KEY": (None, "Firecrawl API key (optional)"),
    "MILVUS_HOST": ("localhost", "Milvus host"),
    "MILVUS_PORT": ("19530", "Milvus port"),
    "JWT_SECRET_KEY": (None, "JWT secret key for authentication"),
}

print("REQUIRED VARIABLES:")
print("-" * 60)
all_required_set = True
for var_name, description in required_vars.items():
    value = os.getenv(var_name)
    if value:
        # Mask sensitive values
        if "KEY" in var_name or "SECRET" in var_name or "TOKEN" in var_name:
            masked = value[:8] + "..." + value[-4:] if len(value) > 12 else "***"
            print(f"✓ {var_name:20} SET ({description})")
            print(f"  Value: {masked}")
        else:
            print(f"✓ {var_name:20} SET ({description})")
            print(f"  Value: {value}")
    else:
        print(f"✗ {var_name:20} NOT SET ({description})")
        all_required_set = False
    print()

print("OPTIONAL VARIABLES:")
print("-" * 60)
for var_name, (default, description) in optional_vars.items():
    value = os.getenv(var_name, default)
    if value:
        if "KEY" in var_name or "SECRET" in var_name or "TOKEN" in var_name:
            masked = value[:8] + "..." + value[-4:] if len(value) > 12 else "***"
            print(f"  {var_name:20} = {masked} ({description})")
        else:
            print(f"  {var_name:20} = {value} ({description})")
    else:
        print(f"  {var_name:20} = {default} (default)")

print()
print("=" * 60)
if all_required_set:
    print("✓ All required environment variables are set!")
    print("  You can start the backend server with: python app.py")
else:
    print("✗ Some required environment variables are missing.")
    print("  Please check your .env file and ensure all required variables are set.")
print("=" * 60)

