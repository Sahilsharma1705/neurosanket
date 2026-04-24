import os


# Base path for the project
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# SQLite configuration (single file database in project root)
SQLITE_DB_PATH = os.path.join(BASE_DIR, "epilepsy.db")

# Folder where uploaded patient test files are stored
PATIENT_DATA_DIR = os.path.join(BASE_DIR, "patient_data")

# Folder where pre-loaded EEG/data files are stored for analysis selection
EEG_DATA_DIR = os.path.join(BASE_DIR, "EEG_DATA")


