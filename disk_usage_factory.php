<?php

/** @var \Illuminate\Database\Eloquent\Factory $factory */
$factory->define(Disk_usage_model::class, function (Faker\Generator $faker) {
    $library_size = $faker->numberBetween(500000, 20000000);
    $users_size = $faker->numberBetween(1000000, 50000000);
    $applications_size = $faker->numberBetween(2000000, 30000000);

    return [
        'timestamp' => $faker->dateTimeBetween('-1 year')->format('U'),
        'library_size' => $library_size,
        'users_size' => $users_size,
        'applications_size' => $applications_size,
        'total_size' => $library_size + $users_size + $applications_size,
        'data' => json_encode([
            'timestamp' => time(),
            'target_directories' => [
                [
                    'path' => '/Applications',
                    'size' => $applications_size,
                    'directories' => [],
                ],
                [
                    'path' => '/Library',
                    'size' => $library_size,
                    'directories' => [],
                ],
                [
                    'path' => '/Users',
                    'size' => $users_size,
                    'directories' => [],
                ],
            ],
        ]),
    ];
});
