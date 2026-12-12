import os
from dotenv import load_dotenv

load_dotenv()
from flask import (
    Flask, render_template, request, session,
    redirect, url_for, flash
)
import mysql.connector

app = Flask(__name__)
app.secret_key = "trainmate-secret-key"


# ---------------------------------------------------
# MYSQL CONNECTION
# ---------------------------------------------------

def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME", "trainmate"),
        port=int(os.getenv("DB_PORT", "3306"))
    )


# ---------------------------------------------------
# HOME
# ---------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# ---------------------------------------------------
# REGISTER
# ---------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return "Passwords do not match!"

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute(
                "SELECT user_id FROM users WHERE email = %s",
                (email,)
            )

            if cursor.fetchone():
                return "Email already registered!"

            cursor.execute(
                """
                INSERT INTO users (name, email, phone, password)
                VALUES (%s, %s, %s, %s)
                """,
                (name, email, phone, password)
            )

            conn.commit()

        finally:
            cursor.close()
            conn.close()

        flash("Registration successful! Please log in.")
        return redirect(url_for("login"))

    return render_template("register.html")


# ---------------------------------------------------
# LOGIN
# ---------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute(
                """
                SELECT user_id, name
                FROM users
                WHERE email = %s AND password = %s
                """,
                (email, password)
            )

            user = cursor.fetchone()

        finally:
            cursor.close()
            conn.close()

        if user:
            session["user_id"] = user[0]
            session["user_name"] = user[1]

            return redirect(url_for("dashboard"))

        return "Invalid email or password!"

    return render_template("login.html")


# ---------------------------------------------------
# LOGOUT
# ---------------------------------------------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------------------------------------------
# DASHBOARD
# ---------------------------------------------------

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template("dashboard.html")


# ---------------------------------------------------
# ADD JOURNEY
# ---------------------------------------------------

@app.route("/journey", methods=["GET", "POST"])
def journey():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        train_number = request.form["train_number"]
        train_name = request.form["train_name"]
        source = request.form["source"]
        destination = request.form["destination"]
        journey_date = request.form["journey_date"]
        coach = request.form["coach"]
        seat_number = request.form["seat_number"]
        berth = request.form["berth"]

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO journeys (
                    user_id,
                    train_number,
                    train_name,
                    source,
                    destination,
                    journey_date,
                    coach,
                    seat_number,
                    berth
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    train_number,
                    train_name,
                    source,
                    destination,
                    journey_date,
                    coach,
                    seat_number,
                    berth
                )
            )

            conn.commit()

        finally:
            cursor.close()
            conn.close()

        flash("Journey saved successfully!")
        return redirect(url_for("passengers"))

    return render_template("journey.html")


# ---------------------------------------------------
# FIND PASSENGERS
# ---------------------------------------------------

@app.route("/passengers")
def passengers():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get the logged-in user's latest journey
        cursor.execute(
            """
            SELECT *
            FROM journeys
            WHERE user_id = %s
            ORDER BY journey_id DESC
            LIMIT 1
            """,
            (user_id,)
        )

        my_journey = cursor.fetchone()

        if not my_journey:
            flash("Please add your journey first.")
            return redirect(url_for("journey"))

        # Find other passengers on the same train,
        # journey date and coach.
        # Fetch all details needed by passengers.html.
        cursor.execute(
            """
            SELECT
                u.user_id,
                u.name,
                j.train_number,
                j.train_name,
                j.source,
                j.destination,
                j.journey_date,
                j.coach,
                j.seat_number,
                j.berth
            FROM journeys j
            JOIN users u ON j.user_id = u.user_id
            WHERE j.train_number = %s
              AND j.journey_date = %s
              AND j.coach = %s
              AND j.user_id != %s
            ORDER BY ABS(j.seat_number - %s)
            """,
            (
                my_journey["train_number"],
                my_journey["journey_date"],
                my_journey["coach"],
                user_id,
                my_journey["seat_number"]
            )
        )

        passengers_list = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "passengers.html",
        journey=my_journey,
        passengers=passengers_list
    )


# ---------------------------------------------------
# SEND EXCHANGE REQUEST
# ---------------------------------------------------

@app.route("/send_request/<int:receiver_id>", methods=["POST"])
def send_request(receiver_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    sender_id = session["user_id"]

    if sender_id == receiver_id:
        flash("You cannot send a request to yourself.")
        return redirect(url_for("passengers"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get sender's latest journey
        cursor.execute(
            """
            SELECT *
            FROM journeys
            WHERE user_id = %s
            ORDER BY journey_id DESC
            LIMIT 1
            """,
            (sender_id,)
        )

        sender_journey = cursor.fetchone()

        if not sender_journey:
            flash("Please add your journey first.")
            return redirect(url_for("journey"))

        # Find the receiver's matching journey
        cursor.execute(
            """
            SELECT *
            FROM journeys
            WHERE user_id = %s
              AND train_number = %s
              AND journey_date = %s
              AND coach = %s
            ORDER BY journey_id DESC
            LIMIT 1
            """,
            (
                receiver_id,
                sender_journey["train_number"],
                sender_journey["journey_date"],
                sender_journey["coach"]
            )
        )

        receiver_journey = cursor.fetchone()

        if not receiver_journey:
            flash("Matching passenger journey not found.")
            return redirect(url_for("passengers"))

        # Check for an existing pending request
        cursor.execute(
            """
            SELECT request_id
            FROM exchange_requests
            WHERE sender_id = %s
              AND receiver_id = %s
              AND status = 'PENDING'
            """,
            (sender_id, receiver_id)
        )

        if cursor.fetchone():
            flash("You already have a pending request to this passenger.")
            return redirect(url_for("requests"))

        # Save the exchange request
        message = request.form.get(
            "message",
            "I would like to exchange seats with you."
        ).strip()

        if not message:
            message = "I would like to exchange seats with you."

        cursor.execute(
            """
            INSERT INTO exchange_requests (
                sender_id,
                receiver_id,
                sender_seat,
                receiver_seat,
                status,
                message
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                sender_id,
                receiver_id,
                sender_journey["seat_number"],
                receiver_journey["seat_number"],
                "PENDING",
                message
            )
        )

        conn.commit()
        flash("Exchange request sent successfully!")

    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("requests"))


# ---------------------------------------------------
# MY REQUESTS: SENT AND RECEIVED
# ---------------------------------------------------

@app.route("/requests")
def requests():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Requests received by the logged-in user
        cursor.execute(
            """
            SELECT
                er.request_id,
                er.sender_id,
                er.receiver_id,
                er.sender_seat,
                er.receiver_seat,
                er.status,
                er.message,
                er.created_at,
                u.name AS sender_name
            FROM exchange_requests er
            JOIN users u ON er.sender_id = u.user_id
            WHERE er.receiver_id = %s
            ORDER BY er.created_at DESC
            """,
            (user_id,)
        )

        received_requests = cursor.fetchall()

        # Requests sent by the logged-in user
        cursor.execute(
            """
            SELECT
                er.request_id,
                er.sender_id,
                er.receiver_id,
                er.sender_seat,
                er.receiver_seat,
                er.status,
                er.message,
                er.created_at,
                u.name AS receiver_name
            FROM exchange_requests er
            JOIN users u ON er.receiver_id = u.user_id
            WHERE er.sender_id = %s
            ORDER BY er.created_at DESC
            """,
            (user_id,)
        )

        sent_requests = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "requests.html",
        received_requests=received_requests,
        sent_requests=sent_requests
    )


# ---------------------------------------------------
# ACCEPT OR REJECT EXCHANGE REQUEST
# ---------------------------------------------------

@app.route(
    "/respond_request/<int:request_id>/<action>",
    methods=["POST"]
)
def respond_request(request_id, action):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if action not in ["accept", "reject"]:
        return "Invalid action.", 400

    user_id = session["user_id"]

    if action == "accept":
        new_status = "ACCEPTED"
    else:
        new_status = "REJECTED"

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Only the receiver can respond to a pending request
        cursor.execute(
            """
            UPDATE exchange_requests
            SET status = %s
            WHERE request_id = %s
              AND receiver_id = %s
              AND status = 'PENDING'
            """,
            (new_status, request_id, user_id)
        )

        updated = cursor.rowcount
        conn.commit()

    finally:
        cursor.close()
        conn.close()

    if updated == 0:
        flash(
            "Request not found, already processed, "
            "or you cannot respond to it."
        )

    elif new_status == "ACCEPTED":
        flash("Exchange request accepted.")

    else:
        flash("Exchange request rejected.")

    return redirect(url_for("requests"))


# ---------------------------------------------------
# RUN APPLICATION
# ---------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
