<?php
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Capsule\Manager as Capsule;

class DiskUsage extends Migration
{
    private $tableName = 'disk_usage';

    public function up()
    {
        $capsule = new Capsule();
        
        $capsule::schema()->create($this->tableName, function (Blueprint $table) {
            $table->increments('id');
            $table->string('serial_number');
            $table->bigInteger('timestamp')->default(0);
            $table->bigInteger('library_size')->default(0);
            $table->bigInteger('users_size')->default(0);
            $table->longText('data')->nullable();
            
            $table->index('serial_number');
            $table->index('timestamp');
        });
    }
    
    public function down()
    {
        $capsule = new Capsule();
        $capsule::schema()->dropIfExists($this->tableName);
    }
} 