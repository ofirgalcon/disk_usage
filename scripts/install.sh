#!/bin/bash

# disk_usage controller
CTL="${BASEURL}index.php?/module/disk_usage/"

# Remove old shell script if it exists
rm -f "${MUNKIPATH}preflight.d/disk_usage"

# Get the scripts in the proper directories
"${CURL[@]}" "${CTL}get_script/disk_usage.py" -o "${MUNKIPATH}preflight.d/disk_usage.py"

# Check exit status of curl
if [ $? = 0 ]; then
	# Make executable
	chmod a+x "${MUNKIPATH}preflight.d/disk_usage.py"

	# Set preference to include this script in the preflight check
	setreportpref "disk_usage" "${CACHEPATH}disk_usage.plist"

else
	echo "Failed to download all required components!"
	rm -f "${MUNKIPATH}preflight.d/disk_usage"
	rm -f "${MUNKIPATH}preflight.d/disk_usage.py"

	# Signal that we had an error
	ERR=1
fi
