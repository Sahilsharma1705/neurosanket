import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  Alert,
  ActivityIndicator,
} from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import { apiService } from '../services/api';

export default function AddPatientScreen({ navigation }) {
  const [formData, setFormData] = useState({
    name: '',
    age: '',
    gender: 'Male',
    address: '',
    contact: '',
    epilepsy_status: 'Yes',
    blood_pressure: '',
    sugar_level: '',
  });
  const [patientPhoto, setPatientPhoto] = useState(null);
  const [aadhaarFile, setAadhaarFile] = useState(null);
  const [loading, setLoading] = useState(false);

  const pickImage = async () => {
    const { status } = await ImagePicker.requestCameraPermissionsAsync();
    if (status !== 'granted') {
      Alert.alert('Permission needed', 'Camera permission is required');
      return;
    }

    const result = await ImagePicker.launchCameraAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      allowsEditing: true,
      aspect: [4, 3],
      quality: 0.8,
    });

    if (!result.canceled) {
      setPatientPhoto(result.assets[0]);
    }
  };

  const pickImageFromGallery = async () => {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      allowsEditing: true,
      aspect: [4, 3],
      quality: 0.8,
    });

    if (!result.canceled) {
      setPatientPhoto(result.assets[0]);
    }
  };

  const handleSubmit = async () => {
    if (!formData.name || !formData.age) {
      Alert.alert('Error', 'Please fill required fields');
      return;
    }

    setLoading(true);
    try {
      const submitData = new FormData();
      submitData.append('name', formData.name);
      submitData.append('age', formData.age);
      submitData.append('gender', formData.gender);
      submitData.append('address', formData.address);
      submitData.append('contact', formData.contact);
      submitData.append('epilepsy_status', formData.epilepsy_status);
      submitData.append('blood_pressure', formData.blood_pressure);
      submitData.append('sugar_level', formData.sugar_level);

      if (patientPhoto) {
        submitData.append('patient_photo', {
          uri: patientPhoto.uri,
          type: 'image/jpeg',
          name: 'patient_photo.jpg',
        });
      }

      if (aadhaarFile) {
        submitData.append('aadhaar_file', {
          uri: aadhaarFile.uri,
          type: 'image/jpeg',
          name: 'aadhaar.jpg',
        });
      }

      await apiService.addPatient(submitData);
      Alert.alert('Success', 'Patient added successfully', [
        { text: 'OK', onPress: () => navigation.goBack() },
      ]);
    } catch (error) {
      console.error('Add patient error:', error);
      Alert.alert('Error', 'Failed to add patient');
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title}>Add New Patient</Text>
        <TouchableOpacity onPress={() => navigation.goBack()}>
          <Text style={styles.backText}>Back</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.form}>
        <TextInput
          style={styles.input}
          placeholder="Name *"
          value={formData.name}
          onChangeText={(text) => setFormData({ ...formData, name: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Age *"
          value={formData.age}
          onChangeText={(text) => setFormData({ ...formData, age: text })}
          keyboardType="numeric"
        />
        <TextInput
          style={styles.input}
          placeholder="Gender"
          value={formData.gender}
          onChangeText={(text) => setFormData({ ...formData, gender: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Address"
          value={formData.address}
          onChangeText={(text) => setFormData({ ...formData, address: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Contact"
          value={formData.contact}
          onChangeText={(text) => setFormData({ ...formData, contact: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Epilepsy Status"
          value={formData.epilepsy_status}
          onChangeText={(text) => setFormData({ ...formData, epilepsy_status: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Blood Pressure"
          value={formData.blood_pressure}
          onChangeText={(text) => setFormData({ ...formData, blood_pressure: text })}
        />
        <TextInput
          style={styles.input}
          placeholder="Sugar Level"
          value={formData.sugar_level}
          onChangeText={(text) => setFormData({ ...formData, sugar_level: text })}
        />

        <View style={styles.photoSection}>
          <Text style={styles.sectionTitle}>Patient Photo</Text>
          <TouchableOpacity style={styles.photoButton} onPress={pickImage}>
            <Text style={styles.photoButtonText}>📸 Take Photo</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.photoButton} onPress={pickImageFromGallery}>
            <Text style={styles.photoButtonText}>🖼️ Choose from Gallery</Text>
          </TouchableOpacity>
          {patientPhoto && <Text style={styles.photoStatus}>Photo selected</Text>}
        </View>

        <TouchableOpacity
          style={styles.submitButton}
          onPress={handleSubmit}
          disabled={loading}
        >
          {loading ? (
            <ActivityIndicator color="#fff" />
          ) : (
            <Text style={styles.submitButtonText}>Add Patient</Text>
          )}
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f4f6f9',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 20,
    backgroundColor: '#0f172a',
  },
  title: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
  },
  backText: {
    color: '#fff',
    fontSize: 16,
  },
  form: {
    padding: 20,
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
  photoSection: {
    marginVertical: 20,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    marginBottom: 10,
    color: '#0f172a',
  },
  photoButton: {
    backgroundColor: '#2563eb',
    padding: 15,
    borderRadius: 8,
    alignItems: 'center',
    marginBottom: 10,
  },
  photoButtonText: {
    color: '#fff',
    fontSize: 16,
    fontWeight: '600',
  },
  photoStatus: {
    marginTop: 10,
    color: '#059669',
    fontSize: 14,
  },
  submitButton: {
    backgroundColor: '#2563eb',
    padding: 15,
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 20,
  },
  submitButtonText: {
    color: '#fff',
    fontSize: 18,
    fontWeight: '600',
  },
});

