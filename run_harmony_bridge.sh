#!/bin/bash
echo "================================================"
echo "  MonikA.I - Harmony Link Bridge"
echo "================================================"
echo ""
echo "Make sure Harmony Link is running before starting!"
echo ""
if [ -f "libs/python" ]; then
    libs/python -m harmony_bridge "$@"
else
    python3 -m harmony_bridge "$@"
fi
