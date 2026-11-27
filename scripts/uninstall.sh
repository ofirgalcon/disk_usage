#!/bin/bash

# Remove disk_usage script
rm -f "${MUNKIPATH}preflight.d/disk_usage"

# Remove plist
rm -f "${CACHEPATH}disk_usage.plist"
rm -f "${MUNKIPATH}preflight.d/disk_usage.py" 