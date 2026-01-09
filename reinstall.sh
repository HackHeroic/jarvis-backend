#!/bin/bash

# Quick reinstall script for existing conda environment
# Use this if packages were installed to system Python instead of conda environment

ENV_NAME="jarvis"

echo "🔄 Reinstalling packages in conda environment '${ENV_NAME}'..."

# Activate the environment
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "${ENV_NAME}"

# Verify we're using the right Python
echo "Using Python: $(which python)"
echo "Python location: $(python -c 'import sys; print(sys.executable)')"

# Upgrade pip
echo "⬆️  Upgrading pip..."
python -m pip install --upgrade pip

# Install Python dependencies
echo "📥 Installing Python dependencies..."
python -m pip install -r requirements.txt

# Verify installation
echo "✅ Verifying installation..."
python -c "import flask; import pymilvus; import google.genai; from langgraph.graph import StateGraph; print('✅ Core dependencies installed successfully')"

echo ""
echo "🎉 Reinstallation complete!"
echo "You can now run: python app.py"

