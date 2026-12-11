\# VAHAN Vehicle Registration Analytics Dashboard



An interactive dashboard for exploring vehicle registration trends in India using VAHAN data. Built with Python, Flask, Pandas, NumPy, JavaScript and Chart.js.



\## Overview



The VAHAN Dashboard organizes vehicle registration analytics into five sections:



\- \*\*Overview\*\* – Market pulse, registration trends and vehicle category mix.

\- \*\*Company\*\* – Company-level registration performance and comparisons.

\- \*\*Categories\*\* – Registration trends across vehicle categories.

\- \*\*EV\*\* – Electric vehicle registrations and category-wise EV share.

\- \*\*Fuel\*\* – Fuel distribution and manufacturer-level analysis.



\## Technology Stack



\*\*Backend\*\*

\- Python

\- Flask

\- Pandas

\- NumPy



\*\*Frontend\*\*

\- HTML

\- CSS

\- JavaScript

\- Chart.js 4.4.4



\## Project Structure



```text

VAHAN-Dashboard/

│

├── webapp/

│   ├── app.py

│   ├── perf.py

│   ├── templates/

│   └── static/

│       └── vendor/

│           └── chart.umd.min.js

│

├── src/

│   └── category\_ev\_manufacturer\_performance.py

│

├── data/                 # Local data files (not included)

├── raw/                  # Source exports (not included)

│

├── .gitignore

├── requirements-dashboard.txt

└── README.md

```



\## Getting Started



\### 1. Clone the repository



```bash

git clone https://github.com/dhrriti-29/VAHAN-Dashboard.git

cd VAHAN-Dashboard

```



\### 2. Create a virtual environment



```bash

python -m venv .venv

```



Activate it:



\*\*Windows\*\*

```powershell

.venv\\Scripts\\Activate.ps1

```



\### 3. Install dependencies



```bash

pip install -r requirements-dashboard.txt

```



\### 4. Add the required data files



The dashboard uses prepared VAHAN CSV files for its charts and analysis. These are intentionally not included in this repository.



The application expects the relevant CSV files at the project root and inside the `data/` directory, including dated registration snapshots under:



```text

data/vehicle\_group\_snapshots/

```



The optional EV manufacturer analysis also requires prepared source files under:



```text

raw/maker\_fuel\_vehicle\_classes/clean\_output/

```



You must supply the corresponding prepared data before expecting all dashboard sections and analytics to display results.



\### 5. Run the application



```bash

python webapp/app.py

```



Open the dashboard at:



http://127.0.0.1:5001



\## Data and Privacy



This repository contains application code and frontend assets. Raw VAHAN exports, generated datasets, local databases, configuration files and sensitive credentials are excluded.



\## Third-Party Software



The frontend uses Chart.js version 4.4.4, distributed under the MIT License.



\## Project Purpose



This project demonstrates the use of data processing, analytics and interactive visualization to explore vehicle registration patterns, manufacturer performance, vehicle categories, fuel distribution and electric vehicle adoption in India.



\---



\*\*Developed by Dhrriti Salian\*\*  

GitHub: \[dhrriti-29](https://github.com/dhrriti-29)

