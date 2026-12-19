#!/usr/bin/env bash
# ==============================================================================
# Setup script for OpenClaw 'job-discovery' agent and 'job-search' skill
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "========================================================================"
echo "🦞 OpenClaw Job Discovery Agent Setup"
echo "========================================================================"

# 1. Verify OpenClaw CLI
if ! command -v openclaw &> /dev/null; then
    echo "❌ Error: 'openclaw' command not found in PATH."
    echo "   Ensure node and openclaw are installed (e.g. via npm or nvm)."
    exit 1
fi
echo "✓ OpenClaw CLI found: $(openclaw --version)"

# 2. Verify or Register job-discovery agent
echo "Checking configured OpenClaw agents..."
if openclaw agents list | grep -q "job-discovery"; then
    echo "✓ Agent 'job-discovery' already registered in OpenClaw."
else
    echo "Registering agent 'job-discovery'..."
    openclaw agents add job-discovery \
        --workspace "$PROJECT_ROOT/openclaw/workspace" \
        --non-interactive
    echo "✓ Agent 'job-discovery' registered successfully."
fi

# 3. Synchronize skill files into agent workspace
echo "Installing job-search skill into agent workspace..."
mkdir -p "$PROJECT_ROOT/openclaw/workspace/skills"
cp -r "$PROJECT_ROOT/openclaw/skills/job-search" "$PROJECT_ROOT/openclaw/workspace/skills/"
echo "✓ Skill files synchronized."

# 4. Verify skill visibility
echo "Verifying skill status..."
openclaw skills info job-search --agent job-discovery

# 5. Verify local model provider configuration (Ollama)
echo "Checking model providers..."
openclaw models list --agent job-discovery

echo "========================================================================"
echo "🎉 Agent 'job-discovery' is ready!"
echo "   Run an agent turn with:"
echo "   openclaw agent --agent job-discovery -m 'Inspect active profiles and discover non-technical jobs'"
echo "========================================================================"
