#!/bin/bash

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTROLLER_DIR="$SCRIPT_DIR"

# Verify controller files exist
if [ ! -f "$CONTROLLER_DIR/USV_MC.py" ] || [ ! -f "$CONTROLLER_DIR/ROV_LC1.py" ] || [ ! -f "$CONTROLLER_DIR/ROV_LC2.py" ] || [ ! -f "$CONTROLLER_DIR/ROV_LC3.py" ] || [ ! -f "$CONTROLLER_DIR/ROV_LC4.py" ]; then
    echo "❌ Error: Controller files not found in $CONTROLLER_DIR"
    echo "   Expected files: USV_MC.py, ROV_LC1.py, ROV_LC2.py, ROV_LC3.py, ROV_LC4.py"
    exit 1
fi

echo "Checking for existing Ryu controllers..."

# Kill any existing ryu-manager processes
pkill -9 -f "ryu-manager" 2>/dev/null
sleep 1

# Check if ports are still in use and kill processes using them
for port in 6653 6654 6655 6656 6657; do
    # Try lsof first (more reliable)
    if command -v lsof >/dev/null 2>&1; then
        pid=$(lsof -ti:$port 2>/dev/null)
        if [ ! -z "$pid" ]; then
            echo "  Killing process using port $port (PID: $pid)"
            kill -9 $pid 2>/dev/null
        fi
    else
        # Fallback to fuser if lsof is not available
        if command -v fuser >/dev/null 2>&1; then
            fuser -k $port/tcp 2>/dev/null
        fi
    fi
done

# Wait a bit for ports to be released
sleep 1

echo "Starting Ryu controllers from: $CONTROLLER_DIR"
cd "$CONTROLLER_DIR"

# Start the controllers with small delays between them
ryu-manager USV_MC.py --ofp-tcp-listen-port 6653 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC1.py --ofp-tcp-listen-port 6654 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC2.py --ofp-tcp-listen-port 6655 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC3.py --ofp-tcp-listen-port 6656 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC4.py --ofp-tcp-listen-port 6657 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1

echo "✓ Controllers started in background"
echo "   USV_MC:    port 6653"
echo "   ROV_LC1:   port 6654"
echo "   ROV_LC2:   port 6655"
echo "   ROV_LC3:   port 6656"
echo "   ROV_LC4:   port 6657"

        fi
    else
        # Fallback to fuser if lsof is not available
        if command -v fuser >/dev/null 2>&1; then
            fuser -k $port/tcp 2>/dev/null
        fi
    fi
done

# Wait a bit for ports to be released
sleep 1

echo "Starting Ryu controllers from: $CONTROLLER_DIR"
cd "$CONTROLLER_DIR"

# Start the controllers with small delays between them
ryu-manager USV_MC.py --ofp-tcp-listen-port 6653 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC1.py --ofp-tcp-listen-port 6654 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC2.py --ofp-tcp-listen-port 6655 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC3.py --ofp-tcp-listen-port 6656 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
ryu-manager ROV_LC4.py --ofp-tcp-listen-port 6657 --ofp-listen-host 127.0.0.1 > /dev/null 2>&1 &
sleep 1
