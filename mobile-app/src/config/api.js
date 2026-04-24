// API Configuration
// Change this to your backend IP address
export const API_BASE_URL = 'http://192.168.9.123:8000';

export const API_ENDPOINTS = {
  LOGIN: '/login',
  ADMIN_LOGIN: '/admin/login',
  REGISTER: '/register_clinician',
  DASHBOARD: '/dashboard',
  ADMIN_DASHBOARD: '/admin/dashboard',
  PATIENTS: '/patients',
  ADMIN_PATIENTS: '/admin/patients',
  ADD_PATIENT: '/add_patient',
  PATIENT_DETAIL: (id) => `/patients/${id}`,
  EDIT_PATIENT: (id) => `/patients/${id}/edit`,
  DELETE_PATIENT: (id) => `/patients/${id}/delete`,
  ADMIN_CLINICIANS: '/admin/clinicians',
  CLINICIAN_PROFILE: (id) => `/admin/clinicians/${id}`,
  PATIENT_PHOTO: (id) => `/patients/${id}/photo`,
  PATIENT_AADHAAR: (id) => `/patients/${id}/aadhaar`,
};
