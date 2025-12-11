-- UCSD Traffic Simulation Database Schema
-- PostgreSQL with TimescaleDB

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;
-- Note: PostGIS removed - using simple lat/lng columns instead

-- ============================================
-- PARKING DATA TABLES
-- ============================================

-- Parking lot metadata (static)
CREATE TABLE IF NOT EXISTS parking_lots (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    latitude DECIMAL(10, 7),
    longitude DECIMAL(10, 7),
    total_capacity INTEGER,
    lot_type VARCHAR(20),  -- 'S' (Student), 'B' (Staff), 'V' (Visitor), 'A' (Any)
    is_structure BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Historical parking availability (time-series)
CREATE TABLE IF NOT EXISTS parking_availability (
    time TIMESTAMPTZ NOT NULL,
    lot_id VARCHAR(50) REFERENCES parking_lots(id),
    available_spaces INTEGER,
    percent_full DECIMAL(5,2),
    source VARCHAR(20) DEFAULT 'api',  -- 'api', 'scraped', 'synthetic'
    PRIMARY KEY (time, lot_id)
);

-- Convert to hypertable for time-series optimization
SELECT create_hypertable('parking_availability', 'time', if_not_exists => TRUE);

-- Create index for common queries
CREATE INDEX IF NOT EXISTS idx_parking_availability_lot_time
ON parking_availability (lot_id, time DESC);

-- ============================================
-- PREDICTION TABLES
-- ============================================

-- Parking predictions
CREATE TABLE IF NOT EXISTS parking_predictions (
    id SERIAL,
    lot_id VARCHAR(50) REFERENCES parking_lots(id),
    prediction_time TIMESTAMPTZ NOT NULL,
    predicted_available INTEGER,
    predicted_percent_full DECIMAL(5,2),
    confidence_lower DECIMAL(5,2),
    confidence_upper DECIMAL(5,2),
    model_version VARCHAR(50),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (id, prediction_time)
);

SELECT create_hypertable('parking_predictions', 'prediction_time', if_not_exists => TRUE);

-- ============================================
-- SIMULATION TABLES
-- ============================================

-- Simulation configurations
CREATE TABLE IF NOT EXISTS simulation_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    network_version VARCHAR(50),
    traffic_pattern JSONB,
    is_default BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- SEED DATA: UCSD Parking Lots
-- ============================================

INSERT INTO parking_lots (id, name, latitude, longitude, total_capacity, lot_type, is_structure)
VALUES
    ('P502', 'Hopkins Parking Structure', 32.8756, -117.2353, 1200, 'S', true),
    ('P704', 'Pangea Parking Structure', 32.8825, -117.2420, 800, 'S', true),
    ('P702', 'Gilman Parking Structure', 32.8789, -117.2345, 1500, 'S', true),
    ('P406', 'Osler Parking Structure', 32.8745, -117.2310, 900, 'B', true),
    ('P208', 'Lot P208', 32.8810, -117.2380, 200, 'S', false),
    ('P103', 'Lot P103', 32.8720, -117.2290, 150, 'V', false)
ON CONFLICT (id) DO NOTHING;

-- Create default simulation config
INSERT INTO simulation_configs (name, description, is_default, traffic_pattern)
VALUES (
    'Default UCSD Simulation',
    'Standard weekday traffic simulation for UCSD campus',
    true,
    '{"base_vehicles": 500, "peak_multiplier": 2.0, "weekend_factor": 0.35}'::jsonb
)
ON CONFLICT DO NOTHING;
