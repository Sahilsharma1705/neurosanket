import axios from 'axios';
import { API_BASE_URL, API_ENDPOINTS } from '../config/api';

// Create axios instance with default config
const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// API Service Functions
export const apiService = {
  // Login
  async login(email, password) {
    try {
      const formData = new FormData();
      formData.append('username', email);
      formData.append('password', password);
      
      const response = await api.post(API_ENDPOINTS.LOGIN, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      
      return response.data;
    } catch (error) {
      console.error('Login error:', error);
      throw error;
    }
  },

  // Admin Login
  async adminLogin(username, password) {
    try {
      const formData = new FormData();
      formData.append('username', username);
      formData.append('password', password);
      
      const response = await api.post(API_ENDPOINTS.ADMIN_LOGIN, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      
      return response.data;
    } catch (error) {
      console.error('Admin login error:', error);
      throw error;
    }
  },

  // Get Patients
  async getPatients() {
    try {
      const response = await api.get(`${API_ENDPOINTS.PATIENTS}?json=1`);
      return response.data;
    } catch (error) {
      console.error('Get patients error:', error);
      throw error;
    }
  },

  // Get Patient Detail
  async getPatient(id) {
    try {
      const response = await api.get(`${API_ENDPOINTS.PATIENT_DETAIL(id)}?json=1`);
      return response.data;
    } catch (error) {
      console.error('Get patient error:', error);
      throw error;
    }
  },

  // Add Patient
  async addPatient(patientData) {
    try {
      const formData = new FormData();
      Object.keys(patientData).forEach(key => {
        if (patientData[key] !== null && patientData[key] !== undefined) {
          formData.append(key, patientData[key]);
        }
      });

      const response = await api.post(API_ENDPOINTS.ADD_PATIENT, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      
      return response.data;
    } catch (error) {
      console.error('Add patient error:', error);
      throw error;
    }
  },

  // Get Dashboard Data
  async getDashboard() {
    try {
      const response = await api.get(`${API_ENDPOINTS.DASHBOARD}?json=1`);
      return response.data;
    } catch (error) {
      console.error('Get dashboard error:', error);
      throw error;
    }
  },

  // Get Admin Dashboard
  async getAdminDashboard() {
    try {
      const response = await api.get(`${API_ENDPOINTS.ADMIN_DASHBOARD}?json=1`);
      return response.data;
    } catch (error) {
      console.error('Get admin dashboard error:', error);
      throw error;
    }
  },
};

export default api;

