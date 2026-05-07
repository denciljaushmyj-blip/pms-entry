from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from database import engine, SessionLocal, get_db
import models
from models import Bill
import json
from models import GroupBooking, Guest
from datetime import datetime, date
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import cast, Date as SADate

models.Base.metadata.create_all(bind=engine)

app = FastAPI()
templates = Jinja2Templates(directory="templates")


# ─────────────────────────────────────────────
# EXISTING ROUTES
# ─────────────────────────────────────────────

@app.get("/pms", response_class=HTMLResponse)
def pms_page(request: Request):
    return templates.TemplateResponse("pms.html", {"request": request})


@app.post("/pms/add-guest")
def add_guest(
    request: Request,
    room_no: int = Form(...),
    guest_name: str = Form(...),
    check_in: str = Form(...),
    check_out: str = Form(...),
    meal_plan: str = Form("")
):
    db = SessionLocal()
    try:
        try:
            check_in_date  = datetime.strptime(check_in,  "%Y-%m-%d").date()
            check_out_date = datetime.strptime(check_out, "%Y-%m-%d").date()
        except ValueError:
            return templates.TemplateResponse(
                "pms.html",
                {"request": request, "error": "Invalid date format"}
            )

        if check_out_date <= check_in_date:
            return templates.TemplateResponse(
                "pms.html",
                {"request": request, "error": "Check-out must be after check-in date"}
            )

        existing = db.query(models.Guest).filter(
            models.Guest.room_no   == room_no,
            models.Guest.check_in  < check_out_date,
            models.Guest.check_out > check_in_date
        ).first()

        if existing:
            return templates.TemplateResponse(
                "pms.html",
                {"request": request, "error": f"Room {room_no} already booked for those dates"}
            )

        groups = db.query(GroupBooking).filter(GroupBooking.is_active == 1).all()
        for group in groups:
            rooms = json.loads(group.room_numbers)
            if str(room_no) in rooms:
                group_check_in  = datetime.strptime(group.check_in,  "%Y-%m-%d").date()
                group_check_out = datetime.strptime(group.check_out, "%Y-%m-%d").date()
                if group_check_in < check_out_date and group_check_out > check_in_date:
                    return templates.TemplateResponse(
                        "pms.html",
                        {"request": request, "error": f"Room {room_no} is in group booking: {group.group_name}"}
                    )

        guest = models.Guest(
            room_no=room_no,
            guest_name=guest_name,
            check_in=check_in_date,
            check_out=check_out_date,
            meal_plan=meal_plan or None
        )
        db.add(guest)
        db.commit()
        return RedirectResponse("/pms", status_code=303)

    except Exception as e:
        db.rollback()
        print("ADD GUEST ERROR:", e)
        return HTMLResponse(
            f"<h2>Internal Server Error</h2><pre>{str(e)}</pre>",
            status_code=500
        )
    finally:
        db.close()


# ─────────────────────────────────────────────
# BILL ROUTES
# ─────────────────────────────────────────────

class BillPayload(BaseModel):
    room_no:             int
    food_total:          int = 0
    spa_total:           int = 0
    entertainment_total: int = 0
    dine_total:          int = 0
    grand_total:         int = 0


@app.post("/pms/bill-update")
def pms_bill_update(payload: BillPayload):
    db = SessionLocal()
    try:
        bill = db.query(Bill).filter(Bill.room_no == payload.room_no).first()
        if bill:
            bill.food_total          = payload.food_total
            bill.spa_total           = payload.spa_total
            bill.entertainment_total = payload.entertainment_total
            bill.dine_total          = payload.dine_total
            bill.grand_total         = payload.grand_total
            bill.last_updated        = datetime.now()
        else:
            bill = Bill(
                room_no             = payload.room_no,
                food_total          = payload.food_total,
                spa_total           = payload.spa_total,
                entertainment_total = payload.entertainment_total,
                dine_total          = payload.dine_total,
                grand_total         = payload.grand_total,
                last_updated        = datetime.now()
            )
            db.add(bill)
        db.commit()
        return {"status": "success", "room_no": payload.room_no, "grand_total": payload.grand_total}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        db.close()


@app.get("/pms/bill/{room_no}")
def get_bill(room_no: int):
    db = SessionLocal()
    try:
        bill = db.query(Bill).filter(Bill.room_no == room_no).first()
        if not bill:
            return {"room_no": room_no, "grand_total": 0, "message": "No charges yet"}
        return {
            "room_no":             bill.room_no,
            "food_total":          bill.food_total,
            "spa_total":           bill.spa_total,
            "entertainment_total": bill.entertainment_total,
            "dine_total":          bill.dine_total,
            "grand_total":         bill.grand_total,
            "last_updated":        bill.last_updated.strftime("%d %b %Y, %I:%M %p")
        }
    finally:
        db.close()


# ─────────────────────────────────────────────
# GUEST ROUTES
# ─────────────────────────────────────────────

@app.get("/pms/guests")
def get_active_guests():
    db = SessionLocal()
    today = date.today()
    try:
        guests = db.query(models.Guest).filter(
            models.Guest.check_in  <= today,
            models.Guest.check_out >= today
        ).all()
        return [
            {
                "id":         g.id,
                "room_no":    g.room_no,
                "guest_name": g.guest_name,
                "check_in":   str(g.check_in),
                "check_out":  str(g.check_out),
                "meal_plan":  g.meal_plan
            }
            for g in guests
        ]
    finally:
        db.close()


# ─────────────────────────────────────────────
# GROUP BOOKING ROUTES
# ─────────────────────────────────────────────

@app.post("/pms/add_group_booking")
def add_group_booking(
    request: Request,
    group_name: str = Form(...),
    rooms: str = Form(...),
    check_in: str = Form(...),
    check_out: str = Form(...),
    meal_plan: str = Form("")
):
    db = SessionLocal()
    try:
        try:
            check_in_date  = datetime.strptime(check_in,  "%Y-%m-%d").date()
            check_out_date = datetime.strptime(check_out, "%Y-%m-%d").date()
        except ValueError:
            return templates.TemplateResponse(
                "pms.html",
                {"request": request, "error": "Invalid date format"}
            )

        if check_out_date <= check_in_date:
            return templates.TemplateResponse(
                "pms.html",
                {"request": request, "error": "Check-out must be after check-in date"}
            )

        room_list = [r.strip() for r in rooms.split(",")]

        for room in room_list:
            try:
                room_int = int(room)
            except ValueError:
                return templates.TemplateResponse(
                    "pms.html",
                    {"request": request, "error": f"Invalid room number: {room}"}
                )

            # Check individual guest overlap
            existing_guest = db.query(models.Guest).filter(
                models.Guest.room_no   == room_int,
                models.Guest.check_in  < check_out_date,
                models.Guest.check_out > check_in_date
            ).first()

            if existing_guest:
                return templates.TemplateResponse(
                    "pms.html",
                    {"request": request, "error": f"Room {room} already booked for those dates"}
                )

            # Check group booking overlap
            groups = db.query(GroupBooking).filter(GroupBooking.is_active == 1).all()
            for group in groups:
                existing_rooms  = json.loads(group.room_numbers)
                group_check_in  = datetime.strptime(group.check_in,  "%Y-%m-%d").date()
                group_check_out = datetime.strptime(group.check_out, "%Y-%m-%d").date()

                if group_check_in < check_out_date and group_check_out > check_in_date:
                    if room in existing_rooms:
                        return templates.TemplateResponse(
                            "pms.html",
                            {"request": request, "error": f"Room {room} already in group booking: {group.group_name}"}
                        )

        group = models.GroupBooking(
            group_name=group_name,
            welcome_message=f"Welcome {group_name}",
            room_numbers=json.dumps(room_list),
            check_in=str(check_in_date),
            check_out=str(check_out_date),
            is_active=1,
            created_at=str(datetime.now()),
            meal_plan=meal_plan or None
        )

        db.add(group)
        db.commit()
        return RedirectResponse("/pms", status_code=303)

    except Exception as e:
        db.rollback()
        print("ADD GROUP BOOKING ERROR:", e)
        return HTMLResponse(
            f"<h2>Internal Server Error</h2><pre>{str(e)}</pre>",
            status_code=500
        )
    finally:
        db.close()


@app.get("/pms/group-bookings")
def get_group_bookings():
    db = SessionLocal()
    try:
        groups = db.query(GroupBooking).order_by(GroupBooking.id.desc()).all()
        return [
            {
                "id":              g.id,
                "group_name":      g.group_name,
                "welcome_message": g.welcome_message,
                "room_numbers":    json.loads(g.room_numbers),
                "check_in":        g.check_in,
                "check_out":       g.check_out,
                "is_active":       g.is_active,
                "created_at":      g.created_at,
                "meal_plan":       g.meal_plan
            }
            for g in groups
        ]
    finally:
        db.close()


# ─────────────────────────────────────────────
# ROOM DATA ROUTES
# ─────────────────────────────────────────────

@app.get("/pms/rooms-data")
def get_rooms_data():
    db = SessionLocal()
    today = date.today()
    result = {}
    try:
        guests = db.query(models.Guest).filter(
            models.Guest.check_in  <= today,
            models.Guest.check_out >= today
        ).all()
        for g in guests:
            result[str(g.room_no)] = {"type": "guest", "name": g.guest_name}

        groups = db.query(GroupBooking).filter(GroupBooking.is_active == 1).all()
        for group in groups:
            group_check_in  = datetime.strptime(group.check_in,  "%Y-%m-%d").date()
            group_check_out = datetime.strptime(group.check_out, "%Y-%m-%d").date()
            if group_check_in <= today < group_check_out:
                rooms = json.loads(group.room_numbers)
                for room in rooms:
                    result[room] = {"type": "group", "name": group.group_name}

        return result
    finally:
        db.close()


@app.get("/pms/room-info/{room_no}")
def get_room_info(room_no: int):
    db = SessionLocal()
    today = date.today()
    room_str = str(room_no)
    try:
        guest = db.query(Guest).filter(
            Guest.room_no   == room_no,
            Guest.check_in  <= today,
            Guest.check_out >  today
        ).first()
        if guest:
            return {"name": guest.guest_name, "source": "guest"}

        groups = db.query(GroupBooking).filter(GroupBooking.is_active == 1).all()
        for booking in groups:
            group_check_in  = datetime.strptime(booking.check_in,  "%Y-%m-%d").date()
            group_check_out = datetime.strptime(booking.check_out, "%Y-%m-%d").date()
            if group_check_in <= today < group_check_out:
                rooms = json.loads(booking.room_numbers) if isinstance(booking.room_numbers, str) else booking.room_numbers
                if room_str in rooms:
                    return {"name": booking.group_name, "source": "group"}

        return {"name": "Guest", "source": "none"}
    finally:
        db.close()


# ─────────────────────────────────────────────
# AVAILABILITY CHECK
# ─────────────────────────────────────────────

@app.get("/pms/check-availability")
def check_room_availability(room_no: int, check_in: str, check_out: str):
    db = SessionLocal()
    try:
        try:
            check_in_date  = datetime.strptime(check_in,  "%Y-%m-%d").date()
            check_out_date = datetime.strptime(check_out, "%Y-%m-%d").date()
        except ValueError:
            return {"available": None, "reason": "Invalid date format"}

        if check_out_date <= check_in_date:
            return {"available": False, "reason": "Check-out must be after check-in"}

        existing = db.query(models.Guest).filter(
            models.Guest.room_no   == room_no,
            models.Guest.check_in  < check_out_date,
            models.Guest.check_out > check_in_date
        ).first()

        if existing:
            return {
                "available": False,
                "reason": f"Room {room_no} is already booked from {existing.check_in} to {existing.check_out}"
            }

        groups = db.query(GroupBooking).filter(GroupBooking.is_active == 1).all()
        for group in groups:
            rooms = json.loads(group.room_numbers)
            if str(room_no) in rooms:
                group_check_in  = datetime.strptime(group.check_in,  "%Y-%m-%d").date()
                group_check_out = datetime.strptime(group.check_out, "%Y-%m-%d").date()
                if group_check_in < check_out_date and group_check_out > check_in_date:
                    return {
                        "available": False,
                        "reason": f"Room {room_no} is reserved under group booking: {group.group_name}"
                    }

        return {"available": True, "reason": "Room is available!"}

    finally:
        db.close()


# ─────────────────────────────────────────────
# DEBUG ROUTES
# ─────────────────────────────────────────────

@app.get("/pms/debug/tables")
def debug_tables():
    from sqlalchemy import text
    db = SessionLocal()
    result = db.execute(text("SELECT guest_name FROM guests WHERE room_no=101"))
    rows = result.fetchall()
    db.close()
    return {"tables": [r[0] for r in rows]}


@app.get("/pms/debug/room/{room_no}")
def debug_room(room_no: int):
    from sqlalchemy import text
    db = SessionLocal()
    result = db.execute(text("SELECT * FROM pg_tables WHERE schemaname='public'"))
    rows = result.fetchall()
    db.close()
    return {"tables": [str(r) for r in rows]}