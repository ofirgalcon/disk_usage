<?php

class Disk_usage_model extends \Model
{
    public function __construct($serial = '')
    {
        parent::__construct('id', 'disk_usage'); // Primary key, tablename
        $this->rs['id'] = '';
        $this->rs['serial_number'] = $serial;
        $this->rs['timestamp'] = 0; // Store as Unix timestamp (integer)
        $this->rs['library_size'] = 0; // Size in KB
        $this->rs['users_size'] = 0; // Size in KB
        $this->rs['applications_size'] = 0; // Size in KB
        $this->rs['total_size'] = 0; // Size in KB (library + users + applications)
        $this->rs['data'] = '';
        
        // Add indexes
        $this->idx['serial_number'] = array('serial_number');
        $this->idx['library_size'] = array('library_size');
        $this->idx['users_size'] = array('users_size');
        $this->idx['applications_size'] = array('applications_size');
        $this->idx['total_size'] = array('total_size');
        
        // Schema version, increment when changing schema
        $this->schema_version = 4;
        
        if ($serial) {
            $this->retrieve_record($serial);
        }
        
        $this->serial_number = $serial;
    }
    
    /**
     * Process data sent by the client
     * 
     * @param string $data plist data
     * @return void
     **/
    public function process($plist)
    {
        if (empty($plist) || !is_string($plist)) {
            throw new Exception("Invalid plist data: empty or not a string");
        }
        
        if (strpos($plist, '<?xml') === false || strpos($plist, '<plist') === false) {
            throw new Exception("Invalid plist data: missing XML declaration or plist tags");
        }
        
        try {
            $parser = new \CFPropertyList\CFPropertyList();
            $parser->parse($plist, \CFPropertyList\CFPropertyList::FORMAT_XML);
            $plist_data = $parser->toArray();
            
            if (!isset($plist_data['target_directories'])) {
                throw new Exception("Error processing disk usage data: missing target_directories");
            }
            
            if (isset($plist_data['timestamp'])) {
                $this->timestamp = intval($plist_data['timestamp']);
            } else {
                $this->timestamp = time();
            }
            
            $library_size = 0;
            $users_size = 0;
            $applications_size = 0;
            
            foreach ($plist_data['target_directories'] as $dir) {
                if (!isset($dir['path'], $dir['size'])) {
                    continue;
                }
                if ($dir['path'] === '/Library') {
                    $library_size = intval($dir['size']);
                } elseif ($dir['path'] === '/Users') {
                    $users_size = intval($dir['size']);
                } elseif ($dir['path'] === '/Applications') {
                    $applications_size = intval($dir['size']);
                }
            }
            
            $this->library_size = $library_size;
            $this->users_size = $users_size;
            $this->applications_size = $applications_size;
            $this->total_size = $library_size + $users_size + $applications_size;
            $this->data = json_encode($plist_data);
            
            $this->save();
        } catch (Exception $e) {
            $error_msg = "Error processing disk usage data for serial {$this->serial_number}: " . $e->getMessage();
            error_log($error_msg);
            throw new Exception($error_msg, $e->getCode(), $e);
        }
    }
    
    /**
     * Calculate total size from library_size, users_size, and applications_size
     * 
     * @return int Total size in KB
     */
    public function get_total_size()
    {
        return $this->total_size;
    }
    
    /**
     * Get disk usage data for a specific client
     * 
     * @param string $serial_number
     * @return array Disk usage data or empty array if no data
     */
    public function get_data($serial_number = '')
    {
        $serial_number = $this->serial_number ?: $serial_number;
        
        $this->retrieve_record($serial_number);
        
        if (!$this->data) {
            return array();
        }
        
        return json_decode($this->data, true);
    }
    
    /**
     * Get statistics for widgets
     *
     * @return array
     */
    public function get_stats()
    {
        $sql = "SELECT 
                    SUM(library_size) AS total_library_size,
                    SUM(users_size) AS total_users_size,
                    SUM(applications_size) AS total_applications_size,
                    SUM(total_size) AS grand_total_size,
                    COUNT(DISTINCT serial_number) AS total_machines
                FROM disk_usage
                LEFT JOIN reportdata USING (serial_number)
                ".get_machine_group_filter();
                
        return $this->query($sql);
    }
}
