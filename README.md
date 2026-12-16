# VAHAN Vehicle Registration Analytics Dashboard

An interactive dashboard for exploring vehicle registration trends in India using data from the VAHAN reporting system. The application brings together company performance, vehicle-category trends, fuel distribution and electric-vehicle (EV) indicators.

Built with **Python, Flask, Pandas, NumPy, JavaScript and Chart.js**.

## Dashboard sections

- **Overview** – Market pulse, registration trends and vehicle-category mix.
- **Company** – Company-level registration performance and comparisons.
- **Categories** – Registration trends across vehicle categories.
- **EV** – EV registrations and category-wise EV share.
- **Fuel** – Fuel distribution and manufacturer-level analysis.

## Technology stack

**Backend and data processing**
- Python
- Flask
- Pandas
- NumPy

**Frontend and visualization**
- HTML
- CSS
- JavaScript
- Chart.js 4.4.4

## Project structure

```text
VAHAN-Dashboard/
├── webapp/
│   ├── app.py
│   ├── perf.py
│   ├── templates/
│   └── static/
│       └── vendor/
│           └── chart.umd.min.js
├── src/
│   └── category_ev_manufacturer_performance.py
├── data/                         # Local prepared data (not included)
├── raw/                          # Source exports (not included)
├── .gitignore
├── requirements-dashboard.txt
└── README.md
```

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/dhrriti-29/VAHAN-Dashboard.git
cd VAHAN-Dashboard
```

### 2. Create and activate a virtual environment

```bash
python -m venv .venv
```

On Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements-dashboard.txt
```

### 4. Add the required data files

The repository contains the application code and frontend assets; the VAHAN source exports and prepared datasets are kept outside version control.

Add the prepared CSV files expected by the dashboard to the project root and the relevant locations under `data/`. Dated vehicle-group snapshots are stored under:

```text
data/vehicle_group_snapshots/
```

The optional EV manufacturer analysis also uses prepared source files under:

```text
raw/maker_fuel_vehicle_classes/clean_output/
```

The dashboard's sections and charts depend on the corresponding data being available locally. Without those files, some views may not display complete results.

### 5. Run the dashboard

From the repository root, run:

```bash
python webapp/app.py
```

Open the local address printed by Flask in your terminal.

## Data and privacy

Raw VAHAN exports, generated datasets, local databases, configuration files and credentials are not included in this repository. Use your own authorized data exports and keep sensitive information out of commits.

## Third-party software

The frontend uses Chart.js 4.4.4, distributed under the MIT License.

## Project purpose

This project demonstrates data processing, analytics and interactive visualization for exploring vehicle registration patterns in India, including manufacturer performance, vehicle categories, fuel distribution and EV adoption.

---

**Developed by Dhrriti Salian**

[GitHub profile](https://github.com/dhrriti-29)
