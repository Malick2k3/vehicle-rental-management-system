from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import sqlite3
from typing import Any


@dataclass
class AuditEvent:
    action_type: str
    target_entity: str
    target_id: str
    details: str
    user_id: int


class UserRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def list_roles(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT role_id, role_name
            FROM roles
            ORDER BY role_name
            """
        ).fetchall()

    def list_all(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT u.user_id, u.username, u.is_active, r.role_name
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            ORDER BY u.user_id DESC
            """
        ).fetchall()

    def find_by_username(self, username: str) -> sqlite3.Row | None:
        return self.db.execute(
            """
            SELECT u.user_id, u.username, u.password_hash, u.is_active, r.role_name
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            WHERE u.username = ?
            """,
            (username,),
        ).fetchone()

    def create(self, username: str, password_hash: str, role_id: int, is_active: int = 1) -> None:
        self.db.execute(
            """
            INSERT INTO users (username, password_hash, is_active, role_id)
            VALUES (?, ?, ?, ?)
            """,
            (username, password_hash, is_active, role_id),
        )
        self.db.commit()

    def assign_role(self, user_id: int, role_id: int) -> None:
        self.db.execute(
            "UPDATE users SET role_id = ? WHERE user_id = ?",
            (role_id, user_id),
        )
        self.db.commit()


class VehicleRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def list_rates(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT rate_id, daily_rate, late_fee_rate, damage_policy_note
            FROM rental_rates
            ORDER BY rate_id
            """
        ).fetchall()

    def list_all(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT v.vehicle_id, v.registration_number, v.model, v.current_mileage, v.status,
                   c.name AS category_name, rr.daily_rate, rr.late_fee_rate
            FROM vehicles v
            JOIN vehicle_categories c ON c.category_id = v.category_id
            JOIN rental_rates rr ON rr.rate_id = c.rate_id
            ORDER BY v.vehicle_id DESC
            """
        ).fetchall()

    def search_catalog(
        self,
        category_id: int | None = None,
        status: str | None = None,
        max_daily_rate: float | None = None,
    ) -> list[sqlite3.Row]:
        params: list[Any] = []
        filters: list[str] = []
        if category_id:
            filters.append("v.category_id = ?")
            params.append(category_id)
        if status:
            filters.append("v.status = ?")
            params.append(status)
        if max_daily_rate is not None:
            filters.append("rr.daily_rate <= ?")
            params.append(max_daily_rate)
        where_clause = ""
        if filters:
            where_clause = "WHERE " + " AND ".join(filters)
        return self.db.execute(
            f"""
            SELECT v.vehicle_id, v.registration_number, v.model, v.current_mileage, v.status,
                   c.name AS category_name, rr.daily_rate, rr.late_fee_rate
            FROM vehicles v
            JOIN vehicle_categories c ON c.category_id = v.category_id
            JOIN rental_rates rr ON rr.rate_id = c.rate_id
            {where_clause}
            ORDER BY v.vehicle_id DESC
            """,
            params,
        ).fetchall()

    def list_categories(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT c.category_id, c.name, c.description, c.rate_id, rr.daily_rate, rr.late_fee_rate
            FROM vehicle_categories c
            JOIN rental_rates rr ON rr.rate_id = c.rate_id
            ORDER BY c.name
            """
        ).fetchall()

    def find_by_id(self, vehicle_id: int) -> sqlite3.Row | None:
        return self.db.execute(
            """
            SELECT v.vehicle_id, v.registration_number, v.model, v.current_mileage, v.status,
                   v.category_id, c.name AS category_name, rr.daily_rate, rr.late_fee_rate
            FROM vehicles v
            JOIN vehicle_categories c ON c.category_id = v.category_id
            JOIN rental_rates rr ON rr.rate_id = c.rate_id
            WHERE v.vehicle_id = ?
            """,
            (vehicle_id,),
        ).fetchone()

    def create(self, registration_number: str, model: str, current_mileage: int, category_id: int) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO vehicles (registration_number, model, current_mileage, status, category_id)
            VALUES (?, ?, ?, 'Available', ?)
            """,
            (registration_number, model, current_mileage, category_id),
        )
        self.db.commit()
        return int(cursor.lastrowid)

    def update(
        self,
        vehicle_id: int,
        registration_number: str,
        model: str,
        current_mileage: int,
        category_id: int,
        status: str,
    ) -> None:
        self.db.execute(
            """
            UPDATE vehicles
            SET registration_number = ?, model = ?, current_mileage = ?, category_id = ?, status = ?
            WHERE vehicle_id = ?
            """,
            (registration_number, model, current_mileage, category_id, status, vehicle_id),
        )
        self.db.commit()

    def create_category(self, name: str, description: str, rate_id: int) -> None:
        self.db.execute(
            """
            INSERT INTO vehicle_categories (name, description, rate_id)
            VALUES (?, ?, ?)
            """,
            (name, description, rate_id),
        )
        self.db.commit()

    def create_rate(self, daily_rate: float, late_fee_rate: float, damage_policy_note: str) -> None:
        self.db.execute(
            """
            INSERT INTO rental_rates (daily_rate, late_fee_rate, damage_policy_note)
            VALUES (?, ?, ?)
            """,
            (daily_rate, late_fee_rate, damage_policy_note),
        )
        self.db.commit()

    def search_available(
        self,
        pickup_date: str,
        return_date: str,
        category_id: int | None = None,
        max_daily_rate: float | None = None,
    ) -> list[sqlite3.Row]:
        params: list[Any] = []
        category_filter = ""
        rate_filter = ""
        if category_id:
            category_filter = "AND v.category_id = ?"
            params.append(category_id)
        if max_daily_rate is not None:
            rate_filter = "AND rr.daily_rate <= ?"
            params.append(max_daily_rate)
        params.extend([pickup_date, return_date])
        return self.db.execute(
            f"""
            SELECT v.vehicle_id, v.registration_number, v.model, v.current_mileage, v.status,
                   c.name AS category_name, rr.daily_rate
            FROM vehicles v
            JOIN vehicle_categories c ON c.category_id = v.category_id
            JOIN rental_rates rr ON rr.rate_id = c.rate_id
            WHERE v.status = 'Available'
              {category_filter}
              {rate_filter}
              AND NOT EXISTS (
                  SELECT 1
                  FROM bookings b
                  WHERE b.vehicle_id = v.vehicle_id
                    AND b.status IN ('Confirmed', 'ConvertedToRental')
                    AND NOT (b.planned_return_date < ? OR b.planned_pickup_date > ?)
              )
            ORDER BY v.vehicle_id
            """,
            params,
        ).fetchall()

    def get_usage_history(self, vehicle_id: int) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT r.rental_id, b.booking_id, c.full_name, b.planned_pickup_date, b.planned_return_date,
                   r.actual_pickup_time, r.actual_return_time, r.initial_condition, r.start_mileage,
                   r.end_mileage, r.final_cost, r.status AS rental_status,
                   ri.return_condition, ri.inspection_decision
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            JOIN customers c ON c.customer_id = b.customer_id
            LEFT JOIN return_inspections ri ON ri.rental_id = r.rental_id
            WHERE b.vehicle_id = ?
            ORDER BY r.actual_pickup_time DESC
            """,
            (vehicle_id,),
        ).fetchall()

    def update_status(self, vehicle_id: int, status: str) -> None:
        self.db.execute(
            "UPDATE vehicles SET status = ? WHERE vehicle_id = ?",
            (status, vehicle_id),
        )

    def update_mileage(self, vehicle_id: int, mileage: int) -> None:
        self.db.execute(
            "UPDATE vehicles SET current_mileage = ? WHERE vehicle_id = ?",
            (mileage, vehicle_id),
        )

    def has_active_rental(self, vehicle_id: int) -> bool:
        row = self.db.execute(
            """
            SELECT 1
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            WHERE b.vehicle_id = ? AND r.status = 'Active'
            LIMIT 1
            """,
            (vehicle_id,),
        ).fetchone()
        return row is not None

    def has_confirmed_booking(self, vehicle_id: int) -> bool:
        row = self.db.execute(
            """
            SELECT 1
            FROM bookings
            WHERE vehicle_id = ? AND status = 'Confirmed'
            LIMIT 1
            """,
            (vehicle_id,),
        ).fetchone()
        return row is not None


class CustomerRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def list_all(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT customer_id, full_name, phone, email, address, license_number
            FROM customers
            ORDER BY customer_id DESC
            """
        ).fetchall()

    def find_by_id(self, customer_id: int) -> sqlite3.Row | None:
        return self.db.execute(
            """
            SELECT customer_id, full_name, phone, email, address, license_number
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()

    def create(self, full_name: str, phone: str, email: str, address: str, license_number: str) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO customers (full_name, phone, email, address, license_number)
            VALUES (?, ?, ?, ?, ?)
            """,
            (full_name, phone, email, address, license_number),
        )
        self.db.commit()
        return int(cursor.lastrowid)

    def update(
        self,
        customer_id: int,
        full_name: str,
        phone: str,
        email: str,
        address: str,
        license_number: str,
    ) -> None:
        self.db.execute(
            """
            UPDATE customers
            SET full_name = ?, phone = ?, email = ?, address = ?, license_number = ?
            WHERE customer_id = ?
            """,
            (full_name, phone, email, address, license_number, customer_id),
        )
        self.db.commit()

    def get_rental_history(self, customer_id: int) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT r.rental_id, b.booking_id, v.registration_number, v.model,
                   b.planned_pickup_date, b.planned_return_date,
                   r.actual_pickup_time, r.actual_return_time, r.initial_condition,
                   r.start_mileage, r.end_mileage, r.final_cost, r.status AS rental_status,
                   ri.return_condition, ri.inspection_decision
            FROM bookings b
            LEFT JOIN rentals r ON r.booking_id = b.booking_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            LEFT JOIN return_inspections ri ON ri.rental_id = r.rental_id
            WHERE b.customer_id = ?
            ORDER BY b.booking_id DESC
            """,
            (customer_id,),
        ).fetchall()


class BookingRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def list_all(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT b.booking_id, b.planned_pickup_date, b.planned_return_date, b.estimated_cost, b.status,
                   c.full_name, v.registration_number, v.model
            FROM bookings b
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            ORDER BY b.booking_id DESC
            """
        ).fetchall()

    def has_overlap(self, vehicle_id: int, pickup_date: str, return_date: str) -> bool:
        row = self.db.execute(
            """
            SELECT 1
            FROM bookings
            WHERE vehicle_id = ?
              AND status IN ('Confirmed', 'ConvertedToRental')
              AND NOT (planned_return_date < ? OR planned_pickup_date > ?)
            LIMIT 1
            """,
            (vehicle_id, pickup_date, return_date),
        ).fetchone()
        return row is not None

    def has_overlap_excluding(
        self,
        booking_id: int,
        vehicle_id: int,
        pickup_date: str,
        return_date: str,
    ) -> bool:
        row = self.db.execute(
            """
            SELECT 1
            FROM bookings
            WHERE booking_id != ?
              AND vehicle_id = ?
              AND status IN ('Confirmed', 'ConvertedToRental')
              AND NOT (planned_return_date < ? OR planned_pickup_date > ?)
            LIMIT 1
            """,
            (booking_id, vehicle_id, pickup_date, return_date),
        ).fetchone()
        return row is not None

    def create(self, customer_id: int, vehicle_id: int, pickup_date: str, return_date: str, estimated_cost: float) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO bookings (
                booking_date,
                planned_pickup_date,
                planned_return_date,
                estimated_cost,
                status,
                customer_id,
                vehicle_id
            )
            VALUES (?, ?, ?, ?, 'Confirmed', ?, ?)
            """,
            (date.today().isoformat(), pickup_date, return_date, estimated_cost, customer_id, vehicle_id),
        )
        self.db.commit()
        return int(cursor.lastrowid)

    def list_confirmed(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT b.booking_id, b.planned_pickup_date, b.planned_return_date, b.estimated_cost,
                   c.full_name, v.registration_number, v.model
            FROM bookings b
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE b.status = 'Confirmed'
            ORDER BY b.planned_pickup_date
            """
        ).fetchall()

    def find_confirmed_by_id(self, booking_id: int) -> sqlite3.Row | None:
        return self.db.execute(
            """
            SELECT b.booking_id, b.planned_pickup_date, b.planned_return_date, b.estimated_cost,
                   b.customer_id, b.vehicle_id, c.full_name, v.registration_number, v.model, v.current_mileage
            FROM bookings b
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE b.booking_id = ? AND b.status = 'Confirmed'
            """,
            (booking_id,),
        ).fetchone()

    def update(
        self,
        booking_id: int,
        customer_id: int,
        vehicle_id: int,
        pickup_date: str,
        return_date: str,
        estimated_cost: float,
    ) -> None:
        self.db.execute(
            """
            UPDATE bookings
            SET customer_id = ?, vehicle_id = ?, planned_pickup_date = ?, planned_return_date = ?, estimated_cost = ?
            WHERE booking_id = ? AND status = 'Confirmed'
            """,
            (customer_id, vehicle_id, pickup_date, return_date, estimated_cost, booking_id),
        )

    def cancel(self, booking_id: int) -> None:
        self.db.execute(
            "UPDATE bookings SET status = 'Cancelled' WHERE booking_id = ? AND status = 'Confirmed'",
            (booking_id,),
        )

    def mark_converted(self, booking_id: int) -> None:
        self.db.execute(
            "UPDATE bookings SET status = 'ConvertedToRental' WHERE booking_id = ?",
            (booking_id,),
        )


class RentalRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def create_active(self, booking_id: int, pickup_time: str, start_mileage: int, initial_condition: str) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO rentals (actual_pickup_time, initial_condition, start_mileage, final_cost, status, booking_id)
            VALUES (?, ?, ?, 0, 'Active', ?)
            """,
            (pickup_time, initial_condition, start_mileage, booking_id),
        )
        return int(cursor.lastrowid)

    def list_active(self) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT r.rental_id, r.actual_pickup_time, r.start_mileage,
                   c.full_name, v.registration_number, v.model
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE r.status = 'Active'
            ORDER BY r.actual_pickup_time
            """
        ).fetchall()

    def find_active_by_id(self, rental_id: int) -> sqlite3.Row | None:
        return self.db.execute(
            """
            SELECT r.rental_id, r.actual_pickup_time, r.start_mileage, r.booking_id,
                   b.vehicle_id, c.full_name, v.registration_number, v.model, v.current_mileage
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE r.rental_id = ? AND r.status = 'Active'
            """,
            (rental_id,),
        ).fetchone()

    def complete_rental(
        self,
        rental_id: int,
        return_time: str,
        end_mileage: int,
        final_cost: float,
        return_condition: str,
        damage_notes: str,
        fuel_note: str,
        inspection_decision: str,
        charges: list[dict[str, Any]],
    ) -> None:
        self.db.execute(
            """
            UPDATE rentals
            SET actual_return_time = ?, end_mileage = ?, final_cost = ?, status = 'Completed'
            WHERE rental_id = ?
            """,
            (return_time, end_mileage, final_cost, rental_id),
        )
        self.db.execute(
            """
            INSERT INTO return_inspections (return_condition, damage_notes, fuel_note, inspection_decision, rental_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (return_condition, damage_notes, fuel_note, inspection_decision, rental_id),
        )
        self.db.execute("DELETE FROM charges WHERE rental_id = ?", (rental_id,))
        for charge in charges:
            self.db.execute(
                """
                INSERT INTO charges (type, amount, description, rental_id)
                VALUES (?, ?, ?, ?)
                """,
                (charge["type"], charge["amount"], charge["description"], rental_id),
            )


class AuditLogRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def record(self, event: AuditEvent) -> None:
        self.db.execute(
            """
            INSERT INTO audit_logs (action_type, action_time, target_entity, target_id, details, user_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event.action_type,
                datetime.now().isoformat(timespec="seconds"),
                event.target_entity,
                event.target_id,
                event.details,
                event.user_id,
            ),
        )

    def list_recent(self, limit: int = 25) -> list[sqlite3.Row]:
        return self.db.execute(
            """
            SELECT a.action_type, a.action_time, a.target_entity, a.target_id, a.details, u.username
            FROM audit_logs a
            JOIN users u ON u.user_id = a.user_id
            ORDER BY a.audit_id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
