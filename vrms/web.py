from __future__ import annotations

from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .auth import login_required, roles_required
from .db import get_db
from .repositories import BookingRepository, CustomerRepository, RentalRepository, UserRepository, VehicleRepository
from .services import (
    BookingService,
    CustomerManagementService,
    RentalService,
    ReportService,
    UserAdministrationService,
    ValidationError,
    VehicleManagementService,
)


web_bp = Blueprint("web", __name__)


@web_bp.route("/dashboard")
@login_required
def dashboard():
    summary = ReportService(get_db()).get_dashboard_summary()
    return render_template("dashboard.html", summary=summary)


@web_bp.route("/reference-data", methods=["GET", "POST"])
@login_required
@roles_required("Administrator")
def reference_data():
    db = get_db()
    vehicle_repository = VehicleRepository(db)
    action = request.form.get("action", "")
    if request.method == "POST":
        try:
            if action == "create_category":
                vehicle_repository.create_category(
                    request.form.get("name", "").strip(),
                    request.form.get("description", "").strip(),
                    int(request.form.get("rate_id", "0")),
                )
                flash("Vehicle category added successfully.", "success")
            elif action == "create_rate":
                vehicle_repository.create_rate(
                    float(request.form.get("daily_rate", "0") or 0),
                    float(request.form.get("late_fee_rate", "0") or 0),
                    request.form.get("damage_policy_note", "").strip(),
                )
                flash("Rental rate added successfully.", "success")
            return redirect(url_for("web.reference_data"))
        except Exception as exc:
            flash(f"Reference data could not be saved: {exc}", "error")
    return render_template(
        "reference_data.html",
        categories=vehicle_repository.list_categories(),
        rates=vehicle_repository.list_rates(),
    )


@web_bp.route("/users", methods=["GET", "POST"])
@login_required
@roles_required("Administrator")
def users():
    db = get_db()
    user_repository = UserRepository(db)
    admin_service = UserAdministrationService(db)
    action = request.form.get("action", "")
    if request.method == "POST":
        try:
            if action == "create_user":
                admin_service.create_user(
                    request.form.get("username", "").strip(),
                    request.form.get("password", ""),
                    int(request.form.get("role_id", "0")),
                )
                flash("User added successfully.", "success")
            elif action == "assign_role":
                admin_service.assign_role(
                    int(request.form.get("user_id", "0")),
                    int(request.form.get("role_id", "0")),
                )
                flash("Role assignment updated successfully.", "success")
            return redirect(url_for("web.users"))
        except ValidationError as exc:
            flash(str(exc), "error")
        except Exception as exc:
            flash(f"User management action failed: {exc}", "error")
    return render_template(
        "users.html",
        users=user_repository.list_all(),
        roles=user_repository.list_roles(),
    )


@web_bp.route("/vehicles", methods=["GET", "POST"])
@login_required
@roles_required("Administrator", "Rental Staff")
def vehicles():
    db = get_db()
    vehicle_repository = VehicleRepository(db)
    vehicle_service = VehicleManagementService(db)
    categories = vehicle_repository.list_categories()
    category_id = request.values.get("category_id", "")
    status = request.values.get("status", "")
    max_daily_rate = request.values.get("max_daily_rate", "")
    if request.method == "POST":
        try:
            action = request.form.get("action", "create_vehicle")
            if action == "create_vehicle":
                vehicle_service.create_vehicle(
                    user_id=int(session["user_id"]),
                    registration_number=request.form.get("registration_number", ""),
                    model=request.form.get("model", ""),
                    current_mileage=int(request.form.get("current_mileage", "0")),
                    category_id=int(request.form.get("category_id", "0")),
                )
                flash("Vehicle added successfully.", "success")
            elif action == "update_vehicle":
                vehicle_service.update_vehicle(
                    user_id=int(session["user_id"]),
                    vehicle_id=int(request.form.get("vehicle_id", "0")),
                    registration_number=request.form.get("registration_number", ""),
                    model=request.form.get("model", ""),
                    current_mileage=int(request.form.get("current_mileage", "0")),
                    category_id=int(request.form.get("category_id", "0")),
                    status=request.form.get("status", ""),
                )
                flash("Vehicle updated successfully.", "success")
            return redirect(url_for("web.vehicles"))
        except ValidationError as exc:
            flash(str(exc), "error")
        except Exception as exc:
            flash(f"Vehicle could not be saved: {exc}", "error")
    if category_id or status or max_daily_rate:
        vehicles_list = vehicle_repository.search_catalog(
            category_id=int(category_id) if category_id else None,
            status=status or None,
            max_daily_rate=float(max_daily_rate) if max_daily_rate else None,
        )
    else:
        vehicles_list = vehicle_repository.list_all()
    return render_template(
        "vehicles.html",
        vehicles=vehicles_list,
        categories=categories,
        filters={"category_id": category_id, "status": status, "max_daily_rate": max_daily_rate},
        vehicle_statuses=["Available", "Reserved", "Rented", "Maintenance"],
    )


@web_bp.route("/customers", methods=["GET", "POST"])
@login_required
@roles_required("Administrator", "Rental Staff")
def customers():
    db = get_db()
    customer_repository = CustomerRepository(db)
    customer_service = CustomerManagementService(db)
    if request.method == "POST":
        try:
            action = request.form.get("action", "create_customer")
            if action == "create_customer":
                customer_service.create_customer(
                    user_id=int(session["user_id"]),
                    full_name=request.form.get("full_name", ""),
                    phone=request.form.get("phone", ""),
                    email=request.form.get("email", ""),
                    address=request.form.get("address", ""),
                    license_number=request.form.get("license_number", ""),
                )
                flash("Customer added successfully.", "success")
            elif action == "update_customer":
                customer_service.update_customer(
                    user_id=int(session["user_id"]),
                    customer_id=int(request.form.get("customer_id", "0")),
                    full_name=request.form.get("full_name", ""),
                    phone=request.form.get("phone", ""),
                    email=request.form.get("email", ""),
                    address=request.form.get("address", ""),
                    license_number=request.form.get("license_number", ""),
                )
                flash("Customer updated successfully.", "success")
            return redirect(url_for("web.customers"))
        except ValidationError as exc:
            flash(str(exc), "error")
        except Exception as exc:
            flash(f"Customer could not be saved: {exc}", "error")
    customers_list = customer_repository.list_all()
    return render_template("customers.html", customers=customers_list)


@web_bp.route("/bookings", methods=["GET", "POST"])
@login_required
@roles_required("Administrator", "Rental Staff")
def bookings():
    db = get_db()
    vehicle_repository = VehicleRepository(db)
    customer_repository = CustomerRepository(db)
    booking_repository = BookingRepository(db)

    pickup_date = request.values.get("pickup_date", "")
    return_date = request.values.get("return_date", "")
    category_id = request.values.get("category_id", "")
    max_daily_rate = request.values.get("max_daily_rate", "")
    available_vehicles = []
    if pickup_date and return_date:
        available_vehicles = vehicle_repository.search_available(
            pickup_date,
            return_date,
            int(category_id) if category_id else None,
            float(max_daily_rate) if max_daily_rate else None,
        )

    if request.method == "POST":
        booking_service = BookingService(db)
        try:
            action = request.form.get("action", "create_booking")
            if action == "create_booking":
                booking_id = booking_service.create_booking(
                    user_id=int(session["user_id"]),
                    customer_id=int(request.form.get("customer_id", "0")),
                    vehicle_id=int(request.form.get("vehicle_id", "0")),
                    pickup_date=request.form.get("pickup_date", ""),
                    return_date=request.form.get("return_date", ""),
                )
                flash(f"Booking {booking_id} created successfully.", "success")
            elif action == "modify_booking":
                booking_service.modify_booking(
                    user_id=int(session["user_id"]),
                    booking_id=int(request.form.get("booking_id", "0")),
                    customer_id=int(request.form.get("customer_id", "0")),
                    vehicle_id=int(request.form.get("vehicle_id", "0")),
                    pickup_date=request.form.get("pickup_date", ""),
                    return_date=request.form.get("return_date", ""),
                )
                flash("Booking updated successfully.", "success")
            elif action == "cancel_booking":
                booking_service.cancel_booking(
                    user_id=int(session["user_id"]),
                    booking_id=int(request.form.get("booking_id", "0")),
                )
                flash("Booking cancelled successfully.", "success")
            return redirect(url_for("web.bookings"))
        except ValidationError as exc:
            flash(str(exc), "error")

    return render_template(
        "bookings.html",
        customers=customer_repository.list_all(),
        categories=vehicle_repository.list_categories(),
        available_vehicles=available_vehicles,
        confirmed_bookings=booking_repository.list_confirmed(),
        all_bookings=booking_repository.list_all(),
        filters={
            "pickup_date": pickup_date,
            "return_date": return_date,
            "category_id": category_id,
            "max_daily_rate": max_daily_rate,
        },
    )


@web_bp.route("/pickups", methods=["GET", "POST"])
@login_required
@roles_required("Administrator", "Rental Staff")
def pickups():
    db = get_db()
    booking_repository = BookingRepository(db)
    if request.method == "POST":
        rental_service = RentalService(db)
        try:
            rental_id = rental_service.process_pickup(
                user_id=int(session["user_id"]),
                booking_id=int(request.form.get("booking_id", "0")),
                pickup_time=request.form.get("pickup_time", ""),
                start_mileage=int(request.form.get("start_mileage", "0")),
                initial_condition=request.form.get("initial_condition", ""),
            )
            flash(f"Pickup processed successfully. Rental {rental_id} is now active.", "success")
            return redirect(url_for("web.pickups"))
        except ValidationError as exc:
            flash(str(exc), "error")

    return render_template(
        "pickups.html",
        confirmed_bookings=booking_repository.list_confirmed(),
        now_iso=datetime.now().isoformat(timespec="minutes"),
    )


@web_bp.route("/returns", methods=["GET", "POST"])
@login_required
@roles_required("Administrator", "Rental Staff")
def returns():
    db = get_db()
    rental_repository = RentalRepository(db)
    if request.method == "POST":
        rental_service = RentalService(db)
        try:
            final_cost, next_status = rental_service.process_return(
                user_id=int(session["user_id"]),
                rental_id=int(request.form.get("rental_id", "0")),
                return_time=request.form.get("return_time", ""),
                end_mileage=int(request.form.get("end_mileage", "0")),
                return_condition=request.form.get("return_condition", ""),
                damage_notes=request.form.get("damage_notes", "").strip(),
                fuel_note=request.form.get("fuel_note", "").strip(),
                extra_damage_fee=float(request.form.get("extra_damage_fee", "0") or 0),
            )
            flash(
                f"Return processed successfully. Final cost: {final_cost:.2f}. Vehicle status: {next_status}.",
                "success",
            )
            return redirect(url_for("web.returns"))
        except ValidationError as exc:
            flash(str(exc), "error")

    return render_template(
        "returns.html",
        active_rentals=rental_repository.list_active(),
        now_iso=datetime.now().isoformat(timespec="minutes"),
    )


@web_bp.route("/reports")
@login_required
@roles_required("Administrator", "Manager")
def reports():
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    report = ReportService(get_db()).get_management_report(start_date or None, end_date or None)
    return render_template("reports.html", report=report, filters={"start_date": start_date, "end_date": end_date})


@web_bp.route("/customer-history")
@login_required
@roles_required("Administrator", "Rental Staff")
def customer_history():
    db = get_db()
    customer_repository = CustomerRepository(db)
    customer_id = request.args.get("customer_id", "")
    history_rows = []
    selected_customer = None
    if customer_id:
        history_rows = customer_repository.get_rental_history(int(customer_id))
        selected_customer = customer_repository.find_by_id(int(customer_id))
    return render_template(
        "customer_history.html",
        customers=customer_repository.list_all(),
        history_rows=history_rows,
        selected_customer=selected_customer,
        selected_customer_id=customer_id,
    )


@web_bp.route("/vehicle-history")
@login_required
@roles_required("Administrator", "Rental Staff")
def vehicle_history():
    db = get_db()
    vehicle_repository = VehicleRepository(db)
    vehicle_id = request.args.get("vehicle_id", "")
    history_rows = []
    selected_vehicle = None
    if vehicle_id:
        history_rows = vehicle_repository.get_usage_history(int(vehicle_id))
        selected_vehicle = vehicle_repository.find_by_id(int(vehicle_id))
    return render_template(
        "vehicle_history.html",
        vehicles=vehicle_repository.list_all(),
        history_rows=history_rows,
        selected_vehicle=selected_vehicle,
        selected_vehicle_id=vehicle_id,
    )
