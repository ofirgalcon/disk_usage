<?php
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Capsule\Manager as Capsule;

class AddApplicationsSize extends Migration
{
    private $tableName = 'disk_usage';

    public function up()
    {
        $capsule = new Capsule();

        if ($capsule::schema()->hasTable($this->tableName) &&
            !$capsule::schema()->hasColumn($this->tableName, 'applications_size')) {
            $capsule::schema()->table($this->tableName, function (Blueprint $table) {
                // No after() — not supported on SQLite; column order is irrelevant
                $table->bigInteger('applications_size')->default(0);
            });

            // Include applications in total (0 for existing rows until next client report)
            if ($capsule::schema()->hasColumn($this->tableName, 'total_size')) {
                $capsule::table($this->tableName)->update([
                    'total_size' => $capsule::raw('library_size + users_size + applications_size')
                ]);
            }
        }
    }

    public function down()
    {
        $capsule = new Capsule();

        if ($capsule::schema()->hasTable($this->tableName) &&
            $capsule::schema()->hasColumn($this->tableName, 'applications_size')) {
            if ($capsule::schema()->hasColumn($this->tableName, 'total_size')) {
                $capsule::table($this->tableName)->update([
                    'total_size' => $capsule::raw('library_size + users_size')
                ]);
            }

            $capsule::schema()->table($this->tableName, function (Blueprint $table) {
                $table->dropColumn('applications_size');
            });
        }
    }
}
