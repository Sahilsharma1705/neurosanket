import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  Alert,
  ActivityIndicator,
} from 'react-native';
import { apiService } from '../services/api';
import AsyncStorage from '@react-native-async-storage/async-storage';

export default function LoginScreen({ navigation, onLogin }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLogin = async () => {
    if (!email || !password) {
      Alert.alert('Error', 'Please enter email and password');
      return;
    }

    setLoading(true);
    try {
      const response = await apiService.login(email, password);
      console.log('Full login response:', response);  // DEBUG: Log to see what's returned
      
      // Check for success (handles both JSON and potential non-JSON cases)
      if (response && (response.status === 'success' || response.ok === true)) {
        // Store user data
        await AsyncStorage.setItem('clinicianId', String(response.clinicianId || response.clinician_id || ''));
        await AsyncStorage.setItem('userName', response.name || response.userName || email);
        await AsyncStorage.setItem('userRole', response.role || 'clinician');  // Store role for later screens
        
        // Call callback if provided
        if (onLogin) {
          onLogin(response.role || 'clinician');
        }
        
        // Navigate based on role (adjust screen names to match your navigator)
        if (response.role === 'admin') {
          navigation.replace('AdminDashboard');  // Use replace to clear stack
        } else {
          navigation.replace('Dashboard');
        }
        
        Alert.alert('Success', `Welcome, ${response.name || email}!`);  // Optional success feedback
      } else {
        const errorMsg = response?.error || response?.message || 'Invalid credentials or server error';
        console.error('Login failed:', errorMsg);  // DEBUG
        Alert.alert('Login Failed', errorMsg);
      }
    } catch (error) {
      console.error('Login error:', error);
      // Handle common RN fetch errors
      const errorMsg = error.message?.includes('Network request failed') 
        ? 'Network error. Check connection and server IP.' 
        : 'Login failed. Please try again.';
      Alert.alert('Error', errorMsg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Epilepsy Care Portal</Text>
      <Text style={styles.subtitle}>Clinician Login</Text>

      <TextInput
        style={styles.input}
        placeholder="Email"
        value={email}
        onChangeText={setEmail}
        keyboardType="email-address"
        autoCapitalize="none"
      />

      <TextInput
        style={styles.input}
        placeholder="Password"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
      />

      <TouchableOpacity
        style={styles.button}
        onPress={handleLogin}
        disabled={loading}
      >
        {loading ? (
          <ActivityIndicator color="#fff" />
        ) : (
          <Text style={styles.buttonText}>Login</Text>
        )}
      </TouchableOpacity>

      <TouchableOpacity
        style={styles.adminButton}
        onPress={() => navigation.navigate('AdminLogin')}
      >
        <Text style={styles.adminButtonText}>Admin Login</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: 'center',
    padding: 20,
    backgroundColor: '#f4f6f9',
  },
  title: {
    fontSize: 28,
    fontWeight: 'bold',
    textAlign: 'center',
    marginBottom: 10,
    color: '#0f172a',
  },
  subtitle: {
    fontSize: 16,
    textAlign: 'center',
    marginBottom: 30,
    color: '#6b7280',
  },
  input: {
    backgroundColor: '#fff',
    padding: 15,
    borderRadius: 8,
    marginBottom: 15,
    borderWidth: 1,
    borderColor: '#d1d5db',
    fontSize: 16,
  },
  button: {
    backgroundColor: '#2563eb',
    padding: 15,
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 10,
  },
  buttonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  adminButton: {
    marginTop: 15,
    padding: 10,
    alignItems: 'center',
  },
  adminButtonText: {
    color: '#2563eb',
    fontSize: 14,
  },
});