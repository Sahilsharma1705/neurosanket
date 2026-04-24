-- SQLite schema for epilepsy.db

PRAGMA foreign_keys = ON;

-- Clinicians using the system
CREATE TABLE IF NOT EXISTS clinicians (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    degree TEXT,
    phone TEXT,
    gender TEXT,
    approval_status TEXT DEFAULT 'pending',
    is_active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Epilepsy patients
CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    gender TEXT NOT NULL,
    address TEXT,
    contact TEXT,
    epilepsy_status TEXT,
    blood_pressure TEXT,
    sugar_level TEXT,
    clinician_id INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Uploaded tests for each patient
CREATE TABLE IF NOT EXISTS tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    test_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
);


