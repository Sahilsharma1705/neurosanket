import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  StyleSheet,
  ActivityIndicator,
} from 'react-native';
import { apiService } from '../services/api';

export default function AdminCliniciansScreen({ navigation }) {
  const [clinicians, setClinicians] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadClinicians();
  }, []);

  const loadClinicians = async () => {
    try {
      // This endpoint needs to be implemented in backend
      const response = await apiService.getAdminDashboard();
      if (response && response.clinicians) {
        setClinicians(response.clinicians);
      }
    } catch (error) {
      console.error('Load clinicians error:', error);
    } finally {
      setLoading(false);
    }
  };

  const renderClinician = ({ item }) => (
    <TouchableOpacity style={styles.clinicianCard}>
      <Text style={styles.clinicianName}>{item.name || 'Unknown'}</Text>
      <Text style={styles.clinicianEmail}>{item.email || 'N/A'}</Text>
      <Text style={styles.clinicianStatus}>
        Status: {item.approved ? 'Approved' : 'Pending'}
      </Text>
    </TouchableOpacity>
  );

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#2563eb" />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title}>Clinicians</Text>
        <TouchableOpacity onPress={() => navigation.goBack()}>
          <Text style={styles.backText}>Back</Text>
        </TouchableOpacity>
      </View>

      <FlatList
        data={clinicians}
        renderItem={renderClinician}
        keyExtractor={(item) => item.id?.toString() || Math.random().toString()}
        contentContainerStyle={styles.list}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f4f6f9',
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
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
  list: {
    padding: 15,
  },
  clinicianCard: {
    backgroundColor: '#fff',
    padding: 15,
    borderRadius: 12,
    marginBottom: 10,
  },
  clinicianName: {
    fontSize: 18,
    fontWeight: '600',
    color: '#0f172a',
    marginBottom: 5,
  },
  clinicianEmail: {
    fontSize: 14,
    color: '#6b7280',
    marginBottom: 5,
  },
  clinicianStatus: {
    fontSize: 14,
    color: '#2563eb',
  },
});

