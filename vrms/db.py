from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error: object | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def ensure_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL)
    _apply_migrations(conn)
    _seed_defaults(conn)
    conn.commit()
    conn.close()


def _seed_defaults(conn: sqlite3.Connection) -> None:
    roles = ["Administrator", "Manager", "Rental Staff"]
    for role_name in roles:
        conn.execute(
            "INSERT OR IGNORE INTO roles (role_name) VALUES (?)",
            (role_name,),
        )

    default_users = [
        ("admin", "admin123", "Administrator"),
        ("manager", "manager123", "Manager"),
        ("staff", "staff123", "Rental Staff"),
    ]
    for username, password_hash, role_name in default_users:
        conn.execute(
            """
            INSERT OR IGNORE INTO users (username, password_hash, is_active, role_id)
            VALUES (
                ?,
                ?,
                1,
                (SELECT role_id FROM roles WHERE role_name = ?)
            )
            """,
            (username, password_hash, role_name),
        )

    conn.execute(
        """
        INSERT OR IGNORE INTO rental_rates (rate_id, daily_rate, late_fee_rate, damage_policy_note)
        VALUES (1, 50.0, 15.0, 'Manual damage assessment by staff')
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO vehicle_categories (category_id, name, description, rate_id)
        VALUES (1, 'Economy', 'Small and fuel-efficient vehicles', 1)
        """
    )


def _apply_migrations(conn: sqlite3.Connection) -> None:
    rental_columns = {
        row[1]
        for row in conn.execute("PRAGMA table_info(rentals)").fetchall()
    }
    if "initial_condition" not in rental_columns:
        conn.execute("ALTER TABLE rentals ADD COLUMN initial_condition TEXT")


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS roles (
    role_id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    role_id INTEGER NOT NULL,
    FOREIGN KEY (role_id) REFERENCES roles(role_id)
);

CREATE TABLE IF NOT EXISTS rental_rates (
    rate_id INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_rate REAL NOT NULL CHECK (daily_rate >= 0),
    late_fee_rate REAL NOT NULL CHECK (late_fee_rate >= 0),
    damage_policy_note TEXT
);

CREATE TABLE IF NOT EXISTS vehicle_categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    rate_id INTEGER NOT NULL,
    FOREIGN KEY (rate_id) REFERENCES rental_rates(rate_id)
);

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_number TEXT NOT NULL UNIQUE,
    model TEXT NOT NULL,
    current_mileage INTEGER NOT NULL CHECK (current_mileage >= 0),
    status TEXT NOT NULL CHECK (status IN ('Available', 'Reserved', 'Rented', 'Maintenance')),
    category_id INTEGER NOT NULL,
    FOREIGN KEY (category_id) REFERENCES vehicle_categories(category_id)
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    address TEXT,
    license_number TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_date TEXT NOT NULL,
    planned_pickup_date TEXT NOT NULL,
    planned_return_date TEXT NOT NULL,
    estimated_cost REAL NOT NULL CHECK (estimated_cost >= 0),
    status TEXT NOT NULL CHECK (status IN ('Confirmed', 'Cancelled', 'ConvertedToRental', 'Closed')),
    customer_id INTEGER NOT NULL,
    vehicle_id INTEGER NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(vehicle_id)
);

CREATE TABLE IF NOT EXISTS rentals (
    rental_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actual_pickup_time TEXT NOT NULL,
    actual_return_time TEXT,
    initial_condition TEXT,
    start_mileage INTEGER NOT NULL CHECK (start_mileage >= 0),
    end_mileage INTEGER CHECK (end_mileage >= 0),
    final_cost REAL DEFAULT 0 CHECK (final_cost >= 0),
    status TEXT NOT NULL CHECK (status IN ('Active', 'Completed')),
    booking_id INTEGER NOT NULL UNIQUE,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS return_inspections (
    inspection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_condition TEXT NOT NULL,
    damage_notes TEXT,
    fuel_note TEXT,
    inspection_decision TEXT NOT NULL,
    rental_id INTEGER NOT NULL UNIQUE,
    FOREIGN KEY (rental_id) REFERENCES rentals(rental_id)
);

CREATE TABLE IF NOT EXISTS charges (
    charge_id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL CHECK (type IN ('BaseRental', 'LateFee', 'DamageFee', 'Other')),
    amount REAL NOT NULL CHECK (amount >= 0),
    description TEXT,
    rental_id INTEGER NOT NULL,
    FOREIGN KEY (rental_id) REFERENCES rentals(rental_id)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_type TEXT NOT NULL,
    action_time TEXT NOT NULL,
    target_entity TEXT NOT NULL,
    target_id TEXT NOT NULL,
    details TEXT,
    user_id INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);
"""
