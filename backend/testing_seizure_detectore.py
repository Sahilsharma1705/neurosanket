import numpy as np
import pandas as pd
from tensorflow.keras.models import load_model

# ===== CONFIG =====
MODEL_PATH = "S:\SIH\detector_model\seizure_model.h5"  # already trained model
WINDOW_SIZE = 256
STEP = 256
MIN_EVENT_DURATION = 5
GAP_TOLERANCE = 2

# ===== Merge predicted windows =====
def merge_predicted_windows(predicted_windows, window_size_sec=1,
                            min_event_duration_sec=5, gap_tolerance_sec=2):
    if not predicted_windows:
        return []
    predicted_windows.sort(key=lambda x: x[0])
    merged = []
    current_start, current_end = predicted_windows[0]
    for start, end in predicted_windows[1:]:
        if start - current_end <= gap_tolerance_sec:
            current_end = max(current_end, end)
        else:
            if current_end - current_start >= min_event_duration_sec:
                merged.append((current_start, current_end))
            current_start, current_end = start, end
    if current_end - current_start >= min_event_duration_sec:
        merged.append((current_start, current_end))
    return merged

# ===== Load single .ftr file =====
def load_eeg_file(ftr_path):
    df = pd.read_feather(ftr_path)
    # drop non-channel columns if present
    channel_cols = [c for c in df.columns if c not in ["series_id", "p_id", "time_sec", "y"]]
    return df[channel_cols].values.astype("float32")

# ===== Create windows =====
def create_windows(data, window_size=256, step=256):
    X_windows = []
    for i in range(0, len(data)-window_size, step):
        X_windows.append(data[i:i+window_size])
    return np.array(X_windows)

# ===== Predict seizures =====
def predict_seizures(model, data):
    X = create_windows(data, window_size=WINDOW_SIZE, step=STEP)
    if X.shape[0] == 0:
        return []
    Y_pred = model.predict(X, verbose=0)
    Y_pred_labels = np.argmax(Y_pred, axis=1)
    predicted_windows = [(i, i+1) for i, p in enumerate(Y_pred_labels) if p == 1]
    merged_events = merge_predicted_windows(predicted_windows,
                                            window_size_sec=1,
                                            min_event_duration_sec=MIN_EVENT_DURATION,
                                            gap_tolerance_sec=GAP_TOLERANCE)
    return merged_events

# ===== MAIN =====
if __name__ == "__main__":
    model = load_model(MODEL_PATH)
    ftr_file = "S:\SIH\Datasets\CHB MIT kaggle seizure_256Hz_dataset\chb01_04.ftr"  # set your file
    data = load_eeg_file(ftr_file)
    events = predict_seizures(model, data)
    
    print(f"\nFile: {ftr_file}")
    if events:
        print("Predicted Seizure Events:")
        for start, end in events:
            print(f"Start: {start:.2f}s, End: {end:.2f}s")
    else:
        print("No seizures predicted.")
