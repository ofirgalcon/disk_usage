<?php 

/**
 * Disk Usage module class
 *
 * @package munkireport
 **/
class Disk_usage_controller extends Module_controller
{
    /*** Protect methods with auth! ****/
    function __construct()
    {
        // Store module path
        $this->module_path = dirname(__FILE__);
    }

    /**
     * Default method
     *
     **/
    function index()
    {
        echo "You've loaded the disk usage module!";
    }
    
    /**
     * Get client data for serial number
     *
     * @param string $serial serial number
     * @return void
     **/
    public function get_data($serial = '')
    {
        if ($serial) {
            $disk_usage = new Disk_usage_model($serial);
            jsonView($disk_usage->get_data());
        } else {
            jsonView([]);
        }
    }
    
    /**
     * Get statistics for widgets
     *
     * @return void
     **/
    public function get_stats()
    {
        $obj = new Disk_usage_model();
        jsonView($obj->get_stats());
    }
    
    /**
     * Get data in json format for datatables
     *
     * @return void
     **/
    public function get_data_js()
    {
        $obj = new Disk_usage_model();
        
        $sql = "SELECT 
                disk_usage.serial_number, 
                machine.computer_name, 
                reportdata.long_username,
                disk_usage.applications_size,
                disk_usage.library_size, 
                disk_usage.users_size, 
                disk_usage.total_size,
                disk_usage.timestamp 
                FROM disk_usage
                LEFT JOIN machine ON disk_usage.serial_number = machine.serial_number
                LEFT JOIN reportdata ON disk_usage.serial_number = reportdata.serial_number
                WHERE disk_usage.serial_number <> ''
                ".get_machine_group_filter('AND');
        
        $results = $obj->query($sql);
        jsonView($results);
    }
    
    /**
     * Serve jsTree files
     *
     * @param string $file filename
     * @return void
     **/
    public function get_jstree_file($file = '')
    {
        if (!$file) {
            http_response_code(404);
            echo "File not found";
            exit;
        }
        
        // Sanitize filename to prevent directory traversal
        $file = preg_replace("/[^A-Za-z0-9_\-.]+/", '', basename($file));
        
        // Only allow specific file extensions
        $allowed_extensions = ['js', 'css'];
        $ext = pathinfo($file, PATHINFO_EXTENSION);
        
        if (!in_array($ext, $allowed_extensions)) {
            http_response_code(403);
            echo "File type not allowed";
            exit;
        }
        
        $filepath = $this->module_path . '/js/' . $file;
        
        // Double-check the file is within the expected directory
        if (!realpath($filepath) || strpos(realpath($filepath), realpath($this->module_path . '/js/')) !== 0) {
            http_response_code(403);
            echo "Access denied";
            exit;
        }
        
        if (file_exists($filepath)) {
            switch ($ext) {
                case 'js':
                    header('Content-Type: application/javascript');
                    header('Cache-Control: public, max-age=31536000');
                    break;
                case 'css':
                    header('Content-Type: text/css');
                    header('Cache-Control: public, max-age=31536000');
                    break;
                default:
                    header('Content-Type: text/plain');
            }
            
            header("Content-Security-Policy: default-src 'self' 'unsafe-inline';");
            echo file_get_contents($filepath);
        } else {
            http_response_code(404);
            echo "File not found";
        }
        exit;
    }
}
