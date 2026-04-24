import React, { useState, useEffect } from 'react';
import { NavigationContainer } from '@react-navigation/native';
import { createStackNavigator } from '@react-navigation/stack';
import { View, ActivityIndicator, StyleSheet } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { LogBox } from 'react-native';

// Screens
import LoginScreen from './src/screens/LoginScreen';
import DashboardScreen from './src/screens/DashboardScreen';
import PatientsScreen from './src/screens/PatientsScreen';
import PatientDetailScreen from './src/screens/PatientDetailScreen';
import AddPatientScreen from './src/screens/AddPatientScreen';
import AdminLoginScreen from './src/screens/AdminLoginScreen';
import AdminDashboardScreen from './src/screens/AdminDashboardScreen';
import AdminPatientsScreen from './src/screens/AdminPatientsScreen';
import AdminCliniciansScreen from './src/screens/AdminCliniciansScreen';

const Stack = createStackNavigator();

LogBox.ignoreLogs(['Failed to download remote update']);

export default function App() {
  const [isLoading, setIsLoading] = useState(true);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [userRole, setUserRole] = useState(null);

  useEffect(() => {
    checkLoginStatus();
  }, []);

  const checkLoginStatus = async () => {
    try {
      const role = await AsyncStorage.getItem('userRole');
      const loggedIn = await AsyncStorage.getItem('isLoggedIn');
      
      if (loggedIn === 'true' && role) {
        setUserRole(role);
        setIsLoggedIn(true);
      }
    } catch (error) {
      console.error('Error checking login status:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleLogin = async (role) => {
    try {
      await AsyncStorage.setItem('isLoggedIn', 'true');
      await AsyncStorage.setItem('userRole', role);
      setUserRole(role);
      setIsLoggedIn(true);
    } catch (error) {
      console.error('Error saving login status:', error);
    }
  };

  const handleLogout = async () => {
    try {
      await AsyncStorage.multiRemove(['isLoggedIn', 'userRole', 'clinicianId', 'adminId']);
      setIsLoggedIn(false);
      setUserRole(null);
    } catch (error) {
      console.error('Error logging out:', error);
    }
  };

  if (isLoading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#2563eb" />
      </View>
    );
  }

  return (
    <NavigationContainer>
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        {!isLoggedIn ? (
          <>
            <Stack.Screen name="Login">
              {(props) => <LoginScreen {...props} onLogin={handleLogin} />}
            </Stack.Screen>
            <Stack.Screen name="AdminLogin">
              {(props) => <AdminLoginScreen {...props} onLogin={handleLogin} />}
            </Stack.Screen>
          </>
        ) : userRole === 'admin' ? (
          <>
            <Stack.Screen name="AdminDashboard">
              {(props) => <AdminDashboardScreen {...props} onLogout={handleLogout} />}
            </Stack.Screen>
            <Stack.Screen name="AdminPatients">
              {(props) => <AdminPatientsScreen {...props} />}
            </Stack.Screen>
            <Stack.Screen name="AdminClinicians">
              {(props) => <AdminCliniciansScreen {...props} />}
            </Stack.Screen>
            <Stack.Screen name="PatientDetail">
              {(props) => <PatientDetailScreen {...props} />}
            </Stack.Screen>
          </>
        ) : (
          <>
            <Stack.Screen name="Dashboard">
              {(props) => <DashboardScreen {...props} onLogout={handleLogout} />}
            </Stack.Screen>
            <Stack.Screen name="Patients">
              {(props) => <PatientsScreen {...props} />}
            </Stack.Screen>
            <Stack.Screen name="PatientDetail">
              {(props) => <PatientDetailScreen {...props} />}
            </Stack.Screen>
            <Stack.Screen name="AddPatient">
              {(props) => <AddPatientScreen {...props} />}
            </Stack.Screen>
          </>
        )}
      </Stack.Navigator>
    </NavigationContainer>
  );
}

const styles = StyleSheet.create({
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#fff',
  },
});
