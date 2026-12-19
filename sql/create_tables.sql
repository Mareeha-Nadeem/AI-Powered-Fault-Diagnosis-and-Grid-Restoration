CREATE DATABASE IF NOT EXISTS gridsentinel CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE gridsentinel;

CREATE TABLE IF NOT EXISTS scenario_runs (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    scenario VARCHAR(80) NOT NULL,
    timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    converged BOOLEAN NOT NULL,
    result_json JSON NOT NULL,
    INDEX ix_scenario_runs_scenario (scenario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
