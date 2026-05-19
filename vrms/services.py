from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import ceil
import sqlite3

from .repositories import (
    AuditEvent,
    AuditLogRepository,
    BookingRepository,
    CustomerRepository,
    RentalRepository,
    UserRepository,
    VehicleRepository,
)


class ValidationError(Exception):
    pass


@dataclass
class SessionUser:
    user_id: int
    username: str
    role_name: str


class AuthService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.user_repository = UserRepository(db)

    def authenticate(self, username: str, password: str) -> SessionUser:
        user = self.user_repository.find_by_username(username)
        if user is None or user["password_hash"] != password or not user["is_active"]:
            raise ValidationError("Invalid username or password.")
        return SessionUser(
            user_id=int(user["user_id"]),
            username=str(user["username"]),
            role_name=str(user["role_name"]),
        )


class PricingService:
    def calculate_estimated_cost(self, daily_rate: float, pickup_date: str, return_date: str) -> float:
        duration_days = self._inclusive_days(pickup_date, return_date)
        return round(duration_days * daily_rate, 2)

    def calculate_final_cost(
        self,
        daily_rate: float,
        late_fee_rate: float,
        pickup_time: str,
        return_time: str,
        extra_damage_fee: float,
    ) -> tuple[float, list[dict[str, object]]]:
        start_dt = datetime.fromisoformat(pickup_time)
        end_dt = datetime.fromisoformat(return_time)
        duration_days = max(1, ceil((end_dt - start_dt).total_seconds() / 86400))
        base_amount = round(duration_days * daily_rate, 2)
        charges = [
            {"type": "BaseRental", "amount": base_amount, "description": f"{duration_days} rental day(s)"},
        ]
        if duration_days > 1:
            late_amount = round((duration_days - 1) * late_fee_rate, 2)
            if late_amount > 0:
                charges.append(
                    {"type": "LateFee", "amount": late_amount, "description": "Extended rental duration"}
                )
        if extra_damage_fee > 0:
            charges.append(
                {"type": "DamageFee", "amount": round(extra_damage_fee, 2), "description": "Damage assessment"}
            )
        total = round(sum(float(charge["amount"]) for charge in charges), 2)
        return total, charges

    @staticmethod
    def _inclusive_days(pickup_date: str, return_date: str) -> int:
        start_date = datetime.fromisoformat(pickup_date).date()
        end_date = datetime.fromisoformat(return_date).date()
        days = (end_date - start_date).days
        if days <= 0:
            raise ValidationError("Return date must be after pickup date.")
        return days


class BookingService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.vehicle_repository = VehicleRepository(db)
        self.customer_repository = CustomerRepository(db)
        self.booking_repository = BookingRepository(db)
        self.audit_repository = AuditLogRepository(db)
        self.pricing_service = PricingService()

    def create_booking(
        self,
        user_id: int,
        customer_id: int,
        vehicle_id: int,
        pickup_date: str,
        return_date: str,
    ) -> int:
        customer = self.customer_repository.find_by_id(customer_id)
        if customer is None:
            raise ValidationError("Customer does not exist.")

        vehicle = self.vehicle_repository.find_by_id(vehicle_id)
        if vehicle is None:
            raise ValidationError("Vehicle does not exist.")
        if vehicle["status"] != "Available":
            raise ValidationError("Only available vehicles can be booked.")

        if self.booking_repository.has_overlap(vehicle_id, pickup_date, return_date):
            raise ValidationError("The vehicle is already booked for the selected period.")

        estimated_cost = self.pricing_service.calculate_estimated_cost(
            float(vehicle["daily_rate"]), pickup_date, return_date
        )
        booking_id = self.booking_repository.create(
            customer_id, vehicle_id, pickup_date, return_date, estimated_cost
        )
        self.vehicle_repository.update_status(vehicle_id, "Reserved")
        self.audit_repository.record(
            AuditEvent(
                action_type="CREATE_BOOKING",
                target_entity="Booking",
                target_id=str(booking_id),
                details=f"Vehicle {vehicle_id} booked for customer {customer_id}",
                user_id=user_id,
            )
        )
        self.db.commit()
        return booking_id

    def modify_booking(
        self,
        user_id: int,
        booking_id: int,
        customer_id: int,
        vehicle_id: int,
        pickup_date: str,
        return_date: str,
    ) -> None:
        booking = self.booking_repository.find_confirmed_by_id(booking_id)
        if booking is None:
            raise ValidationError("Only confirmed bookings can be modified.")

        customer = self.customer_repository.find_by_id(customer_id)
        if customer is None:
            raise ValidationError("Customer does not exist.")

        vehicle = self.vehicle_repository.find_by_id(vehicle_id)
        if vehicle is None:
            raise ValidationError("Vehicle does not exist.")
        if vehicle_id != int(booking["vehicle_id"]) and vehicle["status"] != "Available":
            raise ValidationError("Only available vehicles can be assigned to a booking.")

        if self.booking_repository.has_overlap_excluding(booking_id, vehicle_id, pickup_date, return_date):
            raise ValidationError("The selected vehicle is already booked for the revised period.")

        estimated_cost = self.pricing_service.calculate_estimated_cost(
            float(vehicle["daily_rate"]), pickup_date, return_date
        )
        old_vehicle_id = int(booking["vehicle_id"])
        self.booking_repository.update(
            booking_id, customer_id, vehicle_id, pickup_date, return_date, estimated_cost
        )
        self._sync_vehicle_status(old_vehicle_id)
        self.vehicle_repository.update_status(vehicle_id, "Reserved")
        self.audit_repository.record(
            AuditEvent(
                action_type="MODIFY_BOOKING",
                target_entity="Booking",
                target_id=str(booking_id),
                details=f"Booking updated to vehicle {vehicle_id} for customer {customer_id}",
                user_id=user_id,
            )
        )
        self.db.commit()

    def cancel_booking(self, user_id: int, booking_id: int) -> None:
        booking = self.booking_repository.find_confirmed_by_id(booking_id)
        if booking is None:
            raise ValidationError("Only confirmed bookings can be cancelled.")

        self.booking_repository.cancel(booking_id)
        self._sync_vehicle_status(int(booking["vehicle_id"]))
        self.audit_repository.record(
            AuditEvent(
                action_type="CANCEL_BOOKING",
                target_entity="Booking",
                target_id=str(booking_id),
                details="Booking cancelled before pickup",
                user_id=user_id,
            )
        )
        self.db.commit()

    def _sync_vehicle_status(self, vehicle_id: int) -> None:
        vehicle = self.vehicle_repository.find_by_id(vehicle_id)
        if vehicle is None or vehicle["status"] == "Maintenance":
            return
        if self.vehicle_repository.has_active_rental(vehicle_id):
            self.vehicle_repository.update_status(vehicle_id, "Rented")
        elif self.vehicle_repository.has_confirmed_booking(vehicle_id):
            self.vehicle_repository.update_status(vehicle_id, "Reserved")
        else:
            self.vehicle_repository.update_status(vehicle_id, "Available")


class RentalService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db
        self.vehicle_repository = VehicleRepository(db)
        self.booking_repository = BookingRepository(db)
        self.rental_repository = RentalRepository(db)
        self.audit_repository = AuditLogRepository(db)
        self.pricing_service = PricingService()

    def process_pickup(
        self,
        user_id: int,
        booking_id: int,
        pickup_time: str,
        start_mileage: int,
        initial_condition: str,
    ) -> int:
        booking = self.booking_repository.find_confirmed_by_id(booking_id)
        if booking is None:
            raise ValidationError("Booking is not available for pickup.")
        if start_mileage < int(booking["current_mileage"]):
            raise ValidationError("Pickup mileage cannot be lower than the recorded vehicle mileage.")
        if not initial_condition.strip():
            raise ValidationError("Initial vehicle condition is required at pickup.")

        rental_id = self.rental_repository.create_active(booking_id, pickup_time, start_mileage, initial_condition.strip())
        self.booking_repository.mark_converted(booking_id)
        self.vehicle_repository.update_status(int(booking["vehicle_id"]), "Rented")
        self.vehicle_repository.update_mileage(int(booking["vehicle_id"]), start_mileage)
        self.audit_repository.record(
            AuditEvent(
                action_type="PROCESS_PICKUP",
                target_entity="Rental",
                target_id=str(rental_id),
                details=f"Booking {booking_id} converted to active rental with condition '{initial_condition.strip()}'",
                user_id=user_id,
            )
        )
        self.db.commit()
        return rental_id

    def process_return(
        self,
        user_id: int,
        rental_id: int,
        return_time: str,
        end_mileage: int,
        return_condition: str,
        damage_notes: str,
        fuel_note: str,
        extra_damage_fee: float,
    ) -> tuple[float, str]:
        rental = self.rental_repository.find_active_by_id(rental_id)
        if rental is None:
            raise ValidationError("Rental is not active or does not exist.")
        if end_mileage < int(rental["start_mileage"]):
            raise ValidationError("Return mileage cannot be lower than pickup mileage.")

        vehicle = self.vehicle_repository.find_by_id(int(rental["vehicle_id"]))
        if vehicle is None:
            raise ValidationError("Vehicle does not exist.")

        final_cost, charges = self.pricing_service.calculate_final_cost(
            float(vehicle["daily_rate"]),
            float(vehicle["late_fee_rate"]),
            str(rental["actual_pickup_time"]),
            return_time,
            extra_damage_fee,
        )
        inspection_decision = "Maintenance" if return_condition.lower() != "good" or damage_notes.strip() else "Available"
        self.rental_repository.complete_rental(
            rental_id=rental_id,
            return_time=return_time,
            end_mileage=end_mileage,
            final_cost=final_cost,
            return_condition=return_condition,
            damage_notes=damage_notes,
            fuel_note=fuel_note,
            inspection_decision=inspection_decision,
            charges=charges,
        )
        self.vehicle_repository.update_status(int(rental["vehicle_id"]), inspection_decision)
        self.vehicle_repository.update_mileage(int(rental["vehicle_id"]), end_mileage)
        self.audit_repository.record(
            AuditEvent(
                action_type="PROCESS_RETURN",
                target_entity="Rental",
                target_id=str(rental_id),
                details=f"Rental completed with vehicle status {inspection_decision}",
                user_id=user_id,
            )
        )
        self.db.commit()
        return final_cost, inspection_decision


class ReportService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def get_dashboard_summary(self) -> dict[str, float]:
        active_rentals = self.db.execute(
            "SELECT COUNT(*) AS total FROM rentals WHERE status = 'Active'"
        ).fetchone()["total"]
        confirmed_bookings = self.db.execute(
            "SELECT COUNT(*) AS total FROM bookings WHERE status = 'Confirmed'"
        ).fetchone()["total"]
        available_vehicles = self.db.execute(
            "SELECT COUNT(*) AS total FROM vehicles WHERE status = 'Available'"
        ).fetchone()["total"]
        revenue = self.db.execute(
            "SELECT COALESCE(SUM(final_cost), 0) AS total FROM rentals WHERE status = 'Completed'"
        ).fetchone()["total"]
        return {
            "active_rentals": float(active_rentals),
            "confirmed_bookings": float(confirmed_bookings),
            "available_vehicles": float(available_vehicles),
            "revenue": float(revenue),
        }

    def get_management_report(self, start_date: str | None = None, end_date: str | None = None) -> dict[str, object]:
        date_filter = ""
        params: list[str] = []
        if start_date and end_date:
            date_filter = "WHERE date(r.actual_return_time) BETWEEN ? AND ?"
            params.extend([start_date, end_date])

        completed_row = self.db.execute(
            f"""
            SELECT COUNT(*) AS completed_rentals,
                   COALESCE(SUM(r.final_cost), 0) AS revenue
            FROM rentals r
            {date_filter}
            """,
            params,
        ).fetchone()

        usage_rows = self.db.execute(
            f"""
            SELECT v.registration_number, v.model, COUNT(r.rental_id) AS rental_count,
                   COALESCE(SUM(r.final_cost), 0) AS revenue
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            {date_filter}
            GROUP BY v.vehicle_id, v.registration_number, v.model
            ORDER BY rental_count DESC, revenue DESC, v.registration_number
            """,
            params,
        ).fetchall()

        active_rows = self.db.execute(
            """
            SELECT r.rental_id, c.full_name, v.registration_number, v.model, r.actual_pickup_time, r.start_mileage
            FROM rentals r
            JOIN bookings b ON b.booking_id = r.booking_id
            JOIN customers c ON c.customer_id = b.customer_id
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE r.status = 'Active'
            ORDER BY r.actual_pickup_time
            """
        ).fetchall()

        summary = self.get_dashboard_summary()
        return {
            "summary": {
                **summary,
                "completed_rentals": float(completed_row["completed_rentals"]),
                "period_revenue": float(completed_row["revenue"]),
                "vehicles_used": float(len(usage_rows)),
            },
            "usage_rows": usage_rows,
            "active_rows": active_rows,
        }


class VehicleManagementService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.vehicle_repository = VehicleRepository(db)
        self.audit_repository = AuditLogRepository(db)

    def create_vehicle(
        self,
        user_id: int,
        registration_number: str,
        model: str,
        current_mileage: int,
        category_id: int,
    ) -> None:
        if not registration_number.strip() or not model.strip():
            raise ValidationError("Registration number and model are required.")
        vehicle_id = self.vehicle_repository.create(registration_number.strip(), model.strip(), current_mileage, category_id)
        self.audit_repository.record(
            AuditEvent(
                action_type="CREATE_VEHICLE",
                target_entity="Vehicle",
                target_id=str(vehicle_id),
                details=f"Vehicle {registration_number.strip()} created",
                user_id=user_id,
            )
        )
        self.vehicle_repository.db.commit()

    def update_vehicle(
        self,
        user_id: int,
        vehicle_id: int,
        registration_number: str,
        model: str,
        current_mileage: int,
        category_id: int,
        status: str,
    ) -> None:
        if not registration_number.strip() or not model.strip():
            raise ValidationError("Registration number and model are required.")
        self.vehicle_repository.update(
            vehicle_id,
            registration_number.strip(),
            model.strip(),
            current_mileage,
            category_id,
            status,
        )
        self.audit_repository.record(
            AuditEvent(
                action_type="UPDATE_VEHICLE",
                target_entity="Vehicle",
                target_id=str(vehicle_id),
                details=f"Vehicle updated with status {status}",
                user_id=user_id,
            )
        )
        self.vehicle_repository.db.commit()


class CustomerManagementService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.customer_repository = CustomerRepository(db)
        self.audit_repository = AuditLogRepository(db)

    def create_customer(
        self,
        user_id: int,
        full_name: str,
        phone: str,
        email: str,
        address: str,
        license_number: str,
    ) -> None:
        if not full_name.strip() or not phone.strip() or not license_number.strip():
            raise ValidationError("Full name, phone, and license number are required.")
        customer_id = self.customer_repository.create(
            full_name.strip(),
            phone.strip(),
            email.strip(),
            address.strip(),
            license_number.strip(),
        )
        self.audit_repository.record(
            AuditEvent(
                action_type="CREATE_CUSTOMER",
                target_entity="Customer",
                target_id=str(customer_id),
                details=f"Customer {full_name.strip()} created",
                user_id=user_id,
            )
        )
        self.customer_repository.db.commit()

    def update_customer(
        self,
        user_id: int,
        customer_id: int,
        full_name: str,
        phone: str,
        email: str,
        address: str,
        license_number: str,
    ) -> None:
        if not full_name.strip() or not phone.strip() or not license_number.strip():
            raise ValidationError("Full name, phone, and license number are required.")
        self.customer_repository.update(
            customer_id,
            full_name.strip(),
            phone.strip(),
            email.strip(),
            address.strip(),
            license_number.strip(),
        )
        self.audit_repository.record(
            AuditEvent(
                action_type="UPDATE_CUSTOMER",
                target_entity="Customer",
                target_id=str(customer_id),
                details=f"Customer {full_name.strip()} updated",
                user_id=user_id,
            )
        )
        self.customer_repository.db.commit()


class UserAdministrationService:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.user_repository = UserRepository(db)

    def create_user(self, username: str, password: str, role_id: int) -> None:
        if not username or not password:
            raise ValidationError("Username and password are required.")
        self.user_repository.create(username, password, role_id)

    def assign_role(self, user_id: int, role_id: int) -> None:
        self.user_repository.assign_role(user_id, role_id)
