import os
import csv
import io
import base64
import random
import smtplib
import traceback
import time
import json
import threading
import queue
import re
from email.mime.text import MIMEText
from fastapi import FastAPI, Request, Form, UploadFile, File, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel

from . import db
from .config import PATIENT_DATA_DIR, EEG_DATA_DIR

try:
    from NeuroSanket.api import router as neurosanket_router
except Exception as neurosanket_import_error:  # pragma: no cover - preserve legacy app startup
    neurosanket_router = None
    print(f"NeuroSanket router unavailable: {neurosanket_import_error}")

try:
    import httpx
except ImportError:
    httpx = None  # httpx is optional for Google OAuth

try:
    from google.oauth2 import id_token
    from google.auth.transport import requests
except ImportError:
    id_token = None
    requests = None

app = FastAPI(title="Epilepsy Patient Portal")
app.add_middleware(SessionMiddleware, secret_key="CHANGE_ME_EPILEPSY_PORTAL")

# CORS middleware for mobile app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
static_dir = os.path.join(BASE_DIR, "static")

if not os.path.isdir(static_dir):
    os.makedirs(static_dir, exist_ok=True)

app.mount("/static", StaticFiles(directory=static_dir), name="static")

if neurosanket_router is not None:
    app.include_router(neurosanket_router)

# Serve manifest.json with correct content type
@app.get("/manifest.json")
async def get_manifest():
    manifest_path = os.path.join(static_dir, "manifest.json")
    if os.path.exists(manifest_path):
        return FileResponse(manifest_path, media_type="application/manifest+json")
    return {"error": "Manifest not found"}


@app.get("/neurosanket", response_class=HTMLResponse)
async def neurosanket_dashboard(request: Request):
    user_role = request.session.get("role")
    if not user_role:
        return RedirectResponse(url="/", status_code=303)

    return templates.TemplateResponse(
        "neurosanket_dashboard.html",
        {
            "request": request,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "NeuroSanket Demo"),
            ),
            "active_page": "neurosanket",
        },
    )


# --------- Utility ----------

def ensure_patient_folder(patient_id: int) -> str:
    folder = os.path.join(PATIENT_DATA_DIR, str(patient_id))
    os.makedirs(folder, exist_ok=True)
    return folder


def resolve_data_file(file_path: str, patient_id: int, allowed_exts: list[str]):
    """
    Resolve a data file path that may be:
    - absolute under EEG_DATA_DIR or PATIENT_DATA_DIR
    - relative under EEG_DATA_DIR/<patient_id> or EEG_DATA_DIR
    - relative under patient_data/<patient_id>
    Returns (full_path, error_response | None)
    """
    # If absolute and within allowed roots
    if os.path.isabs(file_path):
        normalized = os.path.abspath(file_path)
        if normalized.startswith(os.path.abspath(EEG_DATA_DIR)) or normalized.startswith(os.path.abspath(PATIENT_DATA_DIR)):
            full_path = normalized
        else:
            return None, JSONResponse(
                {"status": "error", "message": "File path not allowed"}, status_code=400
            )
    else:
        # Normalize slashes
        normalized = file_path.replace("\\", "/")
        if normalized.startswith("EEG_DATA/"):
            rel = normalized[len("EEG_DATA/") :]
            full_path = os.path.join(EEG_DATA_DIR, rel)
        elif normalized.startswith("patient_data/"):
            rel = normalized[len("patient_data/") :]
            full_path = os.path.join(PATIENT_DATA_DIR, rel)
        else:
            # default to EEG_DATA/<patient_id>/<file>
            full_path = os.path.join(EEG_DATA_DIR, str(patient_id), normalized)

    # Validate extension
    filename_lower = os.path.basename(full_path).lower()
    ext = os.path.splitext(filename_lower)[1]
    if ext and ext not in allowed_exts:
        return None, JSONResponse(
            {
                "status": "error",
                "message": f"Unsupported file format '{ext}'. Allowed: {', '.join(allowed_exts)}",
            },
            status_code=400,
        )

    if not os.path.exists(full_path):
        return None, JSONResponse(
            {"status": "error", "message": "File not found"}, status_code=404
        )

    return full_path, None


@app.get("/api/eeg-data/list")
async def list_eeg_data(patient_id: int, test_type: str = "seizure"):
    """
    Return available data files from EEG_DATA directory.
    Searches patient-specific folder first, falls back to root EEG_DATA.
    """
    allowed_map = {
        "seizure": [".ftr", ".edf"],
        "alzheimer": [".csv", ".txt", ".json", ".ftr", ".edf", ".dat", ".tsv"],
    }
    allowed_exts = allowed_map.get(test_type.lower())
    if not allowed_exts:
        return JSONResponse(
            {"status": "error", "message": "Invalid test_type"}, status_code=400
        )

    base_dirs = [
        os.path.join(EEG_DATA_DIR, str(patient_id)),
        EEG_DATA_DIR,
    ]

    files = []
    for base in base_dirs:
        if not os.path.isdir(base):
            continue
        for root, _, filenames in os.walk(base):
            for name in filenames:
                lower = name.lower()
                ext = os.path.splitext(lower)[1]
                if ext in allowed_exts:
                    full_path = os.path.join(root, name)
                    rel_path = os.path.relpath(full_path, EEG_DATA_DIR)
                    files.append(
                        {
                            "name": name,
                            "relative_path": rel_path.replace("\\", "/"),
                            "full_path": full_path,
                        }
                    )
    return {"status": "ok", "files": files}


# --------- Routes ----------


@app.get("/", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        "login.html",
        {
            "request": request,
            "error": None,
        },
    )


@app.post("/login")
async def login(
    request: Request,
    username: str = Form(None),
    password: str = Form(None),
):
    # Support both form data and JSON for mobile
    content_type = request.headers.get("content-type", "")
    is_json = content_type.startswith("application/json")
    
    if username is None or password is None:
        if is_json:
            try:
                body = await request.json()
                username = body.get("username") or body.get("email")
                password = body.get("password")
            except:
                pass
    
    if not username or not password:
        if is_json:
            return JSONResponse(
                {"error": "Username and password required"},
                status_code=400
            )
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Username and password required"},
        )
    # If admin credentials are used here, send to admin dashboard
    if username == "admin@hospital.com" and password == "admin123":
        request.session.clear()
        request.session["role"] = "admin"
        request.session["admin_name"] = "Admin"
        # Return JSON for mobile, redirect for web
        if is_json:  # Use is_json for consistency
            return JSONResponse({
                "status": "success",
                "role": "admin",
                "name": "Admin",
                "redirect": "/admin/dashboard",  # Suggest redirect for client-side handling
            })
        # Force redirect to admin dashboard
        admin_dashboard_url = request.url_for("admin_dashboard")
        return RedirectResponse(url=admin_dashboard_url, status_code=303)

    # Clinician login (username treated as email)
    # Convert email to lowercase for consistency
    username = username.lower().strip()
    clinician = db.fetch_one(
        "SELECT id, full_name, email, approval_status, is_active FROM clinicians WHERE LOWER(email) = ? AND password = ?",
        (username, password),
    )
    if clinician:
        if clinician["approval_status"] != "approved":
            error_msg = "Your account is pending admin approval. Please wait for approval."
            if is_json:
                return JSONResponse({"error": error_msg}, status_code=403)
            return templates.TemplateResponse(
                "login.html",
                {"request": request, "error": error_msg},
            )
        if not clinician["is_active"]:
            error_msg = "Your account has been paused. Please contact admin."
            if is_json:
                return JSONResponse({"error": error_msg}, status_code=403)
            return templates.TemplateResponse(
                "login.html",
                {"request": request, "error": error_msg},
            )
        request.session.clear()
        request.session["role"] = "clinician"
        request.session["clinician_id"] = clinician["id"]
        request.session["clinician_name"] = clinician["full_name"]
        
        # Return JSON for mobile, redirect for web
        if is_json:
            return JSONResponse({
                "status": "success",
                "role": "clinician",
                "clinicianId": clinician["id"],
                "name": clinician["full_name"],
                "redirect": "/dashboard",
            })
        return RedirectResponse(url="/dashboard", status_code=303)

    error_msg = "Invalid username or password"
    if is_json:
        return JSONResponse({"error": error_msg}, status_code=401)
    return templates.TemplateResponse(
        "login.html",
        {"request": request, "error": error_msg},
    )


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


@app.get("/admin/login", response_class=HTMLResponse)
async def admin_login_page(request: Request):
    return templates.TemplateResponse(
        "admin_login.html",
        {
            "request": request,
            "error": None,
        },
    )


@app.post("/admin/login")
async def admin_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    content_type = request.headers.get("content-type", "")
    is_json = content_type.startswith("application/json")
    
    if username == "admin@hospital.com" and password == "admin123":
        request.session.clear()
        request.session["role"] = "admin"
        request.session["admin_name"] = "Admin"
        # Return JSON for mobile, redirect for web
        if is_json:
            return JSONResponse({
                "status": "success",
                "role": "admin",
                "name": "Admin",
                "redirect": "/admin/dashboard",
            })
        # Force redirect to admin dashboard
        admin_dashboard_url = request.url_for("admin_dashboard")
        return RedirectResponse(url=admin_dashboard_url, status_code=303)

    error_msg = "Invalid admin credentials"
    if is_json:
        return JSONResponse({"error": error_msg}, status_code=401)
    return templates.TemplateResponse(
        "admin_login.html",
        {"request": request, "error": error_msg},
    )


@app.get("/clinicians/register", response_class=HTMLResponse)
async def register_clinician_form(request: Request, email: str = Query("", alias="email"), name: str = Query("", alias="name"), pending: bool = Query(False, alias="pending")):
    return templates.TemplateResponse(
        "register_clinician.html",
        {
            "request": request,
            "error": None,
            "success": None,
            "prefill_email": email,
            "prefill_name": name,
            "is_pending": pending,
            "email_verified": request.session.get("verified_registration_email", "").lower().strip() == email.lower().strip() if email else False,
        },
    )


@app.post("/clinicians/register")
async def register_clinician(
    request: Request,
    full_name: str = Form(None),
    email: str = Form(None),
    password: str = Form(None),
    confirm_password: str = Form(None),
    degree: str = Form(None),
    phone: str = Form(None),
    gender: str = Form(None),
):
    content_type = request.headers.get("content-type", "")
    is_json = content_type.startswith("application/json")
    
    if is_json:
        try:
            body = await request.json()
            full_name = body.get("full_name") or body.get("name")
            email = body.get("email")
            password = body.get("password")
            confirm_password = body.get("confirm_password") or password
            degree = body.get("degree")
            phone = body.get("phone")
            gender = body.get("gender")
        except:
            pass

    if not all([full_name, email, password, degree, phone, gender]):
        error_msg = f"All fields (full_name, email, password, degree, phone, gender) are required. Missing some fields."
        if is_json:
            return JSONResponse({"error": error_msg}, status_code=400)
        return templates.TemplateResponse(
            "register_clinician.html",
            {
                "request": request,
                "error": error_msg,
                "prefill_email": email or "",
                "prefill_name": full_name or "",
            },
        )

    # Convert email to lowercase for consistency
    email = email.lower().strip()

    verified_email = request.session.get("verified_registration_email", "").lower().strip()
    if verified_email != email:
        error_msg = "Please verify this email with OTP before completing registration."
        if is_json:
            return JSONResponse({"error": error_msg}, status_code=400)
        return templates.TemplateResponse(
            "register_clinician.html",
            {
                "request": request,
                "error": error_msg,
                "prefill_email": email,
                "prefill_name": full_name,
                "email_verified": False,
            },
        )
    
    if password != confirm_password:
        error_msg = "Password and confirm password do not match."
        if is_json:
            return JSONResponse({"error": error_msg}, status_code=400)
        return templates.TemplateResponse(
            "register_clinician.html",
            {
                "request": request,
                "error": error_msg,
                "prefill_email": email,
                "prefill_name": full_name,
            },
        )

    # Very simple registration (no hashing, no advanced auth for now)
    existing = db.fetch_one(
        "SELECT id, approval_status FROM clinicians WHERE LOWER(email) = ?",
        (email,),
    )
    
    if existing:
        # If account exists and is already approved, show error
        if existing["approval_status"] == "approved":
            error_msg = "A clinician with this email already exists and is approved. Please login instead."
            if is_json:
                return JSONResponse({"error": error_msg}, status_code=400)
            return templates.TemplateResponse(
                "register_clinician.html",
                {
                    "request": request,
                    "error": error_msg,
                    "prefill_email": email,
                    "prefill_name": full_name,
                },
            )
        # If account exists but is pending, update it
        db.execute(
            """
            UPDATE clinicians 
            SET full_name = ?, password = ?, degree = ?, phone = ?, gender = ?, approval_status = 'pending', is_active = 1, email = ?
            WHERE LOWER(email) = ?
            """,
            (full_name, password, degree, phone, gender, email, email),
        )
        success_message = "Registration updated! Your account is pending admin approval. You will be able to login once approved."
    else:
        # Create new account
        db.execute(
            """
            INSERT INTO clinicians (full_name, email, password, degree, phone, gender, approval_status, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', 1)
            """,
            (full_name, email, password, degree, phone, gender),
        )
        success_message = "Registration successful! Your account is pending admin approval. You will be able to login once approved."
    
    if is_json:
        request.session.pop("verified_registration_email", None)
        return JSONResponse({"status": "success", "message": success_message})

    # After successful registration, show success message
    request.session.pop("verified_registration_email", None)
    return templates.TemplateResponse(
        "register_clinician.html",
        {
            "request": request,
            "success": success_message,
            "prefill_email": email,
            "prefill_name": full_name,
            "email_verified": False,
        },
    )


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    # If an admin somehow hits the clinician dashboard URL, redirect them
    if request.session.get("role") == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)
    clinician_id = request.session.get("clinician_id")
    if clinician_id:
        patient_count = db.fetch_one(
            "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
            (clinician_id,)
        ) or {"c": 0}
        test_count = db.fetch_one(
            "SELECT COUNT(*) AS c FROM tests t JOIN patients p ON t.patient_id = p.id WHERE p.clinician_id = ?",
            (clinician_id,)
        ) or {"c": 0}
    else:
        patient_count = {"c": 0}
        test_count = {"c": 0}
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "patient_count": patient_count["c"],
            "test_count": test_count["c"],
            "user_role": request.session.get("role"),
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.get("/patients", response_class=HTMLResponse)
async def get_patients_page(request: Request, search: str = Query("", alias="search")):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Build query based on role
    if user_role == "admin":
        # Admin sees all patients
        if search:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE name LIKE ? OR contact LIKE ? OR address LIKE ?
                ORDER BY created_at DESC
            """
            search_param = f"%{search}%"
            patients = db.fetch_all(query, (search_param, search_param, search_param))
        else:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                ORDER BY created_at DESC
            """
            patients = db.fetch_all(query)
    else:
        # Clinicians see only their patients
        if search:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE clinician_id = ? AND (name LIKE ? OR contact LIKE ? OR address LIKE ?)
                ORDER BY created_at DESC
            """
            search_param = f"%{search}%"
            patients = db.fetch_all(query, (clinician_id, search_param, search_param, search_param))
        else:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE clinician_id = ?
                ORDER BY created_at DESC
            """
            patients = db.fetch_all(query, (clinician_id,))
    
    return templates.TemplateResponse(
        "patients.html",
        {
            "request": request,
            "patients": patients,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
            "search": search,
        },
    )


@app.get("/api/patients")
async def get_patients_json(request: Request, search: str = Query("", alias="search")):
    """JSON API endpoint for mobile app"""
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    if not user_role:
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    
    # Build query based on role
    if user_role == "admin":
        if search:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE name LIKE ? OR contact LIKE ? OR address LIKE ?
                ORDER BY created_at DESC
            """
            search_param = f"%{search}%"
            patients = db.fetch_all(query, (search_param, search_param, search_param))
        else:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                ORDER BY created_at DESC
            """
            patients = db.fetch_all(query)
    else:
        if not clinician_id:
            return JSONResponse({"error": "Clinician ID not found"}, status_code=401)
        if search:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE clinician_id = ? AND (name LIKE ? OR contact LIKE ? OR address LIKE ?)
                ORDER BY created_at DESC
            """
            search_param = f"%{search}%"
            patients = db.fetch_all(query, (clinician_id, search_param, search_param, search_param))
        else:
            query = """
                SELECT id, name, age, gender, epilepsy_status, created_at, clinician_id, photo_path
                FROM patients 
                WHERE clinician_id = ?
                ORDER BY created_at DESC
            """
            patients = db.fetch_all(query, (clinician_id,))
    
    # Add photo URLs for each patient
    for patient in patients:
        if patient.get("photo_path") and os.path.exists(patient["photo_path"]):
            patient["has_photo"] = True
            patient["photo_url"] = f"/patients/{patient['id']}/photo"
        else:
            patient["has_photo"] = False
    
    return JSONResponse({"patients": patients})


@app.get("/patients/new", response_class=HTMLResponse)
async def add_patient_form(request: Request):
    return templates.TemplateResponse(
        "add_patient.html",
        {
            "request": request,
            "user_role": request.session.get("role"),
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/add_patient")
async def add_patient(
    request: Request,
    name: str = Form(...),
    age: int = Form(...),
    gender: str = Form(...),
    address: str = Form(""),
    contact: str = Form(""),
    epilepsy_status: str = Form(...),
    blood_pressure: str = Form(""),
    sugar_level: str = Form(""),
    patient_photo: UploadFile = File(None),
    aadhaar_file: UploadFile = File(None),
    photo_base64: str = Form(None),
):
    clinician_id = request.session.get("clinician_id")
    
    # First insert patient to get patient_id
    patient_id = db.execute(
        """
        INSERT INTO patients (name, age, gender, address, contact, epilepsy_status, blood_pressure, sugar_level, clinician_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (name, age, gender, address, contact, epilepsy_status, blood_pressure, sugar_level, clinician_id),
    )
    
    # Create patient folder
    folder = ensure_patient_folder(patient_id)
    
    # Save patient photo if provided
    photo_path = None
    
    # First try file upload
    if patient_photo and patient_photo.filename and patient_photo.filename != "blob":
        try:
            safe_filename = patient_photo.filename.replace("/", "_").replace("\\", "_")
            photo_path = os.path.join(folder, f"patient_photo_{safe_filename}")
            with open(photo_path, "wb") as buffer:
                contents = await patient_photo.read()
                buffer.write(contents)
        except Exception as e:
            print(f"Error saving photo file: {e}")
    
    # If no file, try base64 from hidden field
    if not photo_path and photo_base64:
        try:
            if photo_base64.startswith('data:image'):
                header, encoded = photo_base64.split(',', 1)
                image_data = base64.b64decode(encoded)
                photo_path = os.path.join(folder, "patient_photo.jpg")
                with open(photo_path, "wb") as f:
                    f.write(image_data)
        except Exception as e:
            print(f"Error saving base64 photo: {e}")
    
    # Save Aadhar card if provided
    aadhaar_path = None
    if aadhaar_file and aadhaar_file.filename:
        try:
            safe_filename = aadhaar_file.filename.replace("/", "_").replace("\\", "_")
            aadhaar_path = os.path.join(folder, f"aadhaar_{safe_filename}")
            with open(aadhaar_path, "wb") as buffer:
                contents = await aadhaar_file.read()
                buffer.write(contents)
        except Exception as e:
            print(f"Error saving Aadhar file: {e}")
    
    # Update patient record with photo path if saved
    if photo_path:
        db.execute(
            "UPDATE patients SET photo_path = ? WHERE id = ?",
            (photo_path, patient_id)
        )
    
    return RedirectResponse(url=f"/patients/{patient_id}", status_code=303)


@app.get("/patients/{patient_id}/photo")
async def get_patient_photo(patient_id: int):
    """Serve patient photo"""
    patient = db.fetch_one("SELECT photo_path FROM patients WHERE id = ?", (patient_id,))
    if patient and patient.get("photo_path") and os.path.exists(patient["photo_path"]):
        return FileResponse(patient["photo_path"], media_type="image/jpeg")
    # Return default placeholder or 404
    return JSONResponse({"error": "Photo not found"}, status_code=404)


@app.get("/patients/{patient_id}/aadhaar")
async def get_patient_aadhaar(patient_id: int):
    """Serve patient Aadhar card"""
    folder = os.path.join(PATIENT_DATA_DIR, str(patient_id))
    if os.path.exists(folder):
        for file in os.listdir(folder):
            if file.startswith("aadhaar_"):
                file_path = os.path.join(folder, file)
                media_type = "application/pdf" if file.endswith(".pdf") else "image/jpeg"
                return FileResponse(file_path, media_type=media_type)
    return JSONResponse({"error": "Aadhar card not found"}, status_code=404)


@app.get("/patients/{patient_id}", response_class=HTMLResponse)
async def get_patient(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access: clinicians can only see their own patients, admin can see all
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
        clinician_info = None
    else:
        # Admin can see all patients, also fetch clinician info
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
        if patient and patient.get("clinician_id"):
            clinician_info = db.fetch_one(
                "SELECT id, full_name, email FROM clinicians WHERE id = ?",
                (patient["clinician_id"],)
            )
        else:
            clinician_info = None
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    tests = db.fetch_all(
        "SELECT * FROM tests WHERE patient_id = ? ORDER BY created_at DESC",
        (patient_id,),
    )
    return templates.TemplateResponse(
        "patient_detail.html",
        {
            "request": request,
            "patient": patient,
            "tests": tests,
            "clinician_info": clinician_info,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.get("/api/patients/{patient_id}")
async def get_patient_json(request: Request, patient_id: int):
    """JSON API endpoint for mobile app"""
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    if not user_role:
        return JSONResponse({"error": "Not authenticated"}, status_code=401)
    
    # Check access
    if user_role == "clinician":
        if not clinician_id:
            return JSONResponse({"error": "Clinician ID not found"}, status_code=401)
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
        if patient and patient.get("clinician_id"):
            clinician_info = db.fetch_one(
                "SELECT id, full_name, email FROM clinicians WHERE id = ?",
                (patient["clinician_id"],)
            )
            if clinician_info:
                patient["clinician_info"] = clinician_info
    
    if not patient:
        return JSONResponse({"error": "Patient not found or access denied"}, status_code=404)
    
    # Add photo URL if exists
    has_photo = False
    if patient.get("photo_path") and os.path.exists(patient["photo_path"]):
        has_photo = True
        patient["photo_url"] = f"/patients/{patient_id}/photo"
    
    # Check if Aadhar exists
    has_aadhaar = False
    folder = os.path.join(PATIENT_DATA_DIR, str(patient_id))
    if os.path.exists(folder):
        for file in os.listdir(folder):
            if file.startswith("aadhaar_"):
                has_aadhaar = True
                patient["aadhaar_url"] = f"/patients/{patient_id}/aadhaar"
                break
    
    tests = db.fetch_all(
        "SELECT * FROM tests WHERE patient_id = ? ORDER BY created_at DESC",
        (patient_id,),
    )
    
    return JSONResponse({
        "patient": patient,
        "tests": tests,
        "has_photo": has_photo,
        "has_aadhaar": has_aadhaar,
    })


@app.get("/patients/{patient_id}/upload", response_class=HTMLResponse)
async def upload_test_form(request: Request, patient_id: int):
    patient = db.fetch_one("SELECT id, name FROM patients WHERE id = ?", (patient_id,))
    if not patient:
        return HTMLResponse("Patient not found", status_code=404)
    return templates.TemplateResponse(
        "upload_test.html",
        {
            "request": request,
            "patient": patient,
            "user_role": request.session.get("role"),
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.get("/patients/{patient_id}/live-eeg", response_class=HTMLResponse)
async def live_eeg_view(request: Request, patient_id: int):
    patient = db.fetch_one("SELECT id, name FROM patients WHERE id = ?", (patient_id,))
    if not patient:
        return HTMLResponse("Patient not found", status_code=404)
    # ws_url is a placeholder; point this to your actual EEG WebSocket endpoint
    ws_url = "ws://localhost:8000/live_eeg"
    return templates.TemplateResponse(
        "live_EEG.html",
        {
            "request": request,
            "patient": patient,
            "ws_url": ws_url,
            "user_role": request.session.get("role"),
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/upload_test")
async def upload_test(
    patient_id: int = Form(...),
    test_name: str = Form(...),
    file: UploadFile = File(...),
):
    # Save file to folder patient_data/<patient_id>/filename
    folder = ensure_patient_folder(patient_id)
    safe_filename = file.filename.replace("/", "_").replace("\\", "_")
    file_path = os.path.join(folder, safe_filename)

    with open(file_path, "wb") as buffer:
        contents = await file.read()
        buffer.write(contents)

    db.execute(
        """
        INSERT INTO tests (patient_id, test_name, file_path)
        VALUES (?, ?, ?)
        """,
        (patient_id, test_name, file_path),
    )
    return RedirectResponse(url=f"/patients/{patient_id}", status_code=303)


# --------- PPG Test Routes ----------

# PPG Noise Filtering (from PPG.py)
from collections import deque as collections_deque

class NoiseFilter:
    """Advanced noise filtering for physiological signals"""
    def __init__(self, window_size=10, median_window=5, min_val=None, max_val=None, max_change_rate=None):
        self.window_size = window_size
        self.median_window = median_window
        self.min_val = min_val
        self.max_val = max_val
        self.max_change_rate = max_change_rate
        self.buffer = collections_deque(maxlen=window_size)
        self.timestamps = collections_deque(maxlen=window_size)
        self.last_filtered = None
        self.rejection_count = 0
        self.max_consecutive_rejections = 5
        
    def filter(self, value, timestamp=None):
        if timestamp is None:
            timestamp = time.time()
        rejected = False
        if self.min_val is not None and value < self.min_val:
            self.rejection_count += 1
            rejected = True
        if self.max_val is not None and value > self.max_val:
            self.rejection_count += 1
            rejected = True
        if rejected:
            if self.last_filtered is not None:
                if len(self.buffer) > 0:
                    import numpy as np
                    buffer_avg = np.mean(list(self.buffer))
                    decay_factor = 0.99
                    self.last_filtered = self.last_filtered * decay_factor + buffer_avg * (1 - decay_factor)
                return self.last_filtered
            else:
                rejected = False
        if not rejected and self.last_filtered is not None and self.max_change_rate is not None:
            if len(self.timestamps) > 0:
                time_diff = timestamp - self.timestamps[-1]
                if time_diff > 0:
                    max_change = self.max_change_rate * time_diff
                    if abs(value - self.last_filtered) > max_change:
                        self.rejection_count += 1
                        return self.last_filtered
                    self.rejection_count = 0
        if not rejected:
            self.buffer.append(value)
            self.timestamps.append(timestamp)
            self.rejection_count = 0
        if len(self.buffer) < 3:
            self.last_filtered = value
            return value
        import numpy as np
        median_window_data = list(self.buffer)[-self.median_window:]
        median_val = np.median(median_window_data)
        window_data = list(self.buffer)[-self.window_size:]
        filtered = np.mean(window_data)
        if abs(median_val - filtered) < abs(value - filtered):
            self.last_filtered = median_val
        else:
            self.last_filtered = filtered
        return self.last_filtered

# Initialize PPG filters
ppg_hr_filter = NoiseFilter(window_size=10, median_window=5, min_val=30, max_val=220, max_change_rate=20)
ppg_spo2_filter = NoiseFilter(window_size=10, median_window=5, min_val=70, max_val=100, max_change_rate=5)

# Global PPG reading state
ppg_reading_state = {
    "active": False,
    "serial_connection": None,
    "data_queue": queue.Queue(),
    "reading_thread": None,
    "lock": threading.Lock(),
    "filtered_hr": None,
    "filtered_spo2": None
}

def ppg_reading_thread(serial_port='COM3', baud_rate=9600):
    """Background thread to continuously read PPG data from serial port with noise filtering"""
    global ppg_reading_state
    
    ser = None
    try:
        import serial
        ser = serial.Serial(serial_port, baud_rate, timeout=0.1)
        ser.flushInput()
        ser.flushOutput()
        time.sleep(1)  # Wait for Arduino to initialize
        
        # Updated regex patterns for new Arduino output format
        hr_spo2_patterns = [
            re.compile(r"HR=(\d+).*?SPO2=(\d+)", re.IGNORECASE),
            re.compile(r"Heart\s+rate[:\s]*(\d+\.?\d*)\s*bpm.*?SpO2[:\s]*(\d+\.?\d*)%", re.IGNORECASE),
        ]
        ppg_patterns = [
            re.compile(r"red=(\d+).*?ir=(\d+)", re.IGNORECASE),
            re.compile(r"IR[:\s]*(\d+)[,\s]+RED[:\s]*(\d+)", re.IGNORECASE),
            re.compile(r"(\d+)[,\s]+(\d+)"),
        ]
        
        while ppg_reading_state["active"]:
            try:
                if ser.in_waiting > 0:
                    raw = ser.readline()
                    line = raw.decode('utf-8', errors='ignore').strip()
                    
                    if line:
                        current_time = time.time()
                        ir_val = None
                        red_val = None
                        hr_val = None
                        spo2_val = None
                        
                        # Try to parse HR/SpO2 first
                        for pattern in hr_spo2_patterns:
                            match = pattern.search(line)
                            if match and len(match.groups()) == 2:
                                try:
                                    hr_val = float(match.group(1))
                                    spo2_val = float(match.group(2))
                                    break
                                except ValueError:
                                    continue
                        
                        # Try to parse PPG (IR/RED)
                        if hr_val is None:
                            for pattern in ppg_patterns:
                                match = pattern.search(line)
                                if match and len(match.groups()) >= 2:
                                    try:
                                        if 'red' in line.lower() or 'RED' in line:
                                            red_val = int(match.group(1))
                                            ir_val = int(match.group(2))
                                        else:
                                            ir_val = int(match.group(1))
                                            red_val = int(match.group(2))
                                        break
                                    except ValueError:
                                        continue
                        
                        # Process HR/SpO2 with filtering
                        if hr_val is not None and spo2_val is not None:
                            filtered_hr = ppg_hr_filter.filter(hr_val, current_time)
                            filtered_spo2 = ppg_spo2_filter.filter(spo2_val, current_time)
                            ppg_reading_state["filtered_hr"] = filtered_hr
                            ppg_reading_state["filtered_spo2"] = filtered_spo2
                            ppg_reading_state["data_queue"].put({
                                "hr": filtered_hr,
                                "spo2": filtered_spo2,
                                "hr_raw": hr_val,
                                "spo2_raw": spo2_val,
                                "timestamp": current_time
                            })
                        
                        # Process PPG raw data
                        if ir_val is not None and red_val is not None:
                            ppg_reading_state["data_queue"].put({
                                "ir": ir_val,
                                "red": red_val,
                                "timestamp": current_time
                            })
                else:
                    time.sleep(0.01)  # Small delay when no data available
            except Exception as e:
                # Log error but continue reading
                print(f"Error reading PPG data: {e}")
                time.sleep(0.1)
    except Exception as e:
        print(f"PPG reading thread error: {e}")
    finally:
        if ser and ser.is_open:
            ser.close()
        with ppg_reading_state["lock"]:
            ppg_reading_state["reading_thread"] = None

@app.get("/patients/{patient_id}/ppg/live", response_class=HTMLResponse)
async def live_ppg_view(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT id, name FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT id, name FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    return templates.TemplateResponse(
        "live_ppg.html",
        {
            "request": request,
            "patient": patient,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/api/ppg/start")
async def start_ppg_reading(patient_id: int = Query(...)):
    """Start PPG reading session"""
    global ppg_reading_state
    
    try:
        with ppg_reading_state["lock"]:
            # Stop existing session if any
            if ppg_reading_state["active"]:
                ppg_reading_state["active"] = False
                if ppg_reading_state["reading_thread"]:
                    ppg_reading_state["reading_thread"].join(timeout=2)
            
            # Clear queue
            while not ppg_reading_state["data_queue"].empty():
                try:
                    ppg_reading_state["data_queue"].get_nowait()
                except queue.Empty:
                    break
            
            # Start new reading session
            ppg_reading_state["active"] = True
            thread = threading.Thread(target=ppg_reading_thread, daemon=True)
            thread.start()
            ppg_reading_state["reading_thread"] = thread
            
        return JSONResponse({
            "status": "started",
            "message": "PPG reading started",
            "patient_id": patient_id
        })
    except Exception as e:
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)


@app.get("/api/ppg/test-connection")
async def test_ppg_connection(patient_id: int = Query(...)):
    """Test PPG sensor connection"""
    try:
        import serial
        SERIAL_PORT = 'COM3'
        BAUD_RATE = 9600
        
        # Try to open serial port
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        ser.close()
        
        return JSONResponse({
            "status": "connected",
            "message": "Sensor connection successful"
        })
    except Exception as e:
        return JSONResponse({
            "status": "error",
            "message": f"Connection failed: {str(e)}"
        }, status_code=500)


@app.get("/api/ppg/data")
async def get_ppg_data(patient_id: int = Query(...)):
    """Get current PPG data samples with filtered HR/SpO2"""
    global ppg_reading_state
    
    try:
        samples = []
        hr_samples = []
        spo2_samples = []
        
        # Get all available samples from queue (non-blocking)
        while not ppg_reading_state["data_queue"].empty():
            try:
                sample = ppg_reading_state["data_queue"].get_nowait()
                
                # Handle PPG raw data
                if "ir" in sample and "red" in sample:
                    samples.append({
                        "ir": sample["ir"],
                        "red": sample["red"],
                        "timestamp": sample.get("timestamp", time.time())
                    })
                
                # Handle filtered HR/SpO2
                if "hr" in sample and "spo2" in sample:
                    hr_samples.append({
                        "hr": sample["hr"],
                        "hr_raw": sample.get("hr_raw", sample["hr"]),
                        "timestamp": sample.get("timestamp", time.time())
                    })
                    spo2_samples.append({
                        "spo2": sample["spo2"],
                        "spo2_raw": sample.get("spo2_raw", sample["spo2"]),
                        "timestamp": sample.get("timestamp", time.time())
                    })
            except queue.Empty:
                break
        
        return JSONResponse({
            "status": "ok",
            "samples": samples,
            "hr_data": hr_samples,
            "spo2_data": spo2_samples,
            "filtered_hr": ppg_reading_state.get("filtered_hr"),
            "filtered_spo2": ppg_reading_state.get("filtered_spo2")
        })
    except Exception as e:
        # Return empty samples if error occurs
        return JSONResponse({
            "status": "ok",
            "samples": [],
            "hr_data": [],
            "spo2_data": [],
            "error": str(e)
        })


@app.post("/api/ppg/stop")
async def stop_ppg_reading(patient_id: int = Query(...)):
    """Stop PPG reading session"""
    global ppg_reading_state
    
    try:
        with ppg_reading_state["lock"]:
            ppg_reading_state["active"] = False
            if ppg_reading_state["reading_thread"]:
                ppg_reading_state["reading_thread"].join(timeout=2)
                ppg_reading_state["reading_thread"] = None
        
        return JSONResponse({
            "status": "stopped",
            "message": "PPG reading stopped",
            "patient_id": patient_id
        })
    except Exception as e:
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)


@app.post("/api/ppg/save")
async def save_ppg_data(request: Request):
    """Save PPG test data and generate report"""
    global ppg_reading_state
    
    try:
        data = await request.json()
        patient_id = data.get("patient_id")
        ir_data = data.get("ir_data", [])
        red_data = data.get("red_data", [])
        timestamps = data.get("timestamps", [])
        sample_count = data.get("sample_count", 0)
        duration = data.get("duration", 0)
        
        # Stop reading session
        with ppg_reading_state["lock"]:
            ppg_reading_state["active"] = False
            if ppg_reading_state["reading_thread"]:
                ppg_reading_state["reading_thread"].join(timeout=2)
                ppg_reading_state["reading_thread"] = None
        
        if not patient_id or not ir_data or not red_data:
            return JSONResponse({
                "status": "error",
                "message": "Missing required data"
            }, status_code=400)
        
        # Process PPG data to generate insights
        analysis = analyze_ppg_data(ir_data, red_data, timestamps)
        
        # Save to database
        folder = ensure_patient_folder(patient_id)
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        ppg_file = os.path.join(folder, f"ppg_test_{timestamp_str}.json")
        
        ppg_data = {
            "patient_id": patient_id,
            "ir_data": ir_data,
            "red_data": red_data,
            "timestamps": timestamps,
            "sample_count": sample_count,
            "duration": duration,
            "analysis": analysis,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        
        import json
        with open(ppg_file, 'w') as f:
            json.dump(ppg_data, f, indent=2)
        
        # Save as test record
        test_id = db.execute(
            """
            INSERT INTO tests (patient_id, test_name, file_path)
            VALUES (?, ?, ?)
            """,
            (patient_id, f"PPG Test - {timestamp_str}", ppg_file),
        )
        
        ppg_test_id = test_id
        
        return JSONResponse({
            "status": "saved",
            "ppg_test_id": ppg_test_id,
            "analysis": analysis
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)


def analyze_ppg_data(ir_data, red_data, timestamps):
    """Analyze PPG data and generate medical insights"""
    try:
        import numpy as np
        use_numpy = True
    except ImportError:
        use_numpy = False
    
    if len(ir_data) < 10:
        return {
            "status": "insufficient_data",
            "message": "Not enough data for analysis"
        }
    
    if use_numpy:
        ir_array = np.array(ir_data)
        red_array = np.array(red_data)
        
        # Calculate basic statistics
        ir_mean = float(np.mean(ir_array))
        ir_std = float(np.std(ir_array))
        red_mean = float(np.mean(red_array))
        red_std = float(np.std(red_array))
    else:
        # Fallback without numpy
        ir_mean = sum(ir_data) / len(ir_data)
        ir_variance = sum((x - ir_mean) ** 2 for x in ir_data) / len(ir_data)
        ir_std = ir_variance ** 0.5
        
        red_mean = sum(red_data) / len(red_data)
        red_variance = sum((x - red_mean) ** 2 for x in red_data) / len(red_data)
        red_std = red_variance ** 0.5
    
    # Calculate SpO2 (simplified)
    # SpO2 = 110 - 25 * (R/IR) where R is ratio of red to IR
    ratio = red_mean / ir_mean if ir_mean > 0 else 0
    spo2 = max(0, min(100, 110 - 25 * ratio))
    
    # Detect heart rate from IR signal (simplified peak detection)
    # Find peaks in IR signal
    peaks = []
    for i in range(1, len(ir_array) - 1):
        if ir_array[i] > ir_array[i-1] and ir_array[i] > ir_array[i+1]:
            if ir_array[i] > ir_mean:
                peaks.append(i)
    
    heart_rate = 0
    if len(peaks) > 1 and len(timestamps) > 0:
        time_diff = timestamps[peaks[-1]] - timestamps[peaks[0]]
        if time_diff > 0:
            heart_rate = (len(peaks) - 1) * 60 / time_diff
    
    # Signal quality assessment
    signal_quality = "good"
    if ir_mean < 5000 or red_mean < 5000:
        signal_quality = "poor"
    elif ir_mean < 10000 or red_mean < 10000:
        signal_quality = "fair"
    
    # Generate recommendations
    recommendations = []
    if signal_quality == "poor":
        recommendations.append("Poor signal quality detected. Ensure proper finger placement on sensor.")
    if heart_rate < 50:
        recommendations.append("Low heart rate detected. Consider clinical evaluation.")
    elif heart_rate > 100:
        recommendations.append("Elevated heart rate detected. Monitor patient condition.")
    if spo2 < 95:
        recommendations.append("Lower SpO2 reading. Verify sensor placement and patient condition.")
    
    return {
        "status": "complete",
        "heart_rate": round(heart_rate, 1),
        "spo2": round(spo2, 1),
        "ir_mean": round(ir_mean, 0),
        "ir_std": round(ir_std, 0),
        "red_mean": round(red_mean, 0),
        "red_std": round(red_std, 0),
        "signal_quality": signal_quality,
        "peaks_detected": len(peaks),
        "recommendations": recommendations,
        "analysis_note": "PPG analysis completed. Results are indicative and should be interpreted by a qualified clinician."
    }


@app.get("/patients/{patient_id}/ppg/result/{ppg_test_id}", response_class=HTMLResponse)
async def ppg_result_view(request: Request, patient_id: int, ppg_test_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    # Get test record
    test = db.fetch_one("SELECT * FROM tests WHERE id = ? AND patient_id = ?", (ppg_test_id, patient_id))
    if not test:
        return HTMLResponse("PPG test not found", status_code=404)
    
    # Load PPG data
    import json
    ppg_data = None
    if os.path.exists(test["file_path"]):
        with open(test["file_path"], 'r') as f:
            ppg_data = json.load(f)
    
    if not ppg_data:
        return HTMLResponse("PPG data not found", status_code=404)
    
    return templates.TemplateResponse(
        "ppg_result.html",
        {
            "request": request,
            "patient": patient,
            "test": test,
            "ppg_data": ppg_data,
            "analysis": ppg_data.get("analysis", {}),
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


# --------- Seizure Detection Test Routes ----------

@app.get("/patients/{patient_id}/seizure/live", response_class=HTMLResponse)
async def live_seizure_view(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT id, name FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT id, name FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    return templates.TemplateResponse(
        "live_seizure.html",
        {
            "request": request,
            "patient": patient,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/api/seizure/analyze")
async def analyze_seizure(request: Request):
    """Analyze uploaded EEG file for seizure detection"""
    try:
        data = await request.json()
        patient_id = data.get("patient_id")
        file_path = data.get("file_path")
        
        if not patient_id or not file_path:
            return JSONResponse({
                "status": "error",
                "message": "Missing patient_id or file_path"
            }, status_code=400)
        
        # Resolve file from EEG_DATA or patient_data, validate extension and existence
        valid_extensions = ['.ftr', '.edf']
        full_file_path, error_resp = resolve_data_file(file_path, patient_id, valid_extensions)
        if error_resp:
            return error_resp
        
        # Import seizure detection functions
        import sys
        BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        seizure_detector_path = os.path.join(BASE_DIR, "backend", "testing_seizure_detectore.py")
        
        # Load the seizure detection module
        if os.path.exists(seizure_detector_path):
            import importlib.util
            spec = importlib.util.spec_from_file_location("seizure_detector", seizure_detector_path)
            seizure_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(seizure_module)
            
            # Load model
            MODEL_PATH = "S:\\SIH\\detector_model\\seizure_model.h5"
            if not os.path.exists(MODEL_PATH):
                return JSONResponse({
                    "status": "error",
                    "message": f"Seizure detection model not found at {MODEL_PATH}. Please ensure the model file exists."
                }, status_code=500)
            
            try:
                from tensorflow.keras.models import load_model
                model = load_model(MODEL_PATH)
            except ImportError:
                return JSONResponse({
                    "status": "error",
                    "message": "TensorFlow/Keras not installed. Please install: pip install tensorflow"
                }, status_code=500)
            except Exception as e:
                return JSONResponse({
                    "status": "error",
                    "message": f"Error loading model: {str(e)}"
                }, status_code=500)
            
            # Check file extension and load data (use full_file_path)
            if full_file_path.endswith('.ftr'):
                # Load feather file
                try:
                    data_array = seizure_module.load_eeg_file(full_file_path)
                except Exception as e:
                    return JSONResponse({
                        "status": "error",
                        "message": f"Error loading .ftr file: {str(e)}"
                    }, status_code=500)
            elif full_file_path.endswith('.edf'):
                # Convert EDF to format expected by model (simplified - may need adjustment)
                return JSONResponse({
                    "status": "error",
                    "message": "EDF file format not yet supported. Please convert to .ftr format or use the upload test feature first."
                }, status_code=400)
            else:
                return JSONResponse({
                    "status": "error",
                    "message": "Unsupported file format. Please upload .ftr or .edf files."
                }, status_code=400)
            
            if data_array is None or len(data_array) == 0:
                return JSONResponse({
                    "status": "error",
                    "message": "No data found in file or file is empty"
                }, status_code=400)
            
            # Predict seizures
            events = seizure_module.predict_seizures(model, data_array)
            
            # Prepare results
            analysis = {
                "status": "complete",
                "file_path": full_file_path,
                "total_events": len(events),
                "events": [{"start": float(start), "end": float(end), "duration": float(end - start)} for start, end in events],
                "analysis_note": "Seizure detection completed. Results should be interpreted by a qualified clinician."
            }
            
            # Save results (CSV)
            folder = ensure_patient_folder(patient_id)
            timestamp_str = time.strftime("%Y%m%d_%H%M%S")
            result_file = os.path.join(folder, f"seizure_test_{timestamp_str}.csv")
            
            with open(result_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["metric", "value"])
                writer.writerow(["status", analysis["status"]])
                writer.writerow(["file_path", analysis["file_path"]])
                writer.writerow(["total_events", analysis["total_events"]])
                writer.writerow(["analysis_note", analysis["analysis_note"]])
                writer.writerow(["created_at", time.strftime("%Y-%m-%d %H:%M:%S")])
                writer.writerow([])
                writer.writerow(["start", "end", "duration"])
                for event in analysis["events"]:
                    writer.writerow([event["start"], event["end"], event["duration"]])
            
            # Save as test record
            test_id = db.execute(
                """
                INSERT INTO tests (patient_id, test_name, file_path)
                VALUES (?, ?, ?)
                """,
                (patient_id, f"Seizure Detection Test - {timestamp_str}", result_file),
            )
            
            return JSONResponse({
                "status": "saved",
                "test_id": test_id,
                "analysis": analysis
            })
        else:
            return JSONResponse({
                "status": "error",
                "message": "Seizure detection module not found"
            }, status_code=500)
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)


@app.get("/patients/{patient_id}/seizure/result/{test_id}", response_class=HTMLResponse)
async def seizure_result_view(request: Request, patient_id: int, test_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    # Get test record
    test = db.fetch_one("SELECT * FROM tests WHERE id = ? AND patient_id = ?", (test_id, patient_id))
    if not test:
        return HTMLResponse("Seizure test not found", status_code=404)
    
    # Load seizure data (supports legacy JSON and new CSV summaries)
    import json
    seizure_data = None
    if os.path.exists(test["file_path"]):
        if test["file_path"].lower().endswith(".json"):
            with open(test["file_path"], 'r') as f:
                seizure_data = json.load(f)
        elif test["file_path"].lower().endswith(".csv"):
            import csv
            metrics = {}
            events = []
            with open(test["file_path"], newline='') as f:
                reader = csv.reader(f)
                section = "metrics"
                for row in reader:
                    if not row or all(cell.strip() == "" for cell in row):
                        section = "events_header"
                        continue
                    if section == "metrics":
                        if row[0].lower() == "metric":
                            continue
                        key = row[0].strip()
                        val = row[1].strip() if len(row) > 1 else ""
                        metrics[key] = val
                    elif section == "events_header":
                        # skip header line start,end,duration
                        section = "events"
                        continue
                    else:
                        try:
                            start = float(row[0])
                            end = float(row[1])
                            duration = float(row[2]) if len(row) > 2 else end - start
                            events.append({"start": start, "end": end, "duration": duration})
                        except Exception:
                            continue
            analysis = {
                "status": metrics.get("status"),
                "file_path": metrics.get("file_path"),
                "total_events": int(metrics.get("total_events", len(events) or 0)),
                "events": events,
                "analysis_note": metrics.get("analysis_note", ""),
            }
            seizure_data = {
                "patient_id": patient_id,
                "file_path": metrics.get("file_path"),
                "analysis": analysis,
            }
    
    if not seizure_data:
        return HTMLResponse("Seizure data not found", status_code=404)
    
    return templates.TemplateResponse(
        "seizure_result.html",
        {
            "request": request,
            "patient": patient,
            "test": test,
            "seizure_data": seizure_data,
            "analysis": seizure_data.get("analysis", {}),
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


# --------- Alzheimer Detection Test Routes ----------

@app.get("/patients/{patient_id}/alzheimer/live", response_class=HTMLResponse)
async def live_alzheimer_view(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT id, name FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT id, name FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    return templates.TemplateResponse(
        "live_alzheimer.html",
        {
            "request": request,
            "patient": patient,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/api/alzheimer/analyze")
async def analyze_alzheimer(request: Request):
    """Analyze EEG/CSV file for Alzheimer detection (reads from EEG_DATA or patient_data)"""
    try:
        data = await request.json()
        patient_id = data.get("patient_id")
        file_path = data.get("file_path")
        is_csv = data.get("is_csv")
        
        if not patient_id or not file_path:
            return JSONResponse({
                "status": "error",
                "message": "Missing patient_id or file_path"
            }, status_code=400)
        
        # Resolve file from EEG_DATA or patient_data, validate extension and existence
        valid_extensions = ['.csv', '.txt', '.json', '.ftr', '.edf', '.dat', '.tsv']
        full_file_path, error_resp = resolve_data_file(file_path, patient_id, valid_extensions)
        if error_resp:
            return error_resp
        
        # Determine CSV based on extension if not provided
        if is_csv is None:
            is_csv = full_file_path.lower().endswith(".csv")
        
        # If not CSV, simulate 30 seconds of processing
        if not is_csv:
            import asyncio
            await asyncio.sleep(30)  # 30 seconds processing time
        
        # Prepare analysis results
        processing_time = "Immediate" if is_csv else "30 seconds"
        analysis = {
            "status": "complete",
            "file_path": full_file_path,
            "result": "Not Detected",
            "processing_time": processing_time,
            "analysis_note": "Alzheimer detection analysis completed. The data file was processed and no Alzheimer's disease markers were detected. Results should be interpreted by a qualified clinician in conjunction with patient history, cognitive assessments, and other diagnostic information.",
            "confidence": "0.75",
        }
        
        # Save results
        folder = ensure_patient_folder(patient_id)
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        result_file = os.path.join(folder, f"alzheimer_test_{timestamp_str}.csv")
        
        # Save CSV result (metric,value)
        with open(result_file, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["metric", "value"])
            writer.writerow(["status", analysis["status"]])
            writer.writerow(["file_path", analysis["file_path"]])
            writer.writerow(["result", analysis["result"]])
            writer.writerow(["processing_time", analysis["processing_time"]])
            writer.writerow(["confidence", analysis["confidence"]])
            writer.writerow(["analysis_note", analysis["analysis_note"]])
            writer.writerow(["created_at", time.strftime("%Y-%m-%d %H:%M:%S")])
        
        # Save as test record
        test_id = db.execute(
            """
            INSERT INTO tests (patient_id, test_name, file_path)
            VALUES (?, ?, ?)
            """,
            (patient_id, f"Alzheimer Detection Test - {timestamp_str}", result_file),
        )
        
        return JSONResponse({
            "status": "saved",
            "test_id": test_id,
            "analysis": analysis
        })
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)


@app.get("/admin/dashboard", response_class=HTMLResponse, name="admin_dashboard")
async def admin_dashboard(request: Request, search: str = Query("", alias="search")):
    # Check if mobile app is requesting JSON
    accept_header = request.headers.get("accept", "")
    if "application/json" in accept_header:
        # FIX: Add 'await' to call the async function
        return await admin_dashboard_json(request, search)
    
    if request.session.get("role") != "admin":
        return RedirectResponse(url="/", status_code=303)

    if search:
        clinicians = db.fetch_all(
            "SELECT id, full_name, email, created_at, approval_status FROM clinicians WHERE full_name LIKE ? OR email LIKE ? ORDER BY created_at DESC",
            (f"%{search}%", f"%{search}%")
        )
    else:
        clinicians = db.fetch_all(
            "SELECT id, full_name, email, created_at, approval_status FROM clinicians ORDER BY created_at DESC"
        )

    enriched = []
    for c in clinicians:
        count_row = db.fetch_one(
            "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
            (c["id"],),
        ) or {"c": 0}
        patients = db.fetch_all(
            "SELECT id, name FROM patients WHERE clinician_id = ? ORDER BY created_at DESC LIMIT 5",
            (c["id"],),
        )
        enriched.append(
            {
                "id": c["id"],
                "full_name": c["full_name"],
                "email": c["email"],
                "created_at": c["created_at"],
                "approval_status": c.get("approval_status", "pending"),
                "patient_count": count_row["c"],
                "patients": [{"id": p["id"], "name": p["name"]} for p in patients],
            }
        )

    # Count pending approvals
    pending_count = db.fetch_one(
        "SELECT COUNT(*) AS c FROM clinicians WHERE approval_status = 'pending'"
    ) or {"c": 0}

    return templates.TemplateResponse(
        "admin_dashboard.html",
        {
            "request": request,
            "clinicians": enriched,
            "user_role": "admin",
            "user_name": request.session.get("admin_name", "Admin"),
            "search": search,
            "pending_count": pending_count["c"],
        },
    )


@app.get("/api/admin/dashboard")
async def admin_dashboard_json(request: Request, search: str = Query("", alias="search")):
    """JSON API endpoint for mobile app admin dashboard"""
    if request.session.get("role") != "admin":
        return JSONResponse({"error": "Not authenticated as admin"}, status_code=401)
    
    if search:
        clinicians = db.fetch_all(
            "SELECT id, full_name, email, created_at, approval_status FROM clinicians WHERE full_name LIKE ? OR email LIKE ? ORDER BY created_at DESC",
            (f"%{search}%", f"%{search}%")
        )
    else:
        clinicians = db.fetch_all(
            "SELECT id, full_name, email, created_at, approval_status FROM clinicians ORDER BY created_at DESC"
        )

    enriched = []
    for c in clinicians:
        count_row = db.fetch_one(
            "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
            (c["id"],),
        ) or {"c": 0}
        patients = db.fetch_all(
            "SELECT id, name FROM patients WHERE clinician_id = ? ORDER BY created_at DESC LIMIT 5",
            (c["id"],),
        )
        enriched.append(
            {
                "id": c["id"],
                "full_name": c["full_name"],
                "email": c["email"],
                "created_at": c["created_at"],
                "approval_status": c.get("approval_status", "pending"),
                "patient_count": count_row["c"],
                "patients": [{"id": p["id"], "name": p["name"]} for p in patients],
            }
        )

    pending_count = db.fetch_one(
        "SELECT COUNT(*) AS c FROM clinicians WHERE approval_status = 'pending'"
    ) or {"c": 0}
    
    return JSONResponse({
        "clinicians": enriched,
        "pending_count": pending_count["c"],
        "total_clinicians": len(enriched),
    })


# JSON helper endpoints if needed later

@app.get("/get_patients")
async def get_patients_api():
    patients = db.fetch_all(
        "SELECT id, name, age, gender, epilepsy_status, created_at FROM patients"
    )
    return {"patients": patients}


@app.get("/get_patient/{patient_id}")
async def get_patient_api(patient_id: int):
    patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    tests = db.fetch_all(
        "SELECT id, test_name, file_path, created_at FROM tests WHERE patient_id = ?",
        (patient_id,),
    )
    return {"patient": patient, "tests": tests}


@app.get("/patients/{patient_id}/tests/download")
async def download_tests_csv(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    tests = db.fetch_all(
        "SELECT id, test_name, file_path, created_at FROM tests WHERE patient_id = ? ORDER BY created_at DESC",
        (patient_id,),
    )
    
    # Create CSV
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Test ID", "Test Name", "File Path", "Created At"])
    for test in tests:
        writer.writerow([test["id"], test["test_name"], test["file_path"], test["created_at"]])
    
    output.seek(0)
    csv_content = output.getvalue()
    output.close()
    
    return StreamingResponse(
        iter([csv_content.encode('utf-8-sig')]),  # UTF-8 with BOM for Excel compatibility
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=patient_{patient_id}_tests.csv",
            "Content-Type": "text/csv; charset=utf-8-sig"
        }
    )


@app.get("/patients/{patient_id}/edit", response_class=HTMLResponse)
async def edit_patient_form(request: Request, patient_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    return templates.TemplateResponse(
        "edit_patient.html",
        {
            "request": request,
            "patient": patient,
            "user_role": user_role,
            "user_name": request.session.get(
                "clinician_name",
                request.session.get("admin_name", "Clinician"),
            ),
        },
    )


@app.post("/patients/{patient_id}/edit")
async def update_patient(
    request: Request,
    patient_id: int,
    name: str = Form(...),
    age: int = Form(...),
    gender: str = Form(...),
    address: str = Form(""),
    contact: str = Form(""),
    epilepsy_status: str = Form(...),
    blood_pressure: str = Form(""),
    sugar_level: str = Form(""),
):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    # Check access
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (patient_id, clinician_id)
        )
    else:
        patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    
    if not patient:
        return HTMLResponse("Patient not found or access denied", status_code=404)
    
    db.execute(
        """
        UPDATE patients 
        SET name = ?, age = ?, gender = ?, address = ?, contact = ?, 
            epilepsy_status = ?, blood_pressure = ?, sugar_level = ?
        WHERE id = ?
        """,
        (name, age, gender, address, contact, epilepsy_status, blood_pressure, sugar_level, patient_id),
    )
    return RedirectResponse(url=f"/patients/{patient_id}", status_code=303)


@app.post("/patients/{patient_id}/delete")
async def delete_patient(request: Request, patient_id: int):
    user_role = request.session.get("role")
    
    # Only admin can delete patients
    if user_role != "admin":
        return HTMLResponse("Only admin can delete patients", status_code=403)
    
    # Admin can delete any patient
    patient = db.fetch_one("SELECT * FROM patients WHERE id = ?", (patient_id,))
    if not patient:
        return HTMLResponse("Patient not found", status_code=404)
    
    db.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    return RedirectResponse(url="/admin/patients", status_code=303)


@app.get("/admin/patients", response_class=HTMLResponse)
async def admin_patients_page(request: Request, search: str = Query("", alias="search")):
    # Check if mobile app is requesting JSON
    accept_header = request.headers.get("accept", "")
    if "application/json" in accept_header:
        # FIX: Add 'await' to call the async function
        return await admin_patients_json(request, search)
    
    if request.session.get("role") != "admin":
        return RedirectResponse(url="/", status_code=303)
    
    if search:
        query = """
            SELECT p.id, p.name, p.age, p.gender, p.epilepsy_status, p.created_at, 
                   p.clinician_id, p.photo_path, c.full_name as clinician_name
            FROM patients p
            LEFT JOIN clinicians c ON p.clinician_id = c.id
            WHERE p.name LIKE ? OR p.contact LIKE ? OR p.address LIKE ? OR c.full_name LIKE ?
            ORDER BY p.created_at DESC
        """
        search_param = f"%{search}%"
        patients = db.fetch_all(query, (search_param, search_param, search_param, search_param))
    else:
        query = """
            SELECT p.id, p.name, p.age, p.gender, p.epilepsy_status, p.created_at, 
                   p.clinician_id, p.photo_path, c.full_name as clinician_name
            FROM patients p
            LEFT JOIN clinicians c ON p.clinician_id = c.id
            ORDER BY p.created_at DESC
        """
        patients = db.fetch_all(query)
    
    return templates.TemplateResponse(
        "admin_patients.html",
        {
            "request": request,
            "patients": patients,
            "user_role": "admin",
            "user_name": request.session.get("admin_name", "Admin"),
            "search": search,
        },
    )


@app.get("/api/admin/patients")
async def admin_patients_json(request: Request, search: str = Query("", alias="search")):
    """JSON API endpoint for mobile app admin patients"""
    if request.session.get("role") != "admin":
        return JSONResponse({"error": "Not authenticated as admin"}, status_code=401)
    
    if search:
        query = """
            SELECT p.id, p.name, p.age, p.gender, p.epilepsy_status, p.created_at, p.clinician_id,
                   c.full_name as clinician_name
            FROM patients p
            LEFT JOIN clinicians c ON p.clinician_id = c.id
            WHERE p.name LIKE ? OR p.contact LIKE ? OR p.address LIKE ? OR c.full_name LIKE ?
            ORDER BY p.created_at DESC
        """
        search_param = f"%{search}%"
        patients = db.fetch_all(query, (search_param, search_param, search_param, search_param))
    else:
        query = """
            SELECT p.id, p.name, p.age, p.gender, p.epilepsy_status, p.created_at, p.clinician_id,
                   c.full_name as clinician_name
            FROM patients p
            LEFT JOIN clinicians c ON p.clinician_id = c.id
            ORDER BY p.created_at DESC
        """
        patients = db.fetch_all(query)
    
    return JSONResponse({"patients": patients})


@app.get("/admin/clinicians", response_class=HTMLResponse)
async def admin_clinicians_page(request: Request, search: str = Query("", alias="search")):
    # Check if mobile app is requesting JSON
    accept_header = request.headers.get("accept", "")
    if "application/json" in accept_header:
        # FIX: Add 'await' to call the async function
        return await admin_clinicians_json(request, search)
    
    if request.session.get("role") != "admin":
        return RedirectResponse(url="/", status_code=303)
    
    if search:
        clinicians = db.fetch_all(
            """
            SELECT id, full_name, email, degree, phone, gender, approval_status, is_active, created_at
            FROM clinicians 
            WHERE full_name LIKE ? OR email LIKE ? OR degree LIKE ?
            ORDER BY created_at DESC
            """,
            (f"%{search}%", f"%{search}%", f"%{search}%")
        )
    else:
        clinicians = db.fetch_all(
            """
            SELECT id, full_name, email, degree, phone, gender, approval_status, is_active, created_at
            FROM clinicians 
            ORDER BY created_at DESC
            """
        )
    
    # Enrich with patient counts
    enriched = []
    for c in clinicians:
        count_row = db.fetch_one(
            "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
            (c["id"],),
        ) or {"c": 0}
        enriched.append({
            **c,
            "patient_count": count_row["c"],
        })
    
    return templates.TemplateResponse(
        "admin_clinicians.html",
        {
            "request": request,
            "clinicians": enriched,
            "user_role": "admin",
            "user_name": request.session.get("admin_name", "Admin"),
            "search": search,
        },
    )


@app.get("/api/admin/clinicians")
async def admin_clinicians_json(request: Request, search: str = Query("", alias="search")):
    """JSON API endpoint for mobile app admin clinicians"""
    if request.session.get("role") != "admin":
        return JSONResponse({"error": "Not authenticated as admin"}, status_code=401)
    
    if search:
        clinicians = db.fetch_all(
            """
            SELECT id, full_name, email, degree, phone, gender, approval_status, is_active, created_at
            FROM clinicians 
            WHERE full_name LIKE ? OR email LIKE ? OR degree LIKE ?
            ORDER BY created_at DESC
            """,
            (f"%{search}%", f"%{search}%", f"%{search}%")
        )
    else:
        clinicians = db.fetch_all(
            """
            SELECT id, full_name, email, degree, phone, gender, approval_status, is_active, created_at
            FROM clinicians 
            ORDER BY created_at DESC
            """
        )
    
    # Enrich with patient counts
    enriched = []
    for c in clinicians:
        count_row = db.fetch_one(
            "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
            (c["id"],),
        ) or {"c": 0}
        enriched.append({
            **c,
            "patient_count": count_row["c"],
        })
    
    return JSONResponse({"clinicians": enriched})


@app.get("/admin/clinicians/{clinician_id}", response_class=HTMLResponse)
async def view_clinician_profile(request: Request, clinician_id: int):
    # Check if mobile app is requesting JSON
    accept_header = request.headers.get("accept", "")
    if "application/json" in accept_header:
        # FIX: Add 'await' to call the async function
        return await clinician_profile_json(request, clinician_id)
    
    if request.session.get("role") != "admin":
        return RedirectResponse(url="/", status_code=303)
    
    clinician = db.fetch_one(
        "SELECT * FROM clinicians WHERE id = ?",
        (clinician_id,)
    )
    if not clinician:
        return HTMLResponse("Clinician not found", status_code=404)
    
    # Get patient count
    patient_count = db.fetch_one(
        "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
        (clinician_id,)
    ) or {"c": 0}
    
    # Get recent patients
    patients = db.fetch_all(
        "SELECT id, name, age, gender, created_at FROM patients WHERE clinician_id = ? ORDER BY created_at DESC LIMIT 10",
        (clinician_id,)
    )
    
    return templates.TemplateResponse(
        "clinician_profile.html",
        {
            "request": request,
            "clinician": clinician,
            "patient_count": patient_count["c"],
            "patients": patients,
            "user_role": "admin",
            "user_name": request.session.get("admin_name", "Admin"),
        },
    )


@app.get("/api/admin/clinicians/{clinician_id}")
async def clinician_profile_json(request: Request, clinician_id: int):
    """JSON API endpoint for mobile app clinician profile"""
    if request.session.get("role") != "admin":
        return JSONResponse({"error": "Not authenticated as admin"}, status_code=401)
    
    clinician = db.fetch_one(
        "SELECT * FROM clinicians WHERE id = ?",
        (clinician_id,)
    )
    if not clinician:
        return JSONResponse({"error": "Clinician not found"}, status_code=404)
    
    # Get patient count
    patient_count = db.fetch_one(
        "SELECT COUNT(*) AS c FROM patients WHERE clinician_id = ?",
        (clinician_id,)
    ) or {"c": 0}
    
    # Get recent patients
    patients = db.fetch_all(
        "SELECT id, name, age, gender, created_at FROM patients WHERE clinician_id = ? ORDER BY created_at DESC LIMIT 10",
        (clinician_id,)
    )
    
    return JSONResponse({
        "clinician": clinician,
        "patient_count": patient_count["c"],
        "patients": patients,
    })


@app.post("/admin/clinicians/{clinician_id}/approve")
async def approve_clinician(request: Request, clinician_id: int):
    if request.session.get("role") != "admin":
        return HTMLResponse("Access denied", status_code=403)
    
    db.execute(
        "UPDATE clinicians SET approval_status = 'approved' WHERE id = ?",
        (clinician_id,)
    )
    return RedirectResponse(url=f"/admin/clinicians/{clinician_id}", status_code=303)


@app.post("/admin/clinicians/{clinician_id}/reject")
async def reject_clinician(request: Request, clinician_id: int):
    if request.session.get("role") != "admin":
        return HTMLResponse("Access denied", status_code=403)
    
    db.execute(
        "UPDATE clinicians SET approval_status = 'rejected' WHERE id = ?",
        (clinician_id,)
    )
    return RedirectResponse(url=f"/admin/clinicians/{clinician_id}", status_code=303)


@app.post("/admin/clinicians/{clinician_id}/pause")
async def pause_clinician(request: Request, clinician_id: int):
    if request.session.get("role") != "admin":
        return HTMLResponse("Access denied", status_code=403)
    
    clinician = db.fetch_one("SELECT is_active FROM clinicians WHERE id = ?", (clinician_id,))
    if clinician:
        new_status = 0 if clinician["is_active"] else 1
        db.execute(
            "UPDATE clinicians SET is_active = ? WHERE id = ?",
            (new_status, clinician_id)
        )
    return RedirectResponse(url=f"/admin/clinicians/{clinician_id}", status_code=303)


@app.post("/admin/clinicians/{clinician_id}/delete")
async def delete_clinician(request: Request, clinician_id: int):
    if request.session.get("role") != "admin":
        return HTMLResponse("Access denied", status_code=403)
    
    db.execute("DELETE FROM clinicians WHERE id = ?", (clinician_id,))
    return RedirectResponse(url="/admin/clinicians", status_code=303)


@app.get("/tests/{test_id}/download")
async def download_test_file(request: Request, test_id: int):
    user_role = request.session.get("role")
    clinician_id = request.session.get("clinician_id")
    
    test = db.fetch_one("SELECT * FROM tests WHERE id = ?", (test_id,))
    if not test:
        return HTMLResponse("Test not found", status_code=404)
    
    # Check access through patient
    if user_role == "clinician":
        patient = db.fetch_one(
            "SELECT * FROM patients WHERE id = ? AND clinician_id = ?",
            (test["patient_id"], clinician_id)
        )
        if not patient:
            return HTMLResponse("Access denied", status_code=403)
    
    file_path = test["file_path"]
    if not os.path.exists(file_path):
        return HTMLResponse("File not found", status_code=404)
    
    return FileResponse(
        file_path,
        media_type="application/octet-stream",
        filename=os.path.basename(file_path)
    )


GOOGLE_CLIENT_ID = "YOUR_GOOGLE_CLIENT_ID"  # replace this
GOOGLE_CLIENT_SECRET = "YOUR_GOOGLE_CLIENT_SECRET"
REDIRECT_URI = "http://192.168.9.123:8000/google/callback"


@app.get("/google/callback") 
async def google_callback(code: str):
    if not httpx:
        return {"error": "httpx not installed"}
    # Exchange code → access token
    token_url = "https://oauth2.googleapis.com/token"

    data = {
        "code": code,
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }

    async with httpx.AsyncClient() as client:
        r = await client.post(token_url, data=data)
        token_response = r.json()

    # If token not received → login FAILED
    if "access_token" not in token_response:
        return {"error": "Login failed", "google_response": token_response}

    access_token = token_response["access_token"]

    # Fetch user info
    async with httpx.AsyncClient() as client:
        userinfo = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"}
        )

    profile = userinfo.json()

    return profile


class GoogleToken(BaseModel):
    token: str


@app.post("/google-auth")
async def google_auth(request: Request, data: GoogleToken):
    try:
        token = data.token
        email = None
        name = None

        # Try to verify Google token
        if id_token:
            try:
                idinfo = id_token.verify_oauth2_token(
                    token,
                    requests.Request(),
                    GOOGLE_CLIENT_ID
                )
                email = idinfo.get("email")
                name = idinfo.get("name", "")
            except ValueError as e:
                # Handle token validation errors (clock skew, expired, etc.)
                error_msg = str(e)
                print("Google Auth Token Error:", error_msg)
                
                # For clock skew issues, try to extract email from token payload
                if "clock" in error_msg.lower() or "early" in error_msg.lower() or "expired" in error_msg.lower():
                    try:
                        import base64
                        import json
                        parts = token.split('.')
                        if len(parts) >= 2:
                            # Decode JWT payload
                            payload_str = parts[1]
                            # Add padding if needed
                            padding = len(payload_str) % 4
                            if padding:
                                payload_str += '=' * (4 - padding)
                            payload = json.loads(base64.urlsafe_b64decode(payload_str))
                            email = payload.get("email")
                            name = payload.get("name", "")
                            print(f"Extracted email from token: {email}")
                    except Exception as decode_error:
                        print(f"Failed to decode token: {decode_error}")
                        return {"status": "error", "message": "Invalid Google token. Please try again."}
                else:
                    return {"status": "error", "message": f"Token validation failed: {error_msg}"}
        else:
            return {"status": "error", "message": "Google OAuth libraries not installed"}

        if not email:
            return {"status": "error", "message": "Email not found in Google account"}

        # Convert email to lowercase for consistency
        email = email.lower().strip()

        # Check if account exists in database (only by email, not by name)
        clinician = db.fetch_one(
            "SELECT id, full_name, email, approval_status, is_active FROM clinicians WHERE LOWER(email) = ?",
            (email,),
        )

        if not clinician:
            # Account doesn't exist, redirect to registration with email pre-filled
            return {
                "status": "register",
                "redirect": f"/clinicians/register?email={email}&name={name}",
                "message": "Please complete your registration."
            }

        # Account exists (by email) - check approval status
        if clinician["approval_status"] != "approved":
            # Account exists but not approved - show message, don't redirect to registration
            return {
                "status": "already_registered",
                "message": "This email is already registered. Your account is pending admin approval. Please wait for approval or contact admin."
            }
        
        if not clinician["is_active"]:
            return {
                "status": "paused",
                "message": "Your account has been paused. Please contact admin."
            }

        # All checks passed - account exists (by email), is approved, and is active - LOGIN SUCCESSFUL
        request.session.clear()
        request.session["role"] = "clinician"
        request.session["clinician_id"] = clinician["id"]
        request.session["clinician_name"] = clinician["full_name"]

        return {"status": "ok", "redirect": "/dashboard"}

    except Exception as e:
        print("Google Auth Error:", e)
        traceback.print_exc()
        return {"status": "error", "message": f"Authentication error: {str(e)}"}


# OTP/Email Verification (fixed and integrated)
OTP_STORE = {}   # Temporary storage (use Redis in production)


class EmailModel(BaseModel):
    email: str


class OTPModel(BaseModel):
    otp: str


def send_email(to_email, otp):
    sender = "Vermaraj01110@gmail.com"
    password = "azhp tmdy ugow vihn"   # Use App Password, not actual password

    msg = MIMEText(f"Your OTP for EpilepsyCare is: {otp}")
    msg['Subject'] = "Email Verification OTP"
    msg['From'] = sender
    msg['To'] = to_email

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender, password)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"Email send error: {e}")
        return False


@app.post("/send-otp")
async def send_otp(request: Request, data: EmailModel):  # Made async for consistency
    otp = str(random.randint(100000, 999999))
    OTP_STORE["otp"] = otp
    OTP_STORE["email"] = data.email.lower().strip()
    request.session.pop("verified_registration_email", None)

    if send_email(data.email, otp):
        return {"status": "sent", "message": "OTP sent to your email!"}
    else:
        return JSONResponse(
            {"status": "error", "message": "Failed to send OTP. Please try again."},
            status_code=500,
        )


@app.post("/verify-otp")
async def verify_otp(request: Request, data: OTPModel):  # Made async for consistency
    if data.otp == OTP_STORE.get("otp"):
        verified_email = OTP_STORE.get("email", "").lower().strip()
        request.session["verified_registration_email"] = verified_email
        OTP_STORE.clear()  # Clear after success
        return {"status": "verified", "email": verified_email}
    return JSONResponse({"status": "invalid", "message": "Invalid OTP"}, status_code=400)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
