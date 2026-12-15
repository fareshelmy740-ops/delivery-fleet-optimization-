Delivery Fleet Optimization System

A Python-based optimization application designed to minimize delivery fleet operating costs across multiple delivery zones in Tanta, Egypt.

Project Overview

This project uses Mixed Integer Linear Programming (MILP) to find the most cost-effective allocation of delivery riders across four delivery zones.

The system supports different delivery scenarios and provides an interactive dashboard to analyze fleet allocation and operational costs.

Key Features

- Cost Optimization: Minimizes hourly delivery fleet operating costs.
- Multiple Vehicle Types: Supports bicycles, motorcycles, and cars.
- Four Delivery Zones: Optimizes rider allocation across four zones in Tanta.
- Scenario Analysis: Supports Normal Hour and Rush Hour scenarios.
- Demand Constraints: Considers delivery demand and available fleet capacity.
- Feasibility Diagnosis: Identifies when available resources are insufficient and calculates additional rider requirements.
- Interactive Visualizations: Displays optimization results through charts and tables.
- CSV Export: Allows users to export optimization results.
- Live Mathematical Equations: Displays the optimization model and its constraints.

Technologies Used

- Python
- Streamlit
- PuLP
- Pandas
- Plotly
- Mixed Integer Linear Programming (MILP)

Project Structure

delivery-fleet-optimization/
│
├── app.py
├── run.py
├── requirements.txt
└── TantaSmart.spec

Installation & Usage

1. Clone the repository:

git clone https://github.com/fareshelmy740-ops/delivery-fleet-optimization.git

2. Navigate to the project directory:

cd delivery-fleet-optimization

3. Install the required dependencies:

pip install -r requirements.txt

4. Run the application:

streamlit run app.py

Project Goal

The main goal is to demonstrate how mathematical optimization and Python can be used to solve real-world delivery fleet allocation problems while reducing operational costs and improving resource utilization.

---

Developed as an academic project at Tanta University.
