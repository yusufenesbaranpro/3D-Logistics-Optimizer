# 📦 3D Logistics Optimizer

<div align="center">
  <a href="https://3d-logistics-optimizer.streamlit.app/">
    <img src="https://static.streamlit.io/badges/streamlit_badge_black_white.svg" width="300" alt="Streamlit App">
  </a>
  <br>
  <a href="https://3d-logistics-optimizer.streamlit.app/">
    <h2 style="border-bottom: none;">3D Logistics Optimizer</h2>
    <h3>🚀 3D Logistics Optimizer</h3>
  </a>
  <p><i>Konya Technical University - Information Technology Applications Project</i></p>
</div>

A professional 3D Bin Packing optimization application built with Python and Streamlit.
Uses a heuristic **First Fit Decreasing** algorithm with 6-axis rotation support to pack items into containers efficiently.

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.52+-red?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-5.0+-purple?logo=plotly&logoColor=white)
![Tests](https://github.com/yusufenesbaranpro/3D-Logistics-Optimizer/actions/workflows/tests.yml/badge.svg)

![alt text](image.png)



## ✨ Features

- **3D Visualization**: Interactive Plotly view with height pointing up, one colour and legend entry per item name, and hover details (size, position, weight).
- **Algorithm**: First Fit Decreasing over extreme-point candidate positions, with 6-way rotation, a base-support rule (no floating boxes: at least 75% of a raised item's base must rest on boxes below) and optional container load limits.
- **File Import**: Bulk import items & containers from **CSV, Excel (.xlsx, .xls), XML, JSON** files, including Turkish Excel exports (Windows-1254 encoding, `;` separator, decimal commas).
- **Smart Column Detection**: Recognizes English and Turkish column names (e.g. `genişlik`, `yükseklik`, `adet`, `ağırlık`).
- **Validation**: Rejects non-physical rows (zero/negative sizes, quantities outside 1–500) with a clear message; at most 1000 items per run.
- **Results**: Volume utilization and load per container, the reason each unplaced item did not fit, and a downloadable packing plan (CSV with every item's container, position and orientation).
- **Modern UI**: Midnight Blue dark theme (forced via `.streamlit/config.toml`), results that persist while you edit inputs, Append or Replace import modes.

## 🚀 Installation

1. Create a virtual environment (recommended):
   ```bash
   python -m venv venv
   # Windows
   .\venv\Scripts\activate
   # macOS/Linux
   source venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## ▶️ Running the App

```bash
streamlit run app.py
```

## 🧪 Running the Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite in `tests/` covers the packer (no overlaps, items stay inside their
container, base support, randomized property checks), file import (CSV, Excel,
XML, JSON, Turkish headers and encodings) and the Streamlit app end to end via
`streamlit.testing`. Performance measurements are marked `slow` and skipped by
default; run them with `pytest -m slow -s`.

## 📁 File Import Format

Dimensions are in cm and weights in kg. `qty` and `weight` are optional for items, `max_weight` (0 = no limit) is optional for containers.

### Items (CSV example)
```csv
name,w,h,d,qty,weight
Laptop Box,40,30,10,4,2.5
Monitor Box,60,45,20,2,6
```

### Containers (CSV example)
```csv
w,h,d,max_weight
120,80,80,500
100,60,50,0
```

> 💡 See the `examples/` folder for sample files (CSV and XML, plus a Turkish household-goods list with weights: `sample_furniture_tr.csv`).

## 📂 Project Structure

| File | Description |
|------|-------------|
| `app.py` | Streamlit user interface |
| `io_utils.py` | File parsing, column detection and validation (no Streamlit) |
| `services.py` | Packing workflow, per-container statistics and the exported packing plan |
| `packer.py` | Core packing algorithm (Item, Bin, Packer classes) |
| `visualizer.py` | Plotly 3D visualization with color-coded items |
| `assets/style.css` | Custom Midnight Blue theme CSS |
| `.streamlit/config.toml` | Streamlit theme settings (dark base) |
| `tests/` | pytest suite (run with `pytest`) |
| `requirements.txt` / `requirements-dev.txt` | Runtime / test dependencies |
| `examples/` | Sample import files (CSV, XML) |

## 📝 License

MIT License — see [LICENSE](LICENSE).
