<?php

use CFPropertyList\CFPropertyList;

class Disk_usage_processor extends \munkireport\processors\Processor
{
    public function run($plist)
    {
        if (!$plist) {
            throw new Exception(
                "Error Processing Request: No property list found", 1
            );
        }

        try {
            // Create a new disk usage model instance
            $disk_usage = new Disk_usage_model($this->serial_number);
            
            // Process the plist data using the model's process method
            $disk_usage->process($plist);
            
            return $this;
            
        } catch (Exception $e) {
            // Log the error with more context
            error_log("Error processing disk usage data for serial {$this->serial_number}: " . $e->getMessage());
            throw $e;
        }
    }
}
