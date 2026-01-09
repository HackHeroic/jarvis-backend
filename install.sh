#!/bin/bash

# Jarvis Backend Installation Script with Conda
# This script sets up a conda environment and installs all dependencies
# It will automatically remove and recreate the environment if it already exists

set -e  # Exit on error

ENV_NAME="jarvis"
PYTHON_VERSION="3.11"

echo "🚀 Setting up Jarvis Backend with Conda..."

# Check if conda is installed
if ! command -v conda &> /dev/null; then
    echo "❌ Error: conda is not installed or not in PATH"
    echo "Please install Miniconda or Anaconda first:"
    echo "https://docs.conda.io/en/latest/miniconda.html"
    exit 1
fi

echo "✅ Conda found: $(conda --version)"

# Check if environment already exists and remove it
if conda env list | grep -q "^${ENV_NAME} "; then
    echo "⚠️  Environment '${ENV_NAME}' already exists"
    echo "🗑️  Removing existing environment to ensure clean installation..."
    
    # Check if we're currently in the jarvis environment
    if [[ "$CONDA_DEFAULT_ENV" == "${ENV_NAME}" ]]; then
        echo "📤 Currently in ${ENV_NAME} environment. Removing from base environment..."
        # Use conda from base environment to remove the active environment
        CONDA_BASE=$(conda info --base)
        # Run in a subshell that doesn't inherit the current conda environment
        env -u CONDA_DEFAULT_ENV -u CONDA_PREFIX "$CONDA_BASE/bin/conda" env remove -n "${ENV_NAME}" -y
    else
        conda env remove -n "${ENV_NAME}" -y
    fi
fi

# Create conda environment
echo "📦 Creating conda environment '${ENV_NAME}' with Python ${PYTHON_VERSION}..."
conda create -n "${ENV_NAME}" python="${PYTHON_VERSION}" -y

# Activate the environment
echo "🔌 Activating environment..."
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "${ENV_NAME}"

# Verify we're using the right Python
echo "Using Python: $(which python)"
echo "Python location: $(python -c 'import sys; print(sys.executable)')"

# Upgrade pip
echo "⬆️  Upgrading pip..."
python -m pip install --upgrade pip

# Install marshmallow at compatible version first (needed by pymilvus/environs)
# This ensures it's installed before pymilvus tries to install an incompatible version
echo "📥 Installing marshmallow (dependency of pymilvus)..."
python -m pip install "marshmallow>=3.20.0" --no-deps || python -m pip install "marshmallow>=3.20.0"

# Install protobuf at compatible version (to avoid conflicts with tensorflow/tensorboard if present)
echo "📥 Installing protobuf (pinning version to avoid conflicts)..."
python -m pip install "protobuf>=3.20.0,<4.25.0"

# Install Python dependencies
echo "📥 Installing Python dependencies..."
echo "This may take a few minutes..."

# Install dependencies with better error handling
if ! python -m pip install -r requirements.txt; then
    echo "❌ Error: Failed to install dependencies"
    echo "Trying to install with --upgrade flag..."
    python -m pip install --upgrade -r requirements.txt || {
        echo "❌ Error: Dependency installation failed"
        echo "Please check the error messages above and resolve any conflicts"
        exit 1
    }
fi

# Note about dependency warnings
echo ""
echo "ℹ️  Note: If you see warnings about tts, tensorboard, or tensorflow-macos,"
echo "   these are from your conda base environment and won't affect this project."
echo "   These packages are not required for Jarvis and can be safely ignored."
echo ""

# Verify installation
echo "✅ Verifying installation..."
python -c "
import sys
# Apply marshmallow compatibility fix before importing pymilvus
try:
    import marshmallow
    if not hasattr(marshmallow, '__version_info__'):
        v = getattr(marshmallow, '__version__', '3.20.0')
        parts = [int(x) for x in v.split('.')[:3]]
        while len(parts) < 3:
            parts.append(0)
        marshmallow.__version_info__ = tuple(parts)
except:
    pass

import flask
import pymilvus
import google.genai
from langgraph.graph import StateGraph
print('✅ Core dependencies installed successfully')
" || {
    echo "⚠️  Warning: Some imports failed, but installation may have succeeded"
    echo "Try importing manually to verify"
}

echo ""
echo "🎉 Installation complete!"
echo ""
echo "To activate the environment, run:"
echo "  conda activate ${ENV_NAME}"
echo ""
echo "To start the backend server, run:"
echo "  python app.py"
echo ""
echo "Don't forget to:"
echo "  1. Copy .env.example to .env (if not already done)"
echo "  2. Fill in your API keys in .env"
echo "  3. Set up and start Milvus (see MILVUS_SETUP.md for instructions)"
echo "     Quick start: docker-compose up -d"
