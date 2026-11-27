<?php
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Capsule\Manager as Capsule;

class AddSizeIndexes extends Migration
{
    private $tableName = 'disk_usage';

    public function up()
    {
        $capsule = new Capsule();

        if (!$capsule::schema()->hasTable($this->tableName)) {
            return;
        }

        $existing = $this->indexNames($capsule);
        if ($existing === null) {
            // Fail the migration so it is not recorded and can be retried
            throw new \RuntimeException(
                'Unable to list indexes on disk_usage; aborting so migration can retry'
            );
        }

        $pending = [];
        foreach ([
            'disk_usage_library_size_index' => 'library_size',
            'disk_usage_users_size_index' => 'users_size',
            'disk_usage_applications_size_index' => 'applications_size',
            'disk_usage_total_size_index' => 'total_size',
        ] as $indexName => $column) {
            if (!$capsule::schema()->hasColumn($this->tableName, $column)) {
                continue;
            }
            $autoName = strtolower($this->tableName . '_' . $column . '_index');
            if (in_array(strtolower($indexName), $existing, true) ||
                in_array($autoName, $existing, true)) {
                continue;
            }
            $pending[$indexName] = $column;
        }

        if (!$pending) {
            return;
        }

        $capsule::schema()->table($this->tableName, function (Blueprint $table) use ($pending) {
            foreach ($pending as $indexName => $column) {
                $table->index($column, $indexName);
            }
        });
    }

    public function down()
    {
        $capsule = new Capsule();

        if (!$capsule::schema()->hasTable($this->tableName)) {
            return;
        }

        $existing = $this->indexNames($capsule);
        if ($existing === null) {
            return;
        }

        $toDrop = [];
        foreach ([
            'disk_usage_library_size_index',
            'disk_usage_users_size_index',
            'disk_usage_applications_size_index',
            'disk_usage_total_size_index',
        ] as $indexName) {
            if (in_array(strtolower($indexName), $existing, true)) {
                $toDrop[] = $indexName;
            }
        }

        if (!$toDrop) {
            return;
        }

        $capsule::schema()->table($this->tableName, function (Blueprint $table) use ($toDrop) {
            foreach ($toDrop as $indexName) {
                $table->dropIndex($indexName);
            }
        });
    }

    /**
     * Lowercased index names on this table (handles DB prefix).
     * Returns null if indexes cannot be listed.
     *
     * @return string[]|null
     */
    private function indexNames($capsule)
    {
        $connection = $capsule::connection();
        $prefixed = $connection->getTablePrefix() . $this->tableName;
        $names = [];

        try {
            if ($connection->getDriverName() === 'sqlite') {
                $rows = $connection->select("PRAGMA index_list(" . $connection->getPdo()->quote($prefixed) . ")");
                foreach ($rows as $row) {
                    $row = (array) $row;
                    if (!empty($row['name'])) {
                        $names[] = strtolower($row['name']);
                    }
                }
            } else {
                // MySQL / MariaDB
                $rows = $connection->select('SHOW INDEX FROM `' . str_replace('`', '``', $prefixed) . '`');
                foreach ($rows as $row) {
                    $row = (array) $row;
                    $key = $row['Key_name'] ?? $row['key_name'] ?? null;
                    if ($key !== null) {
                        $names[] = strtolower($key);
                    }
                }
            }
        } catch (\Exception $e) {
            return null;
        }

        return array_values(array_unique($names));
    }
}
