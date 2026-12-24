import os
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from flask import Flask, jsonify, request
from db import get_db_connection
from auth import auth_bp, get_current_user, roles_required

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "encore-vscode-quiz"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
app.register_blueprint(auth_bp)

HOLD_MINUTES = 10          # fixed for the whole system
MAX_TICKETS = 6            # per customer, per concert hold
VALID_STATUS = ("Draft", "OnSale", "SoldOut", "Cancelled", "Finished")
PUBLIC_STATUS = ("OnSale", "SoldOut")
VENUE_TYPES = ("Theater", "Arena", "Stadium")
MAX_SERVICE_FEE = 10_000_000


def vn_time(value):
    """Timestamps are stored in UTC; show them in Vietnam time (UTC+7).
    Concert StartTime is NOT converted: it is the local time the admin typed."""
    return (value + timedelta(hours=7)).isoformat(sep=" ", timespec="seconds") if value else None


def release_expired_holds(cursor):
    """Expire every overdue hold and free its seat. Caller commits."""
    cursor.execute("""
        UPDATE SEAT_HOLD SET HoldStatus = 'Expired'
        WHERE HoldStatus = 'Active' AND ExpiresAt <= UTC_TIMESTAMP()
    """)
    cursor.execute("""
        UPDATE SEAT SET Status = 'Available'
        WHERE Status = 'Hold'
          AND NOT EXISTS (SELECT 1 FROM BILL_ITEM bi WHERE bi.SeatID = SEAT.SeatID)
          AND NOT EXISTS (SELECT 1 FROM SEAT_HOLD h WHERE h.SeatID = SEAT.SeatID
                          AND h.HoldStatus = 'Active')
    """)


def parse_concert_extras(data):
    """Validate ServiceFee (per ticket), VenueType, Status and StartTime."""
    try:
        fee = Decimal(str(data.get("ServiceFee")))
        if not fee.is_finite() or not 0 <= fee <= MAX_SERVICE_FEE:
            raise ValueError
    except (ArithmeticError, ValueError):
        raise ValueError("Service fee must be a number of 0 VND or more.")
    if data.get("VenueType") not in VENUE_TYPES:
        raise ValueError("Venue type must be Theater, Arena or Stadium.")
    if data.get("Status") not in VALID_STATUS:
        raise ValueError("Invalid status.")
    try:
        datetime.fromisoformat(str(data.get("StartTime")))
    except ValueError:
        raise ValueError("Invalid start date or time.")
    return fee, data["VenueType"]

@app.route("/", methods=["GET"])
def index():
    return app.send_static_file("index.html")


# Get all concerts
@app.route("/api/admin/concerts", methods=["GET"])
def get_concerts():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT
                ConcertID,
                ConcertName,
                Venue,
                Artist,
                StartTime,
                Status,
                Poster,
                VenueType,
                ServiceFee,
                (SELECT COALESCE(SUM(z.Capacity), 0) FROM ZONE z WHERE z.ConcertID = CONCERT.ConcertID) AS TotalSeats,
                (SELECT COUNT(*) FROM BILL b JOIN BILL_ITEM bi ON bi.BillID = b.BillID WHERE b.ConcertID = CONCERT.ConcertID AND EXISTS (SELECT 1 FROM PAYMENT p WHERE p.BillID = b.BillID AND p.PaymentStatus = 'Success')) AS TicketsSold
            FROM CONCERT
            ORDER BY StartTime ASC
        """

        cursor.execute(query)
        concerts = cursor.fetchall()

        for concert in concerts:
            concert["StartTime"] = concert["StartTime"].isoformat(
                sep=" ", timespec="seconds"
            )
            concert["ServiceFee"] = float(concert["ServiceFee"])

        return jsonify({
            "success": True,
            "total": len(concerts),
            "data": concerts
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# Add a new concert
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
@app.route("/api/admin/concerts", methods=["POST"])
def add_concert():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "Request body must be valid JSON."}), 400

    name = data.get("ConcertName")
    venue = data.get("Venue")
    artist = data.get("Artist")
    start_time = data.get("StartTime")
    status = data.get("Status") or "Draft"

    if not all([name, venue, artist, start_time]):
        return jsonify({"success": False, "message": "Please provide all required fields."}), 400
    try:
        service_fee, venue_type = parse_concert_extras({**data, "Status": status})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400

    concert_id = "CON" + secrets.token_hex(3).upper()

    class_rows, zone_rows, seat_rows = [], [], []
    zone_no = 0
    try:
        classes = data.get("Classes") or []
        if not classes:
            raise ValueError("Add at least one ticket category.")
        for ci, c in enumerate(classes, 1):
            price = float(c["Price"])
            if price <= 0 or not c.get("ClassName"):
                raise ValueError("Each ticket class needs a name and a positive price.")
            class_id = f"{concert_id}-C{ci}"
            class_rows.append((class_id, concert_id, c["ClassName"], price,
                               c.get("ColorCode") or "#7b51fc"))


            zones = c.get("Zones") or []
            if not zones:
                raise ValueError(f"Ticket category {c['ClassName']} needs at least one zone.")

            for z in zones:
                if not z.get("ZoneName"):
                    raise ValueError("Each zone needs a name.")

                seat_count = int(z.get("SeatCount") or 0)

                if seat_count:
                    if not (1 <= seat_count <= 2574):
                        raise ValueError("Seat count must be between 1 and 2574.")

                    rows = min(26, (seat_count + 98) // 99)
                    per_row = (seat_count + rows - 1) // rows
                else:
                    rows = int(z["Rows"])
                    per_row = int(z["SeatsPerRow"])

                    if not (1 <= rows <= 26 and 1 <= per_row <= 99):
                        raise ValueError(
                            "Each zone needs 1-26 rows and 1-99 seats per row."
                        )

                    seat_count = rows * per_row

                zone_no += 1
                if zone_no > 99:
                    raise ValueError("Too many zones (max 99).")

                zone_id = f"{concert_id}-Z{zone_no}"

                zone_rows.append((
                    zone_id, concert_id, class_id, z["ZoneName"],
                    seat_count, "Seating"
                ))

                created = 0

                for r in range(rows):
                    row = LETTERS[r]

                    for s in range(1, per_row + 1):
                        if created >= seat_count:
                            break

                        seat_rows.append((
                            f"{zone_id}-{row}{s:02d}",
                            zone_id,
                            row,
                            s,
                            "Available"
                        ))

                        created += 1

    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except (KeyError, TypeError):
        return jsonify({"success": False, "message": "Invalid Classes data."}), 400

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor()

        poster = data.get("Poster") or None
        cursor.execute("""
            INSERT INTO CONCERT
                (ConcertID, ConcertName, Venue, Artist, StartTime, Status, Poster, VenueType, ServiceFee)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (concert_id, name, venue, artist, start_time, status, poster, venue_type, service_fee))

        if class_rows:
            cursor.executemany("""
                INSERT INTO TICKET_CLASS (ClassID, ConcertID, ClassName, Price, ColorCode)
                VALUES (%s, %s, %s, %s, %s)
            """, class_rows)
        if zone_rows:
            cursor.executemany("""
                INSERT INTO ZONE (ZoneID, ConcertID, ClassID, ZoneName, Capacity, ZoneType)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, zone_rows)
        if seat_rows:
            cursor.executemany("""
                INSERT INTO SEAT (SeatID, ZoneID, RowNumber, SeatNumber, Status)
                VALUES (%s, %s, %s, %s, %s)
            """, seat_rows)

        connection.commit()
        return jsonify({
            "success": True,
            "message": "Concert created successfully!",
            "data": {"ConcertID": concert_id, "Status": status,
                     "Classes": len(class_rows), "Zones": len(zone_rows),
                     "Seats": len(seat_rows)}
        }), 201

    except Exception as error:
        if connection:
            connection.rollback()
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Update an existing concert
@app.route("/api/admin/concerts/<concert_id>", methods=["PUT"])
def update_concert(concert_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be valid JSON."
        }), 400

    concert_name = data.get("ConcertName")
    venue = data.get("Venue")
    artist = data.get("Artist")
    start_time = data.get("StartTime")
    status = data.get("Status")

    if not all([concert_name, venue, artist, start_time, status]):
        return jsonify({
            "success": False,
            "message": "Please provide all required fields."
        }), 400
    try:
        service_fee, venue_type = parse_concert_extras(data)
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT ConcertID FROM CONCERT WHERE ConcertID = %s", (concert_id,))
        if not cursor.fetchone():
            return jsonify({"success": False, "message": "Concert not found."}), 404

        query = """
            UPDATE CONCERT
            SET ConcertName = %s,
                Venue = %s,
                Artist = %s,
                StartTime = %s,
                Status = %s,
                Poster = COALESCE(%s, Poster),
                VenueType = %s,
                ServiceFee = %s
            WHERE ConcertID = %s
        """

        values = (
            concert_name,
            venue,
            artist,
            start_time,
            status,
            data.get("Poster"),
            venue_type,
            service_fee,
            concert_id
        )

        cursor.execute(query, values)

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Concert updated successfully!"
        }), 200

    except Exception as error:
        if connection:
            connection.rollback()

        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Delete a concert
@app.route("/api/admin/concerts/<concert_id>", methods=["DELETE"])
def delete_concert(concert_id):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check whether the concert exists
        cursor.execute(
            "SELECT ConcertID FROM CONCERT WHERE ConcertID = %s",
            (concert_id,)
        )

        concert = cursor.fetchone()

        if not concert:
            return jsonify({
                "success": False,
                "message": "Concert not found."
            }), 404

        # Check whether the concert has related bills
        cursor.execute(
            "SELECT BillID FROM BILL WHERE ConcertID = %s LIMIT 1",
            (concert_id,)
        )

        related_bill = cursor.fetchone()

        if related_bill:
            return jsonify({
                "success": False,
                "message": "Cannot delete this concert because it has related orders."
            }), 409

        # Check whether the concert has ticket classes
        cursor.execute(
            "SELECT ClassID FROM TICKET_CLASS WHERE ConcertID = %s LIMIT 1",
            (concert_id,)
        )

        related_class = cursor.fetchone()

        if related_class:
            return jsonify({
                "success": False,
                "message": "Cannot delete this concert because it has ticket classes."
            }), 409

        # Delete the concert
        cursor.execute(
            "DELETE FROM CONCERT WHERE ConcertID = %s",
            (concert_id,)
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Concert deleted successfully!"
        }), 200

    except Exception as error:
        if connection:
            connection.rollback()

        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Public the changes in the concert status
@app.route("/api/concerts", methods=["GET"])
def public_concerts():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT c.ConcertID, c.ConcertName, c.Venue, c.Artist, c.StartTime, c.Status, c.Poster,
                   c.VenueType, c.ServiceFee,
                   (SELECT MIN(Price) FROM TICKET_CLASS t
                    WHERE t.ConcertID = c.ConcertID) AS MinPrice
            FROM CONCERT c
            WHERE c.Status IN ('OnSale', 'SoldOut')
            ORDER BY c.StartTime ASC
        """)
        rows = cursor.fetchall()
        for r in rows:
            r["StartTime"] = r["StartTime"].isoformat(sep=" ", timespec="seconds")
            r["MinPrice"] = float(r["MinPrice"]) if r["MinPrice"] is not None else None
            r["ServiceFee"] = float(r["ServiceFee"])
        return jsonify({"success": True, "total": len(rows), "data": rows})
    finally:
        cursor.close()
        connection.close()



@app.route("/api/concerts/<concert_id>", methods=["GET"])
def public_concert_detail(concert_id):
    return concert_detail(concert_id, PUBLIC_STATUS)


# Same data structure as the customer seat map, including unpublished concerts
@app.route("/api/admin/concerts/<concert_id>", methods=["GET"])
def admin_concert_detail(concert_id):
    return concert_detail(concert_id, VALID_STATUS)


def concert_detail(concert_id, visible_status):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # 1. Get concert
        cursor.execute("""
            SELECT ConcertID, ConcertName, Venue, Artist, StartTime, Status, Poster,
                   VenueType, ServiceFee
            FROM CONCERT
            WHERE ConcertID = %s
        """, (concert_id,))

        concert = cursor.fetchone()

        if not concert or concert["Status"] not in visible_status:
            return jsonify({
                "success": False,
                "message": "Concert not found."
            }), 404

        concert["ServiceFee"] = float(concert["ServiceFee"])
        concert["StartTime"] = concert["StartTime"].isoformat(
            sep=" ", timespec="seconds"
        )

        # 2. Get ticket classes
        cursor.execute("""
            SELECT ClassID, ClassName, Price, ColorCode
            FROM TICKET_CLASS
            WHERE ConcertID = %s
            ORDER BY Price DESC
        """, (concert_id,))

        classes = cursor.fetchall()

        for item in classes:
            item["Price"] = float(item["Price"])

        concert["Classes"] = classes

        # 3. Get zones with their class information
        cursor.execute("""
            SELECT
                z.ZoneID,
                z.ZoneName,
                z.ClassID,
                z.Capacity,
                z.ZoneType,
                tc.ClassName,
                tc.Price,
                tc.ColorCode,
                COUNT(s.SeatID) AS SeatCount,
                COUNT(DISTINCT s.RowNumber) AS RowCount,
                COALESCE(MAX(s.SeatNumber), 0) AS SeatsPerRow
            FROM ZONE z
            LEFT JOIN TICKET_CLASS tc
                ON tc.ClassID = z.ClassID
            LEFT JOIN SEAT s
                ON s.ZoneID = z.ZoneID
            WHERE z.ConcertID = %s
            GROUP BY
                z.ZoneID,
                z.ZoneName,
                z.ClassID,
                z.Capacity,
                z.ZoneType,
                tc.ClassName,
                tc.Price,
                tc.ColorCode
            ORDER BY LENGTH(z.ZoneID), z.ZoneID
        """, (concert_id,))

        zones = cursor.fetchall()

        for zone in zones:
            zone["Price"] = (
                float(zone["Price"])
                if zone["Price"] is not None else 0
            )
            zone["Capacity"] = int(zone["Capacity"] or 0)
            zone["SeatCount"] = int(zone["SeatCount"] or 0)
            zone["RowCount"] = int(zone["RowCount"] or 0)
            zone["SeatsPerRow"] = int(zone["SeatsPerRow"] or 0)

        concert["Zones"] = zones

        return jsonify({
            "success": True,
            "data": concert
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        cursor.close()
        connection.close()

# Get all ticket classes
@app.route("/api/admin/ticket-classes", methods=["GET"])
def get_ticket_classes():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                ClassID,
                ConcertID,
                ClassName,
                Price,
                ColorCode
            FROM TICKET_CLASS
            ORDER BY ConcertID, Price ASC
        """

        cursor.execute(query)
        ticket_classes = cursor.fetchall()

        for ticket_class in ticket_classes:
            ticket_class["Price"] = float(ticket_class["Price"])

        return jsonify({
            "success": True,
            "total": len(ticket_classes),
            "data": ticket_classes
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Add a new ticket class
@app.route("/api/admin/ticket-classes", methods=["POST"])
def add_ticket_class():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be valid JSON."
        }), 400

    class_id = data.get("ClassID")
    concert_id = data.get("ConcertID")
    class_name = data.get("ClassName")
    price = data.get("Price")
    color_code = data.get("ColorCode")

    if not all([
        class_id,
        concert_id,
        class_name,
        price is not None,
        color_code
    ]):
        return jsonify({
            "success": False,
            "message": "Please provide all required fields."
        }), 400

    try:
        price = float(price)
        if price <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Price must be a positive number."
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check whether the concert exists
        cursor.execute(
            "SELECT ConcertID FROM CONCERT WHERE ConcertID = %s",
            (concert_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Concert not found."
            }), 404

        query = """
            INSERT INTO TICKET_CLASS
            (ClassID, ConcertID, ClassName, Price, ColorCode)
            VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            class_id,
            concert_id,
            class_name,
            price,
            color_code
        )

        cursor.execute(query, values)
        connection.commit()

        return jsonify({
            "success": True,
            "message": "Ticket class added successfully!"
        }), 201

    except Exception as error:
        if connection:
            connection.rollback()

        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Update an existing ticket class
@app.route("/api/admin/ticket-classes/<class_id>", methods=["PUT"])
def update_ticket_class(class_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be valid JSON."
        }), 400

    concert_id = data.get("ConcertID")
    class_name = data.get("ClassName")
    price = data.get("Price")
    color_code = data.get("ColorCode")

    if not all([
        concert_id,
        class_name,
        price is not None,
        color_code
    ]):
        return jsonify({
            "success": False,
            "message": "Please provide all required fields."
        }), 400

    try:
        price = float(price)
        if price <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Price must be a positive number."
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT ClassID FROM TICKET_CLASS WHERE ClassID = %s",
            (class_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Ticket class not found."
            }), 404

        cursor.execute(
            "SELECT ConcertID FROM CONCERT WHERE ConcertID = %s",
            (concert_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Concert not found."
            }), 404

        query = """
            UPDATE TICKET_CLASS
            SET ConcertID = %s,
                ClassName = %s,
                Price = %s,
                ColorCode = %s
            WHERE ClassID = %s
        """

        values = (
            concert_id,
            class_name,
            price,
            color_code,
            class_id
        )

        cursor.execute(query, values)
        connection.commit()

        return jsonify({
            "success": True,
            "message": "Ticket class updated successfully!"
        }), 200

    except Exception as error:
        if connection:
            connection.rollback()

        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Delete a ticket class
@app.route("/api/admin/ticket-classes/<class_id>", methods=["DELETE"])
def delete_ticket_class(class_id):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check whether the ticket class exists
        cursor.execute(
            "SELECT ClassID FROM TICKET_CLASS WHERE ClassID = %s",
            (class_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Ticket class not found."
            }), 404

        # Delete the ticket class
        cursor.execute(
            "DELETE FROM TICKET_CLASS WHERE ClassID = %s",
            (class_id,)
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Ticket class deleted successfully!"
        }), 200

    except Exception as error:
        if connection:
            connection.rollback()

        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# Get all orders for Admin
@app.route("/api/admin/orders", methods=["GET"])
def get_orders():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                b.BillID,
                b.CustomerID,
                b.ConcertID,
                c.ConcertName,
                b.TotalAmount,
                b.BillDate,
                COUNT(bi.BillitemID) AS TotalTickets,
                p.PaymentID,
                p.PaymentStatus,
                p.PaymentMethod,
                p.PaymentTime
            FROM BILL b
            LEFT JOIN CONCERT c
                ON b.ConcertID = c.ConcertID
            LEFT JOIN BILL_ITEM bi
                ON b.BillID = bi.BillID
            LEFT JOIN PAYMENT p
                ON b.BillID = p.BillID
            GROUP BY
                b.BillID,
                b.CustomerID,
                b.ConcertID,
                c.ConcertName,
                b.TotalAmount,
                b.BillDate,
                p.PaymentID,
                p.PaymentStatus,
                p.PaymentMethod,
                p.PaymentTime
            ORDER BY b.BillDate DESC
        """

        cursor.execute(query)
        orders = cursor.fetchall()

        for order in orders:
            order["TotalAmount"] = float(order["TotalAmount"])

            if order["BillDate"]:
                order["BillDate"] = vn_time(order["BillDate"])

            if order["PaymentTime"]:
                order["PaymentTime"] = vn_time(order["PaymentTime"])

        return jsonify({
            "success": True,
            "total": len(orders),
            "data": orders
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

@app.route("/api/admin/customers", methods=["GET"])
def get_customers():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Thong ke tong hop theo tung khach hang
        customer_query = """
            SELECT
                u.CustomerID,
                u.FullName,
                a.Email,
                COALESCE(s.TotalOrders, 0) AS TotalOrders,
                COALESCE(s.TotalTickets, 0) AS TotalTickets,
                COALESCE(s.TotalSpent, 0) AS TotalSpent,
                s.LastPurchase,
                s.MemberSince
            FROM CUSTOMER u
            JOIN USER_ACCOUNT a
                ON u.UserID = a.UserID
            LEFT JOIN (
                SELECT
                    x.CustomerID,
                    COUNT(*) AS TotalOrders,
                    SUM(x.TotalTickets) AS TotalTickets,
                    SUM(
                        CASE
                            WHEN x.IsPaid = 1 THEN x.TotalAmount
                            ELSE 0
                        END
                    ) AS TotalSpent,
                    MAX(
                        CASE
                            WHEN x.IsPaid = 1 THEN x.PaidTime
                            ELSE NULL
                        END
                    ) AS LastPurchase,
                    MIN(x.BillDate) AS MemberSince
                FROM (
                    SELECT
                        b.BillID,
                        b.CustomerID,
                        b.TotalAmount,
                        b.BillDate,
                        COUNT(DISTINCT bi.BillitemID) AS TotalTickets,
                        MAX(
                            CASE
                                WHEN p.PaymentStatus = 'Success'
                                THEN 1 ELSE 0
                            END
                        ) AS IsPaid,
                        MAX(
                            CASE
                                WHEN p.PaymentStatus = 'Success'
                                THEN COALESCE(p.PaymentTime, b.BillDate)
                                ELSE NULL
                            END
                        ) AS PaidTime
                    FROM BILL b
                    LEFT JOIN BILL_ITEM bi
                        ON b.BillID = bi.BillID
                    LEFT JOIN PAYMENT p
                        ON b.BillID = p.BillID
                    GROUP BY
                        b.BillID,
                        b.CustomerID,
                        b.TotalAmount,
                        b.BillDate
                ) x
                GROUP BY x.CustomerID
            ) s
                ON u.CustomerID = s.CustomerID
            ORDER BY u.FullName
        """

        cursor.execute(customer_query)
        customers = cursor.fetchall()

        # Lay 3 don hang gan nhat cua moi khach
        order_query = """
            SELECT
                b.BillID,
                b.CustomerID,
                c.ConcertName,
                b.TotalAmount,
                b.BillDate,
                COUNT(DISTINCT bi.BillitemID) AS TotalTickets,
                MAX(p.PaymentStatus) AS PaymentStatus
            FROM BILL b
            LEFT JOIN CONCERT c
                ON b.ConcertID = c.ConcertID
            LEFT JOIN BILL_ITEM bi
                ON b.BillID = bi.BillID
            LEFT JOIN PAYMENT p
                ON b.BillID = p.BillID
            GROUP BY
                b.BillID,
                b.CustomerID,
                c.ConcertName,
                b.TotalAmount,
                b.BillDate
            ORDER BY b.BillDate DESC
        """

        cursor.execute(order_query)
        orders = cursor.fetchall()

        # Gom don hang theo CustomerID
        recent_orders = {}

        for order in orders:
            customer_id = order["CustomerID"]

            if customer_id not in recent_orders:
                recent_orders[customer_id] = []

            if len(recent_orders[customer_id]) < 3:
                bill_date = order["BillDate"]

                recent_orders[customer_id].append({
                    "BillID": order["BillID"],
                    "ConcertName": order["ConcertName"],
                    "TotalAmount": float(order["TotalAmount"] or 0),
                    "TotalTickets": int(order["TotalTickets"] or 0),
                    "BillDate": (
                        vn_time(bill_date)
                    ),
                    "PaymentStatus": order["PaymentStatus"]
                })

        # Chuan hoa du lieu tra ve
        for customer in customers:
            customer["TotalOrders"] = int(customer["TotalOrders"])
            customer["TotalTickets"] = int(customer["TotalTickets"])
            customer["TotalSpent"] = float(customer["TotalSpent"] or 0)

            for field in ["LastPurchase", "MemberSince"]:
                if customer[field]:
                    customer[field] = vn_time(customer[field])

            customer["RecentOrders"] = recent_orders.get(
                customer["CustomerID"], []
            )

        return jsonify({
            "success": True,
            "total": len(customers),
            "data": customers
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
           connection.close()

# ===================== ADMIN: REPORTS =====================

@app.route("/api/admin/reports", methods=["GET"])
def get_admin_reports():
    connection = None
    cursor = None

    report_range = request.args.get("range", "7D")
    concert_id = request.args.get("concert_id", "All")

    if report_range not in ("7D", "30D", "All"):
        return jsonify({
            "success": False,
            "message": "Invalid report range"
        }), 400

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Payment thanh cong, gom theo BillID de tranh nhan doi du lieu
        success_payment = """
            SELECT
                BillID,
                MAX(PaymentTime) AS PaymentTime
            FROM PAYMENT
            WHERE PaymentStatus = 'Success'
            GROUP BY BillID
        """

        conditions = []
        params = []

        if report_range == "7D":
            conditions.append(
                "DATE_ADD(ps.PaymentTime, INTERVAL 7 HOUR) >= DATE_SUB(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 6 DAY)"
            )
        elif report_range == "30D":
            conditions.append(
                "DATE_ADD(ps.PaymentTime, INTERVAL 7 HOUR) >= DATE_SUB(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 29 DAY)"
            )

        if concert_id != "All":
            conditions.append("b.ConcertID = %s")
            params.append(concert_id)

        where_sql = " AND ".join(conditions) if conditions else "1=1"

        # 1. Summary
        cursor.execute(f"""
            SELECT
                COUNT(DISTINCT b.BillID) AS TotalOrders,
                COALESCE(SUM(b.TotalAmount), 0) AS GrossRevenue,
                COALESCE(SUM(ticket_count.TotalTickets), 0) AS TicketsSold
            FROM BILL b
            JOIN ({success_payment}) ps
                ON ps.BillID = b.BillID
            LEFT JOIN (
                SELECT BillID, COUNT(*) AS TotalTickets
                FROM BILL_ITEM
                GROUP BY BillID
            ) ticket_count
                ON ticket_count.BillID = b.BillID
            WHERE {where_sql}
        """, params)

        summary = cursor.fetchone()

        gross = float(summary["GrossRevenue"] or 0)
        tickets = int(summary["TicketsSold"] or 0)

        # 2. Revenue and tickets over time
        period_sql = (
            "DATE_FORMAT(DATE_ADD(ps.PaymentTime, INTERVAL 7 HOUR), '%Y-%m')"
            if report_range == "All"
            else "DATE_FORMAT(DATE_ADD(ps.PaymentTime, INTERVAL 7 HOUR), '%Y-%m-%d')"
        )

        cursor.execute(f"""
            SELECT
                {period_sql} AS Period,
                COALESCE(SUM(b.TotalAmount), 0) AS Revenue,
                COALESCE(SUM(ticket_count.TotalTickets), 0) AS TicketsSold
            FROM BILL b
            JOIN ({success_payment}) ps
                ON ps.BillID = b.BillID
            LEFT JOIN (
                SELECT BillID, COUNT(*) AS TotalTickets
                FROM BILL_ITEM
                GROUP BY BillID
            ) ticket_count
                ON ticket_count.BillID = b.BillID
            WHERE {where_sql}
            GROUP BY Period
            ORDER BY Period ASC
        """, params)

        trend = cursor.fetchall()

        # 3. Revenue by concert
        cursor.execute(f"""
            SELECT
                c.ConcertID,
                c.ConcertName,
                COALESCE(SUM(b.TotalAmount), 0) AS Revenue,
                COALESCE(SUM(ticket_count.TotalTickets), 0) AS TicketsSold
            FROM BILL b
            JOIN ({success_payment}) ps
                ON ps.BillID = b.BillID
            JOIN CONCERT c
                ON c.ConcertID = b.ConcertID
            LEFT JOIN (
                SELECT BillID, COUNT(*) AS TotalTickets
                FROM BILL_ITEM
                GROUP BY BillID
            ) ticket_count
                ON ticket_count.BillID = b.BillID
            WHERE {where_sql}
            GROUP BY c.ConcertID, c.ConcertName
            ORDER BY Revenue DESC
        """, params)

        by_concert = cursor.fetchall()

        # 4. Sales by ticket class
        cursor.execute(f"""
            SELECT
                tc.ClassID,
                tc.ClassName,
                COUNT(bi.BillitemID) AS TicketsSold,
                COALESCE(
                    SUM(bi.UnitPrice + bi.ServiceFee), 0
                ) AS Revenue
            FROM BILL b
            JOIN ({success_payment}) ps
                ON ps.BillID = b.BillID
            JOIN BILL_ITEM bi
                ON bi.BillID = b.BillID
            JOIN SEAT s
                ON s.SeatID = bi.SeatID
            JOIN ZONE z
                ON z.ZoneID = s.ZoneID
            JOIN TICKET_CLASS tc
                ON tc.ClassID = z.ClassID
                AND tc.ConcertID = b.ConcertID
            WHERE {where_sql}
            GROUP BY tc.ClassID, tc.ClassName
            ORDER BY Revenue DESC
        """, params)

        by_tier = cursor.fetchall()

        # 5. Peak purchase hours
        cursor.execute(f"""
            SELECT
                HOUR(DATE_ADD(ps.PaymentTime, INTERVAL 7 HOUR)) AS PurchaseHour,
                COUNT(DISTINCT b.BillID) AS TotalOrders
            FROM BILL b
            JOIN ({success_payment}) ps
                ON ps.BillID = b.BillID
            WHERE {where_sql}
            GROUP BY PurchaseHour
            ORDER BY PurchaseHour ASC
        """, params)

        peak_hours = cursor.fetchall()

        # 6. Sales by payment method
        cursor.execute(f"""
            SELECT
                p.PaymentMethod,
                COUNT(DISTINCT b.BillID) AS TotalOrders,
                COALESCE(SUM(b.TotalAmount), 0) AS Revenue
            FROM BILL b
            JOIN (
                SELECT
                    BillID,
                    MAX(PaymentTime) AS PaymentTime
                FROM PAYMENT
                WHERE PaymentStatus = 'Success'
                GROUP BY BillID
            ) ps ON ps.BillID = b.BillID
            JOIN PAYMENT p
                ON p.BillID = b.BillID
                AND p.PaymentStatus = 'Success'
                AND p.PaymentTime = ps.PaymentTime
            WHERE {where_sql}
            GROUP BY p.PaymentMethod
            ORDER BY Revenue DESC
        """, params)

        payment_methods = cursor.fetchall()

        for item in payment_methods:
            item["TotalOrders"] = int(item["TotalOrders"] or 0)
            item["Revenue"] = float(item["Revenue"] or 0)

        # Convert Decimal values to JSON-compatible numbers
        for item in trend:
            item["Revenue"] = float(item["Revenue"] or 0)
            item["TicketsSold"] = int(item["TicketsSold"] or 0)

        for item in by_concert:
            item["Revenue"] = float(item["Revenue"] or 0)
            item["TicketsSold"] = int(item["TicketsSold"] or 0)

        for item in by_tier:
            item["Revenue"] = float(item["Revenue"] or 0)
            item["TicketsSold"] = int(item["TicketsSold"] or 0)

        for item in peak_hours:
            item["PurchaseHour"] = int(item["PurchaseHour"])
            item["TotalOrders"] = int(item["TotalOrders"])

        return jsonify({
            "success": True,
            "data": {
                "summary": {
                    "totalOrders": int(summary["TotalOrders"] or 0),
                    "grossRevenue": gross,
                    "netRevenue": gross,
                    "ticketsSold": tickets,
                    "averageTicketPrice": gross / tickets if tickets else 0
                   
                },
                "trend": trend,
                "byConcert": by_concert,
                "byTier": by_tier,
                "peakHours": peak_hours,
                "paymentMethods": payment_methods
            }
        }), 200

    except Exception as error:
        print("Admin reports error:", error)
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ===================== END ADMIN: REPORTS =====================

@app.route("/api/admin/orders/<bill_id>", methods=["GET"])
def get_order_details(bill_id):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 1. Get general order information
        order_query = """
            SELECT
                b.BillID,
                b.CustomerID,
                b.ConcertID,
                c.ConcertName,
                b.TotalAmount,
                b.BillDate,
                p.PaymentID,
                p.PaymentStatus,
                p.PaymentMethod,
                p.PaymentTime
            FROM BILL b
            LEFT JOIN CONCERT c
                ON b.ConcertID = c.ConcertID
            LEFT JOIN PAYMENT p
                ON b.BillID = p.BillID
            WHERE b.BillID = %s
        """

        cursor.execute(order_query, (bill_id,))
        order = cursor.fetchone()

        if not order:
            return jsonify({
                "success": False,
                "message": "Order not found"
            }), 404

        # 2. Get ticket details
        ticket_query = """
            SELECT
                bi.BillitemID,
                bi.SeatID,
                s.RowNumber,
                s.SeatNumber,
                s.Status AS SeatStatus,
                z.ZoneID,
                z.ZoneName,
                bi.UnitPrice,
                bi.ServiceFee,
                t.TicketID,
                t.UniqueCode,
                t.CheckinStatus,
                t.CheckinTime,
                t.CheckedInBy
            FROM BILL_ITEM bi
            LEFT JOIN SEAT s
                ON bi.SeatID = s.SeatID
            LEFT JOIN ZONE z
                ON s.ZoneID = z.ZoneID
            LEFT JOIN TICKET t
                ON bi.BillitemID = t.BillitemID
            WHERE bi.BillID = %s
            ORDER BY z.ZoneName, s.RowNumber, s.SeatNumber
        """

        cursor.execute(ticket_query, (bill_id,))
        tickets = cursor.fetchall()

        # 3. Format datetime and decimal values
        for field in ["TotalAmount"]:
            if order[field] is not None:
                order[field] = float(order[field])

        for field in ["BillDate", "PaymentTime"]:
            if order[field]:
                order[field] = vn_time(order[field])

        for ticket in tickets:
            for field in ["UnitPrice", "ServiceFee"]:
                if ticket[field] is not None:
                    ticket[field] = float(ticket[field])

            if ticket["CheckinTime"]:
                ticket["CheckinTime"] = vn_time(ticket["CheckinTime"])

        return jsonify({
            "success": True,
            "data": {
                "order": order,
                "totalTickets": len(tickets),
                "tickets": tickets
            }
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/api/admin/dashboard/stats", methods=["GET"])
def get_dashboard_stats():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 1. Concert statistics
        cursor.execute("""
            SELECT
                COUNT(*) AS totalConcerts,
                SUM(
                    CASE
                        WHEN Status = 'OnSale' THEN 1
                        ELSE 0
                    END
                ) AS activeConcerts
            FROM CONCERT
        """)
        concert_stats = cursor.fetchone()

        # 2. Order and revenue statistics
        cursor.execute("""
            SELECT
                COUNT(DISTINCT b.BillID) AS totalOrders,
                COUNT(DISTINCT
                    CASE
                        WHEN p.PaymentStatus = 'Success'
                        THEN b.BillID
                    END
                ) AS successfulOrders,
                SUM(
                    CASE
                        WHEN p.PaymentStatus = 'Success'
                        THEN b.TotalAmount
                        ELSE 0
                    END
                ) AS totalRevenue
            FROM BILL b
            LEFT JOIN PAYMENT p
                ON b.BillID = p.BillID
        """)
        order_stats = cursor.fetchone()

        # 3. Sold ticket statistics
        cursor.execute("""
            SELECT COUNT(*) AS ticketsSold
            FROM BILL_ITEM bi
            INNER JOIN BILL b
                ON bi.BillID = b.BillID
            INNER JOIN PAYMENT p
                ON b.BillID = p.BillID
            WHERE p.PaymentStatus = 'Success'
        """)
        ticket_stats = cursor.fetchone()

        return jsonify({
            "success": True,
            "data": {
                "totalConcerts": concert_stats["totalConcerts"] or 0,
                "activeConcerts": concert_stats["activeConcerts"] or 0,
                "totalOrders": order_stats["totalOrders"] or 0,
                "successfulOrders": order_stats["successfulOrders"] or 0,
                "totalRevenue": float(
                    order_stats["totalRevenue"] or 0
                ),
                "ticketsSold": ticket_stats["ticketsSold"] or 0
            }
        }), 200

    except Exception as error:
        app.logger.exception("Request failed")
        return jsonify({"success": False, "message": "Server error. Please try again."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ===================== BẢO VỆ ROUTE ADMIN =====================
@app.before_request
def protect_admin_api():
    if request.path.startswith("/api/admin/"):
        if request.method == "OPTIONS":
            return None
        user = get_current_user()
        if not user:
            return jsonify({"success": False, "message": "Unauthorized"}), 401
        if user.get("role") != "Administrator":
            return jsonify({"success": False, "message": "Forbidden"}), 403
# ==============================================================
# ===================== ADMIN: OVERVIEW STATS =====================

@app.route("/api/admin/overview/stats", methods=["GET"])
def get_admin_overview_stats():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                COUNT(*) AS TotalTickets,
                COALESCE(SUM(
                    CASE
                        WHEN t.CheckinStatus = 'CheckedIn' THEN 1
                        ELSE 0
                    END
                ), 0) AS CheckedInTickets
            FROM TICKET t
            JOIN BILL_ITEM bi
                ON t.BillitemID = bi.BillitemID
            JOIN BILL b
                ON bi.BillID = b.BillID
            WHERE EXISTS (
                SELECT 1
                FROM PAYMENT p
                WHERE p.BillID = b.BillID
                  AND p.PaymentStatus = 'Success'
            )
        """)

        row = cursor.fetchone()

        return jsonify({
            "success": True,
            "data": {
                "totalTickets": int(row["TotalTickets"] or 0),
                "checkedInTickets": int(row["CheckedInTickets"] or 0)
            }
        }), 200

    except Exception as error:
        print("Admin overview stats error:", error)
        return jsonify({
            "success": False,
            "message": "Could not load overview statistics"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
# ===================== TICKET CHECK-IN API =====================

@app.route("/api/checkin/concerts", methods=["GET"])
@roles_required("Ticket Checker")
def checkin_concerts():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT ConcertID, ConcertName, Artist, StartTime, Status
            FROM CONCERT WHERE Status <> 'Draft'
            ORDER BY StartTime
        """)
        rows = cursor.fetchall()
        for row in rows:
            row["StartTime"] = row["StartTime"].isoformat(sep=" ", timespec="seconds")
        return jsonify({"success": True, "data": rows})
    finally:
        cursor.close()
        connection.close()


def find_checkin_ticket(cursor, code):
    cursor.execute("""
        SELECT
            t.TicketID,
            t.UniqueCode,
            t.CheckinStatus,
            t.CheckinTime,
            b.BillID,
            b.ConcertID,
            cu.FullName AS HolderName,
            c.ConcertName,
            c.Venue,
            c.Artist,
            c.Status AS ConcertStatus,
            s.RowNumber,
            s.SeatNumber,
            z.ZoneName,
            tc.ClassName,
            EXISTS (
                SELECT 1
                FROM PAYMENT p
                WHERE p.BillID = b.BillID
                  AND p.PaymentStatus = 'Success'
            ) AS IsPaid
        FROM TICKET t
        JOIN BILL_ITEM bi
            ON t.BillitemID = bi.BillitemID
        JOIN BILL b
            ON bi.BillID = b.BillID
        JOIN CUSTOMER cu
            ON b.CustomerID = cu.CustomerID
        LEFT JOIN CONCERT c
            ON b.ConcertID = c.ConcertID
        LEFT JOIN SEAT s
            ON bi.SeatID = s.SeatID
        LEFT JOIN ZONE z
            ON s.ZoneID = z.ZoneID
        LEFT JOIN TICKET_CLASS tc
            ON z.ClassID = tc.ClassID
        WHERE UPPER(t.UniqueCode) = UPPER(%s)
           OR UPPER(t.TicketID) = UPPER(%s)
        LIMIT 1
        FOR UPDATE
    """, (code, code))

    return cursor.fetchone()


def checkin_ticket_data(row):
    return {
        "TicketID": row["TicketID"],
        "UniqueCode": row["UniqueCode"],
        "ConcertID": row["ConcertID"],
        "ConcertName": row["ConcertName"],
        "Venue": row["Venue"],
        "HolderName": row["HolderName"],
        "ZoneName": row["ZoneName"],
        "ClassName": row["ClassName"],
        "RowNumber": row["RowNumber"],
        "SeatNumber": row["SeatNumber"],
        "CheckinStatus": row["CheckinStatus"],
        "CheckinTime": (
            vn_time(row["CheckinTime"])
        )
    }


@app.route("/api/checkin/validate", methods=["POST"])
@roles_required("Ticket Checker")
def validate_checkin():
    body = request.get_json(silent=True) or {}
    code = (body.get("code") or "").strip()
    concert_id = (body.get("concert_id") or "").strip()

    if not code or not concert_id:
        return jsonify({
            "success": False,
            "message": "Ticket code and concert are required"
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        row = find_checkin_ticket(cursor, code)

        if not row:
            return jsonify({
                "success": False,
                "message": "Ticket not found"
            }), 404

        if not row["IsPaid"]:
            return jsonify({
                "success": False,
                "message": "Ticket has not been paid successfully"
            }), 400

        if row["ConcertID"] != concert_id:
            return jsonify({
                "success": False,
                "message": "Ticket belongs to another concert",
                "data": checkin_ticket_data(row)
            }), 400

        if row["ConcertStatus"] == "Cancelled":
            return jsonify({
                "success": False,
                "message": "This concert was cancelled; the ticket cannot be used"
            }), 400

        if row["CheckinStatus"] == "CheckedIn":
            return jsonify({
                "success": False,
                "message": "Ticket has already been checked in",
                "data": checkin_ticket_data(row)
            }), 409

        return jsonify({
            "success": True,
            "message": "Ticket is valid",
            "data": checkin_ticket_data(row)
        }), 200

    except Exception:
        return jsonify({
            "success": False,
            "message": "Could not validate ticket"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/api/checkin/confirm", methods=["POST"])
@roles_required("Ticket Checker")
def confirm_checkin():
    body = request.get_json(silent=True) or {}
    code = (body.get("code") or "").strip()
    concert_id = (body.get("concert_id") or "").strip()

    if not code or not concert_id:
        return jsonify({
            "success": False,
            "message": "Ticket code and concert are required"
        }), 400

    user = get_current_user()
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)

        row = find_checkin_ticket(cursor, code)

        if not row:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Ticket not found"
            }), 404

        if not row["IsPaid"]:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Ticket has not been paid successfully"
            }), 400

        if row["ConcertID"] != concert_id:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Ticket belongs to another concert"
            }), 400

        if row["ConcertStatus"] == "Cancelled":
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "This concert was cancelled; the ticket cannot be used"
            }), 400

        if row["CheckinStatus"] == "CheckedIn":
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Ticket has already been checked in",
                "data": checkin_ticket_data(row)
            }), 409

        cursor.execute("""
            UPDATE TICKET
            SET
                CheckinStatus = 'CheckedIn',
                CheckinTime = UTC_TIMESTAMP(),
                CheckedInBy = %s
            WHERE TicketID = %s
              AND CheckinStatus = 'NotCheckedIn'
        """, (user["id"], row["TicketID"]))

        if cursor.rowcount != 1:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Ticket was already checked in"
            }), 409

        connection.commit()

        row["CheckinStatus"] = "CheckedIn"
        row["CheckinTime"] = datetime.utcnow()

        return jsonify({
            "success": True,
            "message": "Check-in successful",
            "data": checkin_ticket_data(row)
        }), 200

    except Exception:
        if connection:
            connection.rollback()

        return jsonify({
            "success": False,
            "message": "Could not confirm check-in"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ===================== END TICKET CHECK-IN API =====================

@app.route("/api/checkin/stats", methods=["GET"])
@roles_required("Ticket Checker")
def get_checkin_stats():
    concert_id = (request.args.get("concert_id") or "").strip()

    if not concert_id:
        return jsonify({
            "success": False,
            "message": "Concert ID is required"
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                COUNT(*) AS Total,
                COALESCE(SUM(
                    CASE
                        WHEN t.CheckinStatus = 'CheckedIn' THEN 1
                        ELSE 0
                    END
                ), 0) AS Entered
            FROM TICKET t
            JOIN BILL_ITEM bi
                ON t.BillitemID = bi.BillitemID
            JOIN BILL b
                ON bi.BillID = b.BillID
            WHERE b.ConcertID = %s
              AND EXISTS (
                  SELECT 1
                  FROM PAYMENT p
                  WHERE p.BillID = b.BillID
                    AND p.PaymentStatus = 'Success'
              )
        """, (concert_id,))

        stats = cursor.fetchone()

        cursor.execute("""
            SELECT
                t.TicketID,
                t.UniqueCode,
                cu.FullName AS HolderName,
                t.CheckinTime
            FROM TICKET t
            JOIN BILL_ITEM bi
                ON t.BillitemID = bi.BillitemID
            JOIN BILL b
                ON bi.BillID = b.BillID
            JOIN CUSTOMER cu
                ON b.CustomerID = cu.CustomerID
            WHERE b.ConcertID = %s
              AND t.CheckinStatus = 'CheckedIn'
              AND EXISTS (
                  SELECT 1
                  FROM PAYMENT p
                  WHERE p.BillID = b.BillID
                    AND p.PaymentStatus = 'Success'
              )
            ORDER BY t.CheckinTime DESC
            LIMIT 60
        """, (concert_id,))

        history = cursor.fetchall()

        for item in history:
            item["CheckinTime"] = vn_time(item["CheckinTime"])

        return jsonify({
            "success": True,
            "data": {
                "total": int(stats["Total"]),
                "entered": int(stats["Entered"]),
                "history": history
            }
        }), 200

    except Exception as error:
        print("Check-in stats error:", error)
        return jsonify({
            "success": False,
            "message": "Could not load check-in statistics"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ===================== CUSTOMER: HOLD SEAT =====================


# Get seats by concert
@app.route("/api/customer/concerts/<concert_id>/seats", methods=["GET"])
def get_concert_seats(concert_id):
    # Drafts have no public seat data (the detail API also returns 404)
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)

        release_expired_holds(cursor)

        # 3. Get the latest seat statuses
        cursor.execute("""
            SELECT
                s.SeatID,
                s.ZoneID,
                s.RowNumber,
                s.SeatNumber,
                s.Status,
                z.ZoneName,
                z.ZoneType
            FROM SEAT s
            JOIN ZONE z ON s.ZoneID = z.ZoneID
            WHERE z.ConcertID = %s
            ORDER BY z.ZoneID, s.RowNumber, s.SeatNumber
        """, (concert_id,))

        seats = cursor.fetchall()

        connection.commit()

        return jsonify({
            "success": True,
            "concert_id": concert_id,
            "total": len(seats),
            "data": seats
        }), 200

    except Exception as error:
        if connection:
            connection.rollback()

        print("Get concert seats error:", error)

        return jsonify({
            "success": False,
            "message": "Unable to retrieve seat information"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
@app.route("/api/customer/seat-holds", methods=["POST"])
@roles_required("Customer")
def hold_seat():
    user = get_current_user()
    seat_id = (request.get_json(silent=True) or {}).get("SeatID")
    if not seat_id:
        return jsonify({"success": False, "message": "SeatID is required."}), 400

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)

        def reject(message, status=409):
            connection.rollback()
            return jsonify({"success": False, "message": message}), status

        release_expired_holds(cursor)
        connection.commit()
        connection.start_transaction()

        cursor.execute("SELECT CustomerID FROM CUSTOMER WHERE UserID = %s FOR UPDATE", (user["id"],))
        customer = cursor.fetchone()
        if not customer:
            return reject("Customer account not found.", 404)

        cursor.execute("SELECT Status, ZoneID FROM SEAT WHERE SeatID = %s FOR UPDATE", (seat_id,))
        seat = cursor.fetchone()
        if not seat:
            return reject("Seat not found.", 404)

        cursor.execute("""
            SELECT c.ConcertID, c.Status FROM ZONE z
            JOIN CONCERT c ON c.ConcertID = z.ConcertID
            WHERE z.ZoneID = %s
        """, (seat["ZoneID"],))
        concert = cursor.fetchone()
        if not concert or concert["Status"] != "OnSale":
            return reject("Tickets for this concert are not on sale.")

        cursor.execute("SELECT 1 FROM BILL_ITEM WHERE SeatID = %s LIMIT 1", (seat_id,))
        if cursor.fetchone():
            return reject("This seat has already been sold.")
        if seat["Status"] != "Available":
            return reject("This seat is not available.")

        cursor.execute("""
            SELECT COUNT(*) AS Total FROM SEAT_HOLD h
            JOIN SEAT s ON s.SeatID = h.SeatID
            JOIN ZONE z ON z.ZoneID = s.ZoneID
            WHERE h.CustomerID = %s AND z.ConcertID = %s
              AND h.HoldStatus = 'Active' AND h.ExpiresAt > UTC_TIMESTAMP()
        """, (customer["CustomerID"], concert["ConcertID"]))
        if cursor.fetchone()["Total"] >= MAX_TICKETS:
            return reject(f"Maximum {MAX_TICKETS} tickets per order.")

        cursor.execute("SELECT UTC_TIMESTAMP() AS DbNow")
        db_now = cursor.fetchone()["DbNow"]
        expires_at = db_now + timedelta(minutes=HOLD_MINUTES)
        cursor.execute("""
            INSERT INTO SEAT_HOLD (SeatID, CustomerID, HoldStatus, HeldAt, ExpiresAt)
            VALUES (%s, %s, 'Active', %s, %s)
        """, (seat_id, customer["CustomerID"], db_now, expires_at))
        hold_id = cursor.lastrowid
        cursor.execute("UPDATE SEAT SET Status = 'Hold' WHERE SeatID = %s", (seat_id,))
        connection.commit()

        return jsonify({
            "success": True,
            "message": f"Seat held successfully for {HOLD_MINUTES} minutes.",
            "data": {
                "HoldID": hold_id,
                "SeatID": seat_id,
                "ExpiresAt": expires_at.isoformat(sep=" ", timespec="seconds"),
                "ExpiresInSeconds": HOLD_MINUTES * 60,
            },
        }), 201

    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Error while holding seat")
        return jsonify({"success": False, "message": "Unable to hold this seat."}), 500

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/customer/seat-holds/<int:hold_id>", methods=["DELETE"])
@roles_required("Customer")
def release_seat(hold_id):
    user = get_current_user()
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT h.SeatID, h.HoldStatus, h.ExpiresAt
            FROM SEAT_HOLD h
            JOIN CUSTOMER c ON c.CustomerID = h.CustomerID
            WHERE h.HoldID = %s AND c.UserID = %s
            FOR UPDATE
        """, (hold_id, user["id"]))

        hold = cursor.fetchone()

        if not hold:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Hold not found."
            }), 404

        if hold["HoldStatus"] == "Active":
            cursor.execute("""
                UPDATE SEAT_HOLD
                SET HoldStatus = CASE
                    WHEN ExpiresAt <= UTC_TIMESTAMP() THEN 'Expired'
                    ELSE 'Cancelled'
                END
                WHERE HoldID = %s
            """, (hold_id,))

        cursor.execute("""
            SELECT Status
            FROM SEAT
            WHERE SeatID = %s
            FOR UPDATE
        """, (hold["SeatID"],))

        seat = cursor.fetchone()

        if seat and seat["Status"] == "Hold":
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM SEAT_HOLD
                WHERE SeatID = %s
                  AND HoldStatus = 'Active'
                  AND ExpiresAt > UTC_TIMESTAMP()
            """, (hold["SeatID"],))

            if cursor.fetchone()["total"] == 0:
                cursor.execute("""
                    UPDATE SEAT
                    SET Status = 'Available'
                    WHERE SeatID = %s AND Status = 'Hold'
                """, (hold["SeatID"],))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Seat released successfully."
        })

    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Error while releasing seat")
        return jsonify({
            "success": False,
            "message": "Unable to release this seat."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
# ==============================================================

# ===================== CUSTOMER: MY TICKETS =====================

@app.route("/api/customer/tickets", methods=["GET"])
@roles_required("Customer")
def customer_tickets():
    user = get_current_user()

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                b.BillID,
                b.ConcertID,
                b.BillDate,
                c.ConcertName,
                c.Venue,
                c.Artist,
                c.StartTime,
                c.Poster,
                p.PaymentStatus,
                bi.BillitemID,
                bi.SeatID,
                s.RowNumber,
                s.SeatNumber,
                z.ZoneID,
                z.ZoneName,
                tc.ClassName,
                bi.UnitPrice,
                bi.ServiceFee,
                t.TicketID,
                t.UniqueCode,
                t.CheckinStatus,
                t.CheckinTime
            FROM CUSTOMER cu
            JOIN BILL b
                ON cu.CustomerID = b.CustomerID
            JOIN PAYMENT p
                ON b.BillID = p.BillID
            JOIN BILL_ITEM bi
                ON b.BillID = bi.BillID
            JOIN TICKET t
                ON bi.BillitemID = t.BillitemID
            LEFT JOIN SEAT s
                ON bi.SeatID = s.SeatID
            LEFT JOIN ZONE z
                ON s.ZoneID = z.ZoneID
            LEFT JOIN TICKET_CLASS tc
                ON z.ClassID = tc.ClassID
            LEFT JOIN CONCERT c
                ON b.ConcertID = c.ConcertID
            WHERE cu.UserID = %s
              AND p.PaymentStatus = 'Success'
            ORDER BY b.BillDate DESC, z.ZoneName,
                     s.RowNumber, s.SeatNumber
        """, (user["id"],))

        rows = cursor.fetchall()

        tickets = []
        for row in rows:
            tickets.append({
                "BillID": row["BillID"],
                "ConcertID": row["ConcertID"],
                "ConcertName": row["ConcertName"],
                "Venue": row["Venue"],
                "Artist": row["Artist"],
                "StartTime": str(row["StartTime"]) if row["StartTime"] else None,
                "Poster": row["Poster"],
                "BillDate": vn_time(row["BillDate"]),
                "PaymentStatus": row["PaymentStatus"],
                "BillitemID": row["BillitemID"],
                "SeatID": row["SeatID"],
                "RowNumber": row["RowNumber"],
                "SeatNumber": row["SeatNumber"],
                "ZoneID": row["ZoneID"],
                "ZoneName": row["ZoneName"],
                "ClassName": row["ClassName"],
                "UnitPrice": float(row["UnitPrice"] or 0),
                "ServiceFee": float(row["ServiceFee"] or 0),
                "TicketID": row["TicketID"],
                "UniqueCode": row["UniqueCode"],
                "CheckinStatus": row["CheckinStatus"],
                "CheckinTime": vn_time(row["CheckinTime"])
            })

        return jsonify({
            "success": True,
            "total": len(tickets),
            "data": tickets
        }), 200

    except Exception:
        app.logger.exception("Error loading customer tickets")
        return jsonify({
            "success": False,
            "message": "Unable to load tickets."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ===================== CUSTOMER: CHECKOUT =====================

@app.route("/api/customer/checkout", methods=["POST"])
@roles_required("Customer")
def checkout():
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    concert_id = data.get("ConcertID")
    hold_ids = data.get("HoldIDs")

    if not concert_id:
        return jsonify({
            "success": False,
            "message": "ConcertID is required."
        }), 400

    if not isinstance(hold_ids, list) or not hold_ids:
        return jsonify({
            "success": False,
            "message": "HoldIDs must be a non-empty list."
        }), 400

    try:
        hold_ids = [int(x) for x in hold_ids]
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid HoldIDs."
        }), 400

    # Prevent duplicate hold IDs
    if len(hold_ids) != len(set(hold_ids)):
        return jsonify({
            "success": False,
            "message": "Duplicate HoldIDs are not allowed."
        }), 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)

        # 1. Get CustomerID from the authenticated account
        cursor.execute("""
            SELECT CustomerID
            FROM CUSTOMER
            WHERE UserID = %s
        """, (user["id"],))

        customer = cursor.fetchone()

        if not customer:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Customer account not found."
            }), 404

        customer_id = customer["CustomerID"]

        # Service fee and sale status always come from the database
        cursor.execute(
            "SELECT Status, ServiceFee FROM CONCERT WHERE ConcertID = %s FOR UPDATE",
            (concert_id,)
        )
        concert = cursor.fetchone()
        if not concert or concert["Status"] != "OnSale":
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Tickets for this concert are not on sale."
            }), 409

        # 2. Lock and retrieve all selected holds and their prices
        placeholders = ", ".join(["%s"] * len(hold_ids))

        query = f"""
            SELECT
                h.HoldID,
                h.SeatID,
                h.CustomerID,
                h.HoldStatus,
                CASE
                    WHEN h.ExpiresAt > UTC_TIMESTAMP() THEN 1
                    ELSE 0
                END AS IsUnexpired,
                s.Status AS SeatStatus,
                z.ConcertID,
                z.ZoneName,
                s.RowNumber,
                s.SeatNumber,
                tc.Price
            FROM SEAT_HOLD h
            JOIN SEAT s
                ON h.SeatID = s.SeatID
            JOIN ZONE z
                ON s.ZoneID = z.ZoneID
            JOIN TICKET_CLASS tc
                ON z.ClassID = tc.ClassID
            WHERE h.HoldID IN ({placeholders})
              AND h.CustomerID = %s
            FOR UPDATE
        """

        cursor.execute(query, tuple(hold_ids) + (customer_id,))
        holds = cursor.fetchall()

        if len(holds) != len(hold_ids):
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "One or more seat holds were not found."
            }), 409

        # 3. Validate every hold
        for hold in holds:
            if hold["HoldStatus"] != "Active":
                connection.rollback()
                return jsonify({
                    "success": False,
                    "message": "One or more seat holds are no longer active."
                }), 409

            if not hold["IsUnexpired"]:
                connection.rollback()
                return jsonify({
                    "success": False,
                    "message": "One or more seat holds have expired."
                }), 409

            if hold["SeatStatus"] != "Hold":
                connection.rollback()
                return jsonify({
                    "success": False,
                    "message": "One or more seats are no longer available."
                }), 409

            if hold["ConcertID"] != concert_id:
                connection.rollback()
                return jsonify({
                    "success": False,
                    "message": "A selected seat does not belong to this concert."
                }), 400

        # 4. Calculate prices using database values
        service_fee = Decimal(str(concert["ServiceFee"]))
        subtotal = sum(
            (Decimal(str(hold["Price"])) for hold in holds),
            Decimal("0.00")
        )
        total_amount = subtotal + service_fee * len(holds)

        # The customer must have seen exactly this total
        try:
            expected = Decimal(str(data.get("ExpectedTotal")))
        except ArithmeticError:
            expected = None
        if expected != total_amount:
            connection.rollback()
            return jsonify({
                "success": False,
                "code": "PRICE_CHANGED",
                "message": "Prices have changed. Please review the new total."
            }), 409

        # Generate IDs
        bill_id = "B" + secrets.token_hex(10)[:19].upper()
        payment_id = "P" + secrets.token_hex(10)[:19].upper()

        # 5. Create BILL
        cursor.execute("""
            INSERT INTO BILL
                (BillID, CustomerID, ConcertID, TotalAmount, BillDate)
            VALUES
                (%s, %s, %s, %s, UTC_TIMESTAMP())
        """, (
            bill_id,
            customer_id,
            concert_id,
            total_amount
        ))

        ticket_results = []

        # 6. Create BILL_ITEM and TICKET for each seat
        for hold in holds:
            billitem_id = "BI" + secrets.token_hex(9).upper()
            ticket_id = "T" + secrets.token_hex(10)[:19].upper()
            unique_code = secrets.token_hex(4).upper()

            cursor.execute("""
                INSERT INTO BILL_ITEM
                    (BillitemID, BillID, SeatID, UnitPrice, ServiceFee)
                VALUES
                    (%s, %s, %s, %s, %s)
            """, (
                billitem_id,
                bill_id,
                hold["SeatID"],
                Decimal(str(hold["Price"])),
                service_fee
            ))

            cursor.execute("""
                INSERT INTO TICKET
                    (TicketID, BillitemID, UniqueCode, CheckinStatus)
                VALUES
                    (%s, %s, %s, 'NotCheckedIn')
            """, (
                ticket_id,
                billitem_id,
                unique_code
            ))

            ticket_results.append({
                "TicketID": ticket_id,
                "UniqueCode": unique_code,
                "SeatID": hold["SeatID"],
                "ZoneName": hold["ZoneName"],
                "RowNumber": hold["RowNumber"],
                "SeatNumber": hold["SeatNumber"],
                "UnitPrice": float(hold["Price"]),
                "ServiceFee": float(service_fee)
            })

            # 7. Mark seat as sold
            cursor.execute("""
                UPDATE SEAT
                SET Status = 'Sold'
                WHERE SeatID = %s
            """, (hold["SeatID"],))

            # 8. Confirm the seat hold
            cursor.execute("""
                UPDATE SEAT_HOLD
                SET HoldStatus = 'Confirmed'
                WHERE HoldID = %s
            """, (hold["HoldID"],))

        # 9. Create demo payment record
        cursor.execute("""
            INSERT INTO PAYMENT
                (PaymentID, BillID, PaymentStatus, PaymentMethod, PaymentTime)
            VALUES
                (%s, %s, 'Success', 'Demo', UTC_TIMESTAMP())
        """, (
            payment_id,
            bill_id
        ))

        cursor.execute("""
            UPDATE CONCERT SET Status = 'SoldOut'
            WHERE ConcertID = %s AND NOT EXISTS (
                SELECT 1 FROM SEAT s JOIN ZONE z ON z.ZoneID = s.ZoneID
                WHERE z.ConcertID = %s AND s.Status <> 'Sold')
        """, (concert_id, concert_id))

        # 10. Commit all changes together
        connection.commit()

        return jsonify({
            "success": True,
            "message": "Demo checkout completed successfully.",
            "data": {
                "BillID": bill_id,
                "PaymentID": payment_id,
                "ConcertID": concert_id,
                "Subtotal": float(subtotal),
                "ServiceFee": float(service_fee * len(holds)),
                "TotalAmount": float(total_amount),
                "TotalTickets": len(ticket_results),
                "Tickets": ticket_results
            }
        }), 201

    except Exception:
        if connection:
            connection.rollback()

        app.logger.exception("Error during customer checkout")

        return jsonify({
            "success": False,
            "message": "Unable to complete checkout."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# =============================================================
# Run Flask application
if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=int(os.getenv("PORT") or 5000))
