<?php
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Capsule\Manager as Capsule;

class AddTotalSize extends Migration
{
    private $tableName = 'disk_usage';

    public function up()
    {
        $capsule = new Capsule();
        
        if ($capsule::schema()->hasTable($this->tableName) && 
            !$capsule::schema()->hasColumn($this->tableName, 'total_size')) {
            $capsule::schema()->table($this->tableName, function (Blueprint $table) {
                $table->bigInteger('total_size')->default(0)->after('users_size');
            });
            
            // Update existing records with calculated values
            $capsule::table($this->tableName)->update([
                'total_size' => $capsule::raw('library_size + users_size')
            ]);
        }
    }
    
    public function down()
    {
        $capsule = new Capsule();
        
        if ($capsule::schema()->hasTable($this->tableName) && 
            $capsule::schema()->hasColumn($this->tableName, 'total_size')) {
            $capsule::schema()->table($this->tableName, function (Blueprint $table) {
                $table->dropColumn('total_size');
            });
        }
    }
} 