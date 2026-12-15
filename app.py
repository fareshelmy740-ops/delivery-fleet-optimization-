# -*- coding: utf-8 -*-
"""
Tanta Smart Delivery Dispatcher & Fleet Optimizer
=================================================
Operations Research project - Decision Support System (DSS)

Solves a Mixed-Integer Linear Program (MILP) with PuLP (CBC solver) to assign
available delivery riders (Bicycle / Motorcycle / Car) to the 4 delivery zones
of Tanta so that all pending orders are covered at MINIMUM hourly cost.

Run:   streamlit run app.py
"""

import math
import random

import pandas as pd
import plotly.graph_objects as go
import pulp
import streamlit as st

# ----------------------------------------------------------------------------
# 0. Page configuration
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="Tanta Smart Delivery Dispatcher",
    page_icon="🛵",
    layout="wide",
)

# ----------------------------------------------------------------------------
# 1. Static model data
# ----------------------------------------------------------------------------
ZONES = [
    "Zone 1: El-Estad & El-Bahr St.",
    "Zone 2: Saeed St. & El-Nadi",
    "Zone 3: El-Mahatta & El-Sayed El-Badawi",
    "Zone 4: Seberbay & University Campus",
]
ZONES_SHORT = ["El-Estad", "Saeed St.", "El-Mahatta", "Seberbay"]

VEHICLES = ["Bicycle", "Motorcycle", "Car"]
VEHICLES_AR = ["عجلة 🚲", "موتوسيكل 🛵", "سيارة 🚗"]
VEH_COLORS = ["#2ecc71", "#f39c12", "#e74c3c"]

# Vehicle index -> list of zone indices it is ALLOWED to serve
#   Bicycle    : Zones 1,2,3 (no Seberbay)
#   Motorcycle : Zones 1,2,3,4
#   Car        : Zones 1,2,4 (no El-Mahatta)
ALLOWED = {
    0: [0, 1, 2],
    1: [0, 1, 2, 3],
    2: [0, 1, 3],
}


def allowed_vehicles(zone_j):
    """Vehicle indices that may operate in zone j."""
    return [i for i in range(3) if zone_j in ALLOWED[i]]


def fmt(x):
    """Pretty number for LaTeX (25.0 -> 25, 52.5 -> 52.5)."""
    return f"{x:.2f}".rstrip("0").rstrip(".")


def stretch(func, *args, **kwargs):
    """Call a Streamlit widget with full width, compatible with old/new versions."""
    try:
        return func(*args, width="stretch", **kwargs)
    except TypeError:
        return func(*args, use_container_width=True, **kwargs)


# ----------------------------------------------------------------------------
# 2. Session-state defaults + live scenario simulator
# ----------------------------------------------------------------------------
DEFAULTS = {
    "bikes": 8, "motos": 15, "cars": 4,
    "o1": 22, "o2": 30, "o3": 18, "o4": 15,
}
for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def simulate_scenario():
    """Randomise realistic orders and available riders (button callback)."""
    st.session_state["o1"] = random.randint(12, 32)
    st.session_state["o2"] = random.randint(18, 42)
    st.session_state["o3"] = random.randint(8, 26)
    st.session_state["o4"] = random.randint(8, 24)
    st.session_state["bikes"] = random.randint(4, 12)
    st.session_state["motos"] = random.randint(8, 20)
    st.session_state["cars"] = random.randint(2, 8)


def reset_defaults():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


# ----------------------------------------------------------------------------
# 3. Sidebar - Live Control Panel
# ----------------------------------------------------------------------------
with st.sidebar:
    st.title("🎛️ Live Control Panel")

    traffic = st.radio(
        "Traffic Condition",
        ["Normal Traffic 🟢", "Rush Hour / Peak Traffic 🔴"],
        help="Rush hour raises motorcycle/car costs and lowers their capacity.",
    )
    RUSH = traffic.startswith("Rush")

    st.subheader("🏍️ Available Riders")
    avail_bikes = st.number_input("Available Bicycles 🚲", 0, 500, key="bikes", step=1)
    avail_motos = st.number_input("Available Motorcycles 🛵", 0, 500, key="motos", step=1)
    avail_cars = st.number_input("Available Cars 🚗", 0, 500, key="cars", step=1)

    st.subheader("📦 Pending Orders (Tanta Zones)")
    orders_1 = st.number_input("El-Estad & El-Bahr", 0, 5000, key="o1", step=1)
    orders_2 = st.number_input("Saeed St. & El-Nadi", 0, 5000, key="o2", step=1)
    orders_3 = st.number_input("El-Mahatta & El-Badawi", 0, 5000, key="o3", step=1)
    orders_4 = st.number_input("Seberbay & University", 0, 5000, key="o4", step=1)

    c1, c2 = st.columns(2)
    c1.button("🎲 Simulate Live Scenario", on_click=simulate_scenario, type="primary")
    c2.button("↩️ Reset", on_click=reset_defaults)

    with st.expander("⚙️ Advanced Parameters"):
        st.markdown("**Hourly cost (EGP/hr) - Normal traffic**")
        cost_b = st.number_input("Bicycle cost", 0.0, 1000.0, 25.0, 1.0)
        cost_m = st.number_input("Motorcycle cost", 0.0, 1000.0, 50.0, 1.0)
        cost_c = st.number_input("Car cost", 0.0, 1000.0, 95.0, 1.0)

        st.markdown("**Rush-hour cost increase**")
        rush_m_up = st.number_input("Motorcycle +%", 0, 300, 20, 5)
        rush_c_up = st.number_input("Car +%", 0, 300, 40, 5)

        st.markdown("**Capacity (orders/hr) - Normal traffic**")
        cap_b = st.number_input("Bicycle capacity", 0.0, 50.0, 3.0, 0.5)
        cap_m = st.number_input("Motorcycle capacity", 0.0, 50.0, 5.0, 0.5)
        cap_c = st.number_input("Car capacity", 0.0, 50.0, 4.0, 0.5)

        st.markdown("**Capacity (orders/hr) - Rush hour**")
        rcap_b = st.number_input("Bicycle capacity (rush)", 0.0, 50.0, 3.0, 0.5)
        rcap_m = st.number_input("Motorcycle capacity (rush)", 0.0, 50.0, 4.0, 0.5)
        rcap_c = st.number_input("Car capacity (rush)", 0.0, 50.0, 2.0, 0.5)

        st.markdown("**Zone cost multipliers** (traffic / distance effect)")
        zm = [
            st.number_input("Zone 1 multiplier", 0.5, 3.0, 1.00, 0.05),
            st.number_input("Zone 2 multiplier", 0.5, 3.0, 1.05, 0.05),
            st.number_input("Zone 3 multiplier", 0.5, 3.0, 1.00, 0.05),
            st.number_input("Zone 4 multiplier", 0.5, 3.0, 1.10, 0.05),
        ]

# ----------------------------------------------------------------------------
# 4. Build model parameters from the UI
# ----------------------------------------------------------------------------
orders = [int(orders_1), int(orders_2), int(orders_3), int(orders_4)]
avail = [int(avail_bikes), int(avail_motos), int(avail_cars)]

if RUSH:
    base_cost = [cost_b, cost_m * (1 + rush_m_up / 100), cost_c * (1 + rush_c_up / 100)]
    caps = [rcap_b, rcap_m, rcap_c]
else:
    base_cost = [cost_b, cost_m, cost_c]
    caps = [cap_b, cap_m, cap_c]

# C[i][j] = hourly cost of vehicle i in zone j (only allowed pairs are used)
C = [[base_cost[i] * zm[j] for j in range(4)] for i in range(3)]


# ----------------------------------------------------------------------------
# 5. Optimisation functions
# ----------------------------------------------------------------------------
def new_int_var(prob, name):
    """Create a non-negative integer variable (works with old and new PuLP versions)."""
    if hasattr(prob, "add_variable"):  # PuLP >= 4.x
        return prob.add_variable(name, lowBound=0, cat="Integer")
    return pulp.LpVariable(name, lowBound=0, cat="Integer")  # PuLP 2.x / 3.x


def run_solver(prob):
    """Solve with CBC (PuLP 2.x/3.x) or PuLP 4.x's default solver; keep it silent."""
    if hasattr(pulp, "PULP_CBC_CMD"):
        prob.solve(pulp.PULP_CBC_CMD(msg=0))
    else:
        prob.solve()


def solve_milp(orders, avail, caps, C):
    """
    MILP:  min  sum C_ij X_ij
           s.t. sum_i cap_i X_ij >= orders_j      (demand, >= constraints)
                sum_j X_ij       <= avail_i       (fleet, <= constraints)
                X_ij >= 0, integer
    Returns (status_string, assignment_matrix 3x4, objective_value).
    """
    prob = pulp.LpProblem("Tanta_Fleet_Dispatch", pulp.LpMinimize)

    X = {
        (i, j): new_int_var(prob, f"X_{i + 1}{j + 1}")
        for i in range(3)
        for j in ALLOWED[i]
    }

    # Objective
    prob += pulp.lpSum(C[i][j] * X[i, j] for (i, j) in X), "Total_Hourly_Cost"

    # Demand coverage (>=)
    for j in range(4):
        prob += (
            pulp.lpSum(caps[i] * X[i, j] for i in range(3) if (i, j) in X) >= orders[j],
            f"Demand_Zone_{j + 1}",
        )

    # Fleet availability (<=)
    for i in range(3):
        prob += (
            pulp.lpSum(X[i, j] for j in ALLOWED[i]) <= avail[i],
            f"Fleet_{VEHICLES[i]}",
        )

    run_solver(prob)
    status = pulp.LpStatus[prob.status]

    if status != "Optimal":
        return status, None, None

    A = [[0] * 4 for _ in range(3)]
    for (i, j), var in X.items():
        A[i][j] = int(round(var.value() or 0))
    obj = sum(C[i][j] * A[i][j] for i in range(3) for j in range(4))
    return status, A, obj


def minimum_extra_riders(orders, avail, caps, C):
    """
    Diagnostic model for infeasible cases: how many EXTRA riders of each type
    are needed to make the problem feasible (min number of extra riders,
    ties broken by cost).
    """
    prob = pulp.LpProblem("Extra_Riders", pulp.LpMinimize)
    X = {
        (i, j): new_int_var(prob, f"X_{i + 1}{j + 1}")
        for i in range(3)
        for j in ALLOWED[i]
    }
    E = [new_int_var(prob, f"E_{i + 1}") for i in range(3)]

    prob += 10000 * pulp.lpSum(E) + pulp.lpSum(C[i][j] * X[i, j] for (i, j) in X)
    for j in range(4):
        prob += pulp.lpSum(caps[i] * X[i, j] for i in range(3) if (i, j) in X) >= orders[j]
    for i in range(3):
        prob += pulp.lpSum(X[i, j] for j in ALLOWED[i]) <= avail[i] + E[i]
    run_solver(prob)

    if pulp.LpStatus[prob.status] != "Optimal":
        return None
    return [int(round(e.value() or 0)) for e in E]


def diagnose_bottleneck(orders, avail, caps):
    """Human-readable reasons why the problem is infeasible."""
    msgs = []
    for j in range(4):
        zone_max = sum(avail[i] * caps[i] for i in allowed_vehicles(j))
        if orders[j] > zone_max:
            names = ", ".join(VEHICLES[i] for i in allowed_vehicles(j))
            msgs.append(
                f"**{ZONES_SHORT[j]}**: needs {orders[j]} orders/hr but even if ALL "
                f"allowed vehicles ({names}) were sent there, max capacity is "
                f"{zone_max:g} orders/hr."
            )
    total_cap = sum(avail[i] * caps[i] for i in range(3))
    if sum(orders) > total_cap:
        msgs.append(
            f"**Overall fleet shortage**: total orders = {sum(orders)} but the entire "
            f"fleet can only deliver {total_cap:g} orders/hr."
        )
    if not msgs:
        msgs.append(
            "**Competition for shared vehicles**: each zone is coverable alone, but "
            "the same riders cannot serve several zones at once (vehicle restrictions: "
            "bicycles can't go to Seberbay, cars can't enter El-Mahatta)."
        )
    return msgs


def naive_assignment(orders, avail, caps, C):
    """
    Naive / unoptimised dispatching: zones are served in order 1->4 and the
    dispatcher always sends Motorcycles first, then Cars, then Bicycles,
    without looking at cost. Returns (matrix, cost, all_covered, uncovered).
    """
    left = avail[:]
    A = [[0] * 4 for _ in range(3)]
    uncovered = 0
    for j in range(4):
        demand = orders[j]
        for i in [1, 2, 0]:  # moto, car, bike
            if demand <= 0:
                break
            if j not in ALLOWED[i] or caps[i] <= 0:
                continue
            n = min(left[i], math.ceil(demand / caps[i]))
            A[i][j] += n
            left[i] -= n
            demand -= n * caps[i]
        if demand > 1e-9:
            uncovered += math.ceil(demand)
    cost = sum(C[i][j] * A[i][j] for i in range(3) for j in range(4))
    return A, cost, uncovered == 0, uncovered


# ----------------------------------------------------------------------------
# 6. Header
# ----------------------------------------------------------------------------
status, A, obj = solve_milp(orders, avail, caps, C)
is_optimal = status == "Optimal"

h1, h2 = st.columns([4, 1])
with h1:
    st.title("🛵 Tanta Smart Delivery Dispatcher & Fleet Optimizer")
    st.caption(
        "Real-time Decision Support System that assigns the riders available right now "
        "across 4 zones of Tanta to cover every pending order at the **minimum hourly "
        "operating cost** (Mixed-Integer Linear Programming with PuLP)."
    )
with h2:
    badge_color = "#27ae60" if is_optimal else "#c0392b"
    badge_text = "✅ OPTIMAL" if is_optimal else "⛔ INFEASIBLE"
    traffic_text = "🔴 Rush Hour" if RUSH else "🟢 Normal Traffic"
    st.markdown(
        f"""
        <div style="text-align:right; margin-top:18px;">
          <span style="background:{badge_color};color:white;padding:6px 14px;
                       border-radius:20px;font-weight:700;">{badge_text}</span><br>
          <span style="font-size:0.9rem;opacity:0.8;">{traffic_text}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ----------------------------------------------------------------------------
# 7. Infeasible case
# ----------------------------------------------------------------------------
if not is_optimal:
    st.error(
        "🚨 **Infeasible Solution:** the current fleet cannot cover all pending orders "
        "under the vehicle-zone restrictions. No dispatch plan satisfies every constraint."
    )
    for m in diagnose_bottleneck(orders, avail, caps):
        st.markdown(f"- {m}")

    extra = minimum_extra_riders(orders, avail, caps, C)
    if extra is not None:
        st.warning(
            f"**Minimum extra riders needed to become feasible:** "
            f"🚲 Bicycles: **{extra[0]}** | 🛵 Motorcycles: **{extra[1]}** | "
            f"🚗 Cars: **{extra[2]}**  (total **{sum(extra)}** riders)"
        )
    st.info("💡 Increase the available riders in the sidebar, or reduce the pending orders.")

# ----------------------------------------------------------------------------
# 8. Optimal solution dashboard
# ----------------------------------------------------------------------------
else:
    # Derived quantities
    zone_cap = [sum(caps[i] * A[i][j] for i in range(3)) for j in range(4)]
    used = [sum(A[i]) for i in range(3)]
    idle = [avail[i] - used[i] for i in range(3)]
    total_orders = sum(orders)
    total_cap = sum(zone_cap)

    N_A, N_cost, N_ok, N_unc = naive_assignment(orders, avail, caps, C)

    # ---- KPI cards ----
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💰 Minimum Hourly Cost", f"{obj:,.2f} EGP")

    if N_ok:
        saving = N_cost - obj
        pct = (saving / N_cost * 100) if N_cost > 0 else 0.0
        k2.metric(
            "📉 Savings vs Naive Dispatch",
            f"{saving:,.2f} EGP",
            f"{pct:.1f}% cheaper",
        )
    else:
        k2.metric("📉 Savings vs Naive Dispatch", "N/A", f"naive left {N_unc} orders uncovered", delta_color="off")

    k3.metric("📦 Orders Covered / Capacity", f"{total_orders} / {total_cap:g}",
              f"{total_cap - total_orders:g} spare capacity", delta_color="off")
    k4.metric("🛌 Idle Riders (standby)", f"{sum(idle)}",
              f"🚲 {idle[0]} | 🛵 {idle[1]} | 🚗 {idle[2]}", delta_color="off")

    if not N_ok:
        st.caption(
            "ℹ️ The naive policy (Motorcycles → Cars → Bicycles, zones 1→4, ignoring cost) "
            "could not even cover all orders with this fleet, so a cost saving cannot be compared. "
            "The optimizer found a feasible plan."
        )

    st.divider()

    # ---- Dispatch matrix ----
    st.subheader("📋 Optimal Dispatch Matrix")
    rows = []
    for j in range(4):
        rows.append(
            {
                "Zone": ZONES[j],
                "🚲 Bicycles": A[0][j],
                "🛵 Motorcycles": A[1][j],
                "🚗 Cars": A[2][j],
                "Riders": A[0][j] + A[1][j] + A[2][j],
                "Pending Orders": orders[j],
                "Assigned Capacity": zone_cap[j],
                "Surplus": zone_cap[j] - orders[j],
            }
        )
    rows.append(
        {
            "Zone": "TOTAL",
            "🚲 Bicycles": used[0],
            "🛵 Motorcycles": used[1],
            "🚗 Cars": used[2],
            "Riders": sum(used),
            "Pending Orders": total_orders,
            "Assigned Capacity": total_cap,
            "Surplus": total_cap - total_orders,
        }
    )
    df = pd.DataFrame(rows)
    stretch(st.dataframe, df, hide_index=True)

    d1, d2 = st.columns([1, 3])
    d1.download_button(
        "⬇️ Download plan (CSV)",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name="tanta_dispatch_plan.csv",
        mime="text/csv",
    )

    # ---- Comparison naive vs optimal ----
    if N_ok:
        with st.expander("🔍 Compare with the naive (unoptimised) assignment"):
            nrows = []
            for j in range(4):
                nrows.append(
                    {
                        "Zone": ZONES_SHORT[j],
                        "🚲": N_A[0][j],
                        "🛵": N_A[1][j],
                        "🚗": N_A[2][j],
                    }
                )
            stretch(st.dataframe, pd.DataFrame(nrows), hide_index=True)
            st.write(f"Naive hourly cost: **{N_cost:,.2f} EGP** vs optimal **{obj:,.2f} EGP**.")

    st.divider()

    # ---- Charts ----
    ch1, ch2 = st.columns(2)

    with ch1:
        fig1 = go.Figure()
        fig1.add_bar(name="Pending Orders", x=ZONES_SHORT, y=orders, marker_color="#3498db",
                     text=orders, textposition="outside")
        fig1.add_bar(name="Assigned Capacity", x=ZONES_SHORT, y=zone_cap, marker_color="#2ecc71",
                     text=[f"{c:g}" for c in zone_cap], textposition="outside")
        fig1.update_layout(
            title="Pending Orders vs Assigned Delivery Capacity",
            barmode="group",
            yaxis_title="Orders / hour",
            legend=dict(orientation="h", y=-0.2),
            margin=dict(t=60, b=40),
        )
        stretch(st.plotly_chart, fig1)

    with ch2:
        fig2 = go.Figure()
        for i in range(3):
            fig2.add_bar(name=VEHICLES[i], x=ZONES_SHORT, y=A[i], marker_color=VEH_COLORS[i],
                         text=A[i], textposition="inside")
        fig2.update_layout(
            title="Fleet Breakdown per Zone",
            barmode="stack",
            yaxis_title="Number of riders",
            legend=dict(orientation="h", y=-0.2),
            margin=dict(t=60, b=40),
        )
        stretch(st.plotly_chart, fig2)

# ----------------------------------------------------------------------------
# 9. Live mathematical model (LaTeX)
# ----------------------------------------------------------------------------
with st.expander("📐 View Live OR Equations", expanded=False):
    st.markdown("#### Decision variables")
    st.latex(
        r"X_{ij}\in\mathbb{Z}_{\ge 0}:\ \text{riders of vehicle } i \text{ in zone } j \quad "
        r"(i=1\text{ Bicycle},\ 2\text{ Motorcycle},\ 3\text{ Car})"
    )

    # Objective function with live coefficients
    obj_terms = [
        f"{fmt(C[i][j])}X_{{{i + 1}{j + 1}}}" for i in range(3) for j in ALLOWED[i]
    ]
    st.markdown("#### Objective function (minimise hourly cost, EGP)")
    st.latex(r"\min Z = " + " + ".join(obj_terms))

    # Demand constraints (>=)
    st.markdown("#### Demand coverage constraints  ( ≥ , Big-M / surplus + artificial variables )")
    dem_lines = []
    for j in range(4):
        terms = [f"{fmt(caps[i])}X_{{{i + 1}{j + 1}}}" for i in allowed_vehicles(j)]
        dem_lines.append(" + ".join(terms) + r" \ge " + str(orders[j]) + rf" \quad (\text{{Zone {j + 1}}})")
    st.latex(r"\begin{aligned}" + r" \\ ".join(dem_lines) + r"\end{aligned}")

    # Fleet constraints (<=)
    st.markdown("#### Fleet availability constraints  ( ≤ )")
    fleet_lines = []
    for i in range(3):
        terms = [f"X_{{{i + 1}{j + 1}}}" for j in ALLOWED[i]]
        fleet_lines.append(
            " + ".join(terms) + r" \le " + str(avail[i]) + rf" \quad (\text{{{VEHICLES[i]}}})"
        )
    st.latex(r"\begin{aligned}" + r" \\ ".join(fleet_lines) + r"\end{aligned}")

    # Integrality
    st.markdown("#### Integrality & non-negativity")
    st.latex(r"X_{ij} \ge 0,\quad X_{ij}\in\mathbb{Z}\quad \forall\, i,j")

    # Big-M explanation
    st.markdown("#### How the ≥ constraints are handled (Big-M method)")
    st.latex(
        r"\text{Each } \ge \text{ constraint becomes: } \sum_i \text{Cap}_i X_{ij} - s_j + A_j = \text{Orders}_j,"
        r"\quad \min\ Z + M\sum_j A_j"
    )
    st.caption(
        "s_j = surplus variable, A_j = artificial variable, M = very large penalty. If an artificial "
        "variable stays > 0 in the final tableau, the model is **infeasible** (this app shows the red "
        "alert in that case). Integer variables are enforced by Branch & Bound; PuLP's CBC solver "
        "uses (dual) simplex at every node, which is equivalent to the Big-M / Dual Simplex logic."
    )

    if is_optimal:
        st.markdown("#### Optimal solution found")
        sol = ", ".join(
            f"X_{{{i + 1}{j + 1}}}={A[i][j]}" for i in range(3) for j in ALLOWED[i]
        )
        st.latex(sol)
        st.latex(rf"Z^* = {obj:,.2f}\ \text{{EGP/hr}}")

st.caption("Operations Research Project • Tanta, Egypt • Built with Python, Streamlit, PuLP & Plotly")
