import numpy as np
import scipy.signal as signal
from typing import Tuple, Dict

def apply_clinical_bandpass(data: np.ndarray, sfreq: float, lowcut: float = 0.5, highcut: float = 45.0, order: int = 4) -> np.ndarray:
    """
    Applies a zero-phase Butterworth bandpass filter.
    Clinical rationale: 
    - 0.5Hz removes slow drifts (sweat, skin potentials, movement).
    - 45Hz removes high-frequency muscle noise (EMG) while keeping diagnostic beta/low-gamma.
    - Zero-phase (filtfilt) is crucial to preserve the exact shape/morphology of epileptic spikes.
    """
    nyq = 0.5 * sfreq
    low = lowcut / nyq
    high = highcut / nyq
    b, a = signal.butter(order, [low, high], btype='band')
    return signal.filtfilt(b, a, data, axis=-1)

def apply_notch_filter(data: np.ndarray, sfreq: float, freq: float = 50.0, Q: float = 30.0) -> np.ndarray:
    """
    Applies a notch filter to remove powerline noise (50Hz or 60Hz depending on region).
    """
    b, a = signal.iirnotch(freq, Q, sfreq)
    return signal.filtfilt(b, a, data, axis=-1)

def apply_zscore_clipping(data: np.ndarray, threshold: float = 3.5) -> np.ndarray:
    """
    Clips extreme amplitude spikes (often due to electrode popping or gross physical movement).
    Uses a standard normal distribution limit to contain outliers before feeding to Autoencoder.
    """
    mean = np.mean(data, axis=-1, keepdims=True)
    std = np.std(data, axis=-1, keepdims=True)
    # Avoid division by zero
    std[std == 0] = 1e-6
    z_scores = (data - mean) / std
    
    # Clip data where z-score exceeds threshold
    clipped_data = np.where(np.abs(z_scores) > threshold, 
                            np.sign(z_scores) * threshold * std + mean, 
                            data)
    return clipped_data

def preprocess_eeg_window(eeg_window: np.ndarray, sfreq: float, powerline_freq: float = 50.0) -> np.ndarray:
    """
    Full clinical-grade preprocessing pipeline for a single window of EEG data.
    Input expected shape: (channels, samples)
    """
    # 1. Notch filter (Powerline removal)
    clean_eeg = apply_notch_filter(eeg_window, sfreq, freq=powerline_freq)
    
    # 2. Bandpass filter (0.5 - 45 Hz)
    clean_eeg = apply_clinical_bandpass(clean_eeg, sfreq)
    
    # 3. Z-score clipping for extreme artifact rejection
    clean_eeg = apply_zscore_clipping(clean_eeg, threshold=3.5)
    
    return clean_eeg

def extract_band_powers(data: np.ndarray, sfreq: float) -> Dict[str, np.ndarray]:
    """
    Extracts absolute band powers using Welch's PSD method.
    Returns power for Delta, Theta, Alpha, Beta, Gamma across all channels.
    """
    bands = {
        'delta': (0.5, 4),
        'theta': (4, 8),
        'alpha': (8, 12),
        'beta':  (12, 30),
        'gamma': (30, 45)
    }
    
    freqs, psd = signal.welch(data, sfreq, nperseg=int(sfreq * 2)) # 2-second windows for Welch
    
    band_powers = {}
    for band, (fmin, fmax) in bands.items():
        # Find intersecting frequencies
        idx_band = np.logical_and(freqs >= fmin, freqs <= fmax)
        # Integrate PSD over the band
        bp = np.trapz(psd[:, idx_band], freqs[idx_band], axis=-1)
        band_powers[band] = bp
        
    return band_powers

def calculate_faa(alpha_power_left: float, alpha_power_right: float) -> float:
    """
    Calculates Frontal Alpha Asymmetry (FAA).
    Formula: FAA = ln(Right_Alpha) - ln(Left_Alpha).
    Used as an indicator of depression (approach/withdrawal asymmetry).
    """
    eps = 1e-8 # Prevent log(0)
    return np.log(alpha_power_right + eps) - np.log(alpha_power_left + eps)
