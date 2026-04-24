# Epilepsy Care - Mobile App (Expo)

Fresh Expo app setup with all screens and features.

## 🚀 Quick Start

### Step 1: Update Backend IP
Edit `src/config/api.js`:
```javascript
export const API_BASE_URL = 'http://192.168.9.123:8000'; // ← Change this to your IP
```

### Step 2: Start Backend
```bash
cd S:\EGO
python backend/main.py
```

### Step 3: Start Expo App
```bash
cd mobile-app
npm start
```

### Step 4: Run on Device
- Scan QR code with Expo Go app (Android/iOS)
- Or press `a` for Android emulator
- Or press `i` for iOS simulator

## 📱 Features

✅ Login (Clinician & Admin)
✅ Dashboard
✅ Patient List
✅ Patient Details
✅ Add Patient (with photo capture)
✅ Admin Dashboard
✅ Admin Patients
✅ Admin Clinicians

## 📂 Project Structure

```
mobile-app/
├── App.js                 # Main app with navigation
├── src/
│   ├── config/
│   │   └── api.js        # API configuration
│   ├── services/
│   │   └── api.js        # API service functions
│   └── screens/
│       ├── LoginScreen.js
│       ├── AdminLoginScreen.js
│       ├── DashboardScreen.js
│       ├── PatientsScreen.js
│       ├── PatientDetailScreen.js
│       ├── AddPatientScreen.js
│       ├── AdminDashboardScreen.js
│       ├── AdminPatientsScreen.js
│       └── AdminCliniciansScreen.js
└── package.json
```

## ⚙️ Dependencies

- `expo` - Expo framework
- `@react-navigation/native` - Navigation
- `axios` - HTTP client
- `@react-native-async-storage/async-storage` - Local storage
- `expo-image-picker` - Camera/Gallery access

## 🔧 Troubleshooting

- **Network Error**: Check backend is running and IP address is correct
- **Camera not working**: Grant camera permission in phone settings
- **Build fails**: Run `npm install` again

## 📝 Notes

- Make sure phone and laptop are on same WiFi
- Backend must be running before using app
- First time build may take 5-10 minutes

